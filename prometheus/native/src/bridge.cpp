#include <httplib.h>
#include "common.h"
#include "bridge.h"
#include "helper.h"
#include "result.h"

#include <random>

static httplib::Headers sameOrigin() {
    // what a browser page served by the app itself sends; the server keeps the bridge for such callers
    return {{"Sec-Fetch-Site", "same-origin"}};
}

Bridge::Bridge(int port, HWND notify, Helper* helper, std::vector<std::string> homes)
    : port_(port), notify_(notify), helper_(helper), homes_(std::move(homes)) {
    std::random_device rd;
    char buf[32];
    snprintf(buf, sizeof buf, "native%08x%08x", rd(), rd());
    page_ = buf;
}

Bridge::~Bridge() { stop(); }

void Bridge::start() {
    running_ = true;
    poller_ = std::thread([this] { pollLoop(); });
    sender_ = std::thread([this] { sendLoop(); });
    stepper_ = std::thread([this] { stepLoop(); });
}

void Bridge::stop() {
    if (!running_.exchange(false)) return;
    cv_.notify_all();
    // the waiting call may sit in a 20 s wait at /bridge/next: the threads end by themselves; the process is leaving
    if (sender_.joinable()) sender_.detach();
    if (stepper_.joinable()) stepper_.detach();
    if (poller_.joinable()) poller_.detach();
}

void Bridge::wake(UINT msg) { if (notify_) PostMessageW(notify_, msg, 0, 0); }

void Bridge::post(const std::string& path, json body) {
    {
        std::lock_guard<std::mutex> l(m_);
        out_.emplace_back(path, std::move(body));
    }
    cv_.notify_all();
}

bool Bridge::takeJob(Job& job) {
    std::lock_guard<std::mutex> l(m_);
    if (jobs_.empty()) return false;
    job = std::move(jobs_.front());
    jobs_.pop_front();
    return true;
}

std::unique_ptr<Result> Bridge::takeResult() {
    std::lock_guard<std::mutex> l(m_);
    return std::move(result_);
}

void Bridge::pollLoop() {
    std::string words;
    bool ok = helper_->ensure(words);
    {
        std::lock_guard<std::mutex> l(m_);
        helperWords_ = words;
    }
    logLine("helper: " + words);
    (ok ? helperReady : helperFailed) = true;
    wake(WM_APP_STATUS);
    if (!ok) return;

    httplib::Client c("127.0.0.1", port_);
    c.set_connection_timeout(std::chrono::seconds(2));
    c.set_read_timeout(std::chrono::seconds(40));
    c.set_default_headers(sameOrigin());
    std::string have;
    int failures = 0;
    while (running_) {
        auto r = c.Get("/bridge/next?page=" + page_ + "&have=" + httplib::encode_uri_component(have));
        if (!running_) break;
        if (!r || r->status != 200) {
            ++failures;
            if (connected.exchange(false) || failures == 3) wake(WM_APP_STATUS);
            std::this_thread::sleep_for(std::chrono::milliseconds(std::min(5000, 500 * failures)));
            continue;
        }
        json msg;
        try { msg = json::parse(r->body); } catch (...) { msg = json(); }
        // A reply that is not the bridge's (not an object with a text version: another program on the port, a
        // broken answer) counts as a failure, as the browser window counts it: wait before asking again, and
        // never read a field of the wrong type, which throws here and would end the window.
        if (!msg.is_object() || !msg.contains("version") || !msg["version"].is_string()) {
            ++failures;
            if (connected.exchange(false) || failures == 3) wake(WM_APP_STATUS);
            std::this_thread::sleep_for(std::chrono::milliseconds(std::min(5000, 500 * failures)));
            continue;
        }
        failures = 0;
        if (!connected.exchange(true)) wake(WM_APP_STATUS);
        std::string v = msg["version"].get<std::string>();
        if (v != have) {
            have = v;                      // as the browser does: the next wait says which result this window has
            lastVersionAt_ = nowSeconds();
            std::string problem;
            std::unique_ptr<Result> res;
            try { res = fetchResult(c, v, problem, homes_); }
            catch (const std::exception& e) { problem = std::string("could not read the result: ") + e.what(); }
            bool got = res != nullptr;
            {
                std::lock_guard<std::mutex> l(m_);
                currentVersion_ = v;
                if (res && res->needsSessionFile) waitingSession_ = res->session;
                if (res) result_ = std::move(res);
                problem_ = problem;
            }
            if (!problem.empty()) logLine("result " + v + ": " + problem);
            wake(got ? WM_APP_RESULT : WM_APP_STATUS);
        }
        if (msg.contains("job") && msg["job"].is_object() && msg["job"].contains("n") && msg["job"]["n"].is_number_integer()
            && msg["job"].contains("call") && msg["job"]["call"].is_string()) {
            const json& j = msg["job"];
            Job job;
            job.n = j.value("n", 0LL);
            job.call = j.value("call", std::string());
            job.args = j.contains("args") && j["args"].is_object() ? j["args"] : json::object();
            {
                std::lock_guard<std::mutex> l(m_);
                jobs_.push_back(std::move(job));
            }
            wake(WM_APP_JOB);
        }
    }
}

void Bridge::sendLoop() {
    httplib::Client c("127.0.0.1", port_);
    c.set_connection_timeout(std::chrono::seconds(2));
    c.set_read_timeout(std::chrono::seconds(30));
    c.set_default_headers(sameOrigin());
    while (true) {
        std::pair<std::string, json> item;
        {
            std::unique_lock<std::mutex> l(m_);
            cv_.wait(l, [&] { return !out_.empty() || !running_; });
            if (out_.empty()) return;
            item = std::move(out_.front());
            out_.pop_front();
        }
        auto r = c.Post(item.first, item.second.dump(), "application/json");
        if (!r) logLine("could not send " + item.first);
    }
}

void Bridge::stepLoop() {
    httplib::Client c("127.0.0.1", port_);
    c.set_connection_timeout(std::chrono::seconds(2));
    c.set_read_timeout(std::chrono::seconds(30));
    c.set_default_headers(sameOrigin());
    while (running_) {
        std::this_thread::sleep_for(std::chrono::milliseconds(200));
        std::string session, version;
        {
            std::lock_guard<std::mutex> l(m_);
            session = waitingSession_;
            version = currentVersion_;
        }
        if (session.empty() || nowSeconds() - lastVersionAt_ < 1.5) continue;
        bool learned = learnSessionFile(homes_, session);
        {
            std::lock_guard<std::mutex> l(m_);
            if (waitingSession_ == session) waitingSession_.clear();
        }
        if (!learned) { logLine("no session.json on disk for " + session + ": parts stay drawn from triangles"); continue; }
        std::string problem;
        std::unique_ptr<Result> res;
        try { res = fetchResult(c, version, problem, homes_); }
        catch (const std::exception& e) { logLine(std::string("could not read the result: ") + e.what()); }
        if (!res) continue;
        res->upgrade = true;
        {
            std::lock_guard<std::mutex> l(m_);
            if (version != currentVersion_) continue;      // a newer result is on its way and will have the faces
            result_ = std::move(res);
        }
        wake(WM_APP_RESULT);
    }
}
