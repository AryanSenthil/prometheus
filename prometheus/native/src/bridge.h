// The window's side of the bridge, as the browser window speaks it: wait at GET /bridge/next, answer at
// POST /bridge/done, report clicks at POST /bridge/click and the part at POST /bridge/part, and load each new
// result from /result/. Two threads of its own, so the view never waits for the network.
#pragma once
#include "common.h"
#include "state.h"

#include <atomic>
#include <condition_variable>
#include <deque>
#include <mutex>
#include <thread>

class Helper;

struct Job { long long n = 0; std::string call; json args; };

class Bridge {
public:
    Bridge(int port, HWND notify, Helper* helper, std::vector<std::string> homes);
    ~Bridge();
    void start();
    void stop();

    // sent in order on the sender thread; never blocks the caller
    void post(const std::string& path, json body);
    void answer(long long n, const json& result) { post("/bridge/done", json{{"n", n}, {"result", result}}); }
    void refuse(long long n, const std::string& error) { post("/bridge/done", json{{"n", n}, {"error", error}}); }
    void shown(const std::string& version) { post("/bridge/done", json{{"shown", version}}); }

    // taken by the window thread
    bool takeJob(Job& job);
    std::unique_ptr<Result> takeResult();

    std::atomic<bool> connected{false};
    std::atomic<bool> helperReady{false};
    std::atomic<bool> helperFailed{false};
    std::string helperWords() { std::lock_guard<std::mutex> l(m_); return helperWords_; }
    std::string lastProblem() { std::lock_guard<std::mutex> l(m_); return problem_; }

private:
    void pollLoop();
    void sendLoop();
    void stepLoop();                       // learns a new session's STEP file once the server is quiet
    void wake(UINT msg);

    int port_;
    HWND notify_;
    Helper* helper_;
    std::vector<std::string> homes_;
    std::string page_;
    std::atomic<bool> running_{false};
    std::thread poller_, sender_, stepper_;
    std::atomic<double> lastVersionAt_{0};
    std::string waitingSession_, currentVersion_;   // guarded by m_
    std::mutex m_;
    std::condition_variable cv_;
    std::deque<std::pair<std::string, json>> out_;
    std::deque<Job> jobs_;
    std::unique_ptr<Result> result_;
    std::string helperWords_, problem_;
};

constexpr UINT WM_APP_JOB = WM_APP + 1;
constexpr UINT WM_APP_RESULT = WM_APP + 2;
constexpr UINT WM_APP_STATUS = WM_APP + 3;
