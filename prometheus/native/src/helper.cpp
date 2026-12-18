#include <httplib.h>
#include "common.h"
#include "helper.h"
#include "options.h"

#include <filesystem>
#include <thread>

namespace fs = std::filesystem;

std::string exeFolder() {
    wchar_t exe[MAX_PATH];
    GetModuleFileNameW(nullptr, exe, MAX_PATH);
    return utf8(fs::path(exe).parent_path().wstring());
}

std::string findRoot(std::string from) {
    fs::path p = fs::path(wide(from));
    for (int i = 0; i < 12 && !p.empty(); ++i) {
        if (fs::is_regular_file(p / "prometheus" / "app.py")) return utf8(p.wstring());
        if (p.parent_path() == p) break;
        p = p.parent_path();
    }
    return {};
}

std::string findPython(const std::string& root, const std::string& given) {
    if (!given.empty()) return fs::is_regular_file(fs::path(wide(given))) ? given : std::string();
    fs::path p = fs::path(wide(root));
    for (int i = 0; i < 12 && !p.empty(); ++i) {
        fs::path py = p / ".venv" / "Scripts" / "python.exe";
        if (fs::is_regular_file(py)) return utf8(py.wstring());
        if (p.parent_path() == p) break;
        p = p.parent_path();
    }
    return {};
}

Helper::Probe Helper::probe(int port, double timeoutSeconds) {
    httplib::Client c("127.0.0.1", port);
    c.set_connection_timeout(std::chrono::milliseconds((int)(timeoutSeconds * 1000)));
    c.set_read_timeout(std::chrono::milliseconds((int)(timeoutSeconds * 1000) + 1000));
    auto r = c.Get("/tools");
    if (!r) {
        auto e = r.error();
        logLine("probe port " + std::to_string(port) + ": " + httplib::to_string(e));
        // nothing listening: the connection is refused (on Windows that can take a moment and read as a timeout)
        return e == httplib::Error::Connection || e == httplib::Error::ConnectionTimeout ? Probe::Nothing : Probe::Other;
    }
    if (r->status != 200) return Probe::Other;
    try {
        json j = json::parse(r->body);
        if (j.contains("tools") && j["tools"].is_array()) return Probe::Prometheus;
    } catch (...) {}
    return Probe::Other;
}

Helper::Helper(const Options& o) : o_(o) {}
Helper::~Helper() { stop(); }

static std::wstring quoteArg(const std::wstring& a) {
    if (!a.empty() && a.find_first_of(L" \t\"") == std::wstring::npos) return a;
    std::wstring q = L"\"";
    int slashes = 0;
    for (wchar_t c : a) {
        if (c == L'\\') { ++slashes; continue; }
        if (c == L'"') q.append(slashes * 2 + 1, L'\\');
        else q.append(slashes, L'\\');
        slashes = 0;
        q.push_back(c);
    }
    q.append(slashes * 2, L'\\');
    q.push_back(L'"');
    return q;
}

bool Helper::ensure(std::string& words) {
    Probe first = probe(o_.port, 1.5);
    if (first == Probe::Prometheus) { words = "Joined the tool server already running on port " + std::to_string(o_.port) + "."; return true; }
    if (first == Probe::Other) {
        words = "Something that is not the Prometheus tool server answers on port " + std::to_string(o_.port) +
                ". Pick another port.";
        return false;
    }
    root_ = findRoot(exeFolder());
    if (root_.empty()) { words = "Could not find prometheus/app.py in any folder above this program."; return false; }
    python_ = findPython(root_, o_.python);
    if (python_.empty()) {
        words = o_.python.empty() ? "Could not find Python: no .venv\\Scripts\\python.exe beside or above " + root_ + ". Give one with --python."
                                  : "There is no Python at " + o_.python + ".";
        return false;
    }
    std::wstring cmd = quoteArg(wide(python_)) + L" -B " + quoteArg((fs::path(wide(root_)) / "prometheus" / "app.py").wstring()) +
                       L" --port " + std::to_wstring(o_.port);
    if (!o_.home.empty()) cmd += L" --home " + quoteArg(wide(o_.home));

    // the job ends the helper (and anything it starts) when this window's last handle to it closes: on exit,
    // on a crash, or when the window is killed
    job_ = CreateJobObjectW(nullptr, nullptr);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
    limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    if (!job_ || !SetInformationJobObject(job_, JobObjectExtendedLimitInformation, &limits, sizeof limits)) {
        words = "Windows would not make a job object to look after the tool server.";
        return false;
    }
    log_ = utf8((fs::path(wide(exeFolder())) / ("helper-" + std::to_string(o_.port) + ".log")).wstring());
    SECURITY_ATTRIBUTES sa{sizeof sa, nullptr, TRUE};
    HANDLE out = CreateFileW(wide(log_).c_str(), FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa, OPEN_ALWAYS,
                             FILE_ATTRIBUTE_NORMAL, nullptr);
    HANDLE in = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa, OPEN_EXISTING, 0, nullptr);
    STARTUPINFOW si{};
    si.cb = sizeof si;
    si.dwFlags = STARTF_USESTDHANDLES | STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    si.hStdInput = in;
    si.hStdOutput = out;
    si.hStdError = out;
    PROCESS_INFORMATION pi{};
    std::wstring mutableCmd = cmd;
    std::wstring cwd = wide(root_);
    BOOL ok = CreateProcessW(nullptr, mutableCmd.data(), nullptr, nullptr, TRUE,
                             CREATE_SUSPENDED | CREATE_NO_WINDOW, nullptr, cwd.c_str(), &si, &pi);
    if (out != INVALID_HANDLE_VALUE) CloseHandle(out);
    if (in != INVALID_HANDLE_VALUE) CloseHandle(in);
    if (!ok) { words = "Could not start the tool server with " + python_ + "."; return false; }
    if (!AssignProcessToJobObject(job_, pi.hProcess)) {
        TerminateProcess(pi.hProcess, 1);
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        words = "Windows would not put the tool server in a job, so it was not left running.";
        return false;
    }
    ResumeThread(pi.hThread);
    CloseHandle(pi.hThread);
    process_ = pi.hProcess;
    pid_ = pi.dwProcessId;
    logLine("helper started, pid " + std::to_string(pid_) + ": " + utf8(cmd));
    double until = nowSeconds() + 60;
    while (nowSeconds() < until) {
        if (WaitForSingleObject(process_, 0) == WAIT_OBJECT_0) {
            words = "The tool server stopped while starting; its words are in " + log_ + ".";
            stop();
            return false;
        }
        if (probe(o_.port, 0.5) == Probe::Prometheus) {
            words = "Started the tool server on port " + std::to_string(o_.port) + ".";
            return true;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(150));
    }
    words = "The tool server did not answer within a minute; see " + log_ + ".";
    stop();
    return false;
}

void Helper::stop() {
    if (job_) {
        TerminateJobObject(job_, 0);       // ends the helper and anything it started
        CloseHandle(job_);
        job_ = nullptr;
    }
    if (process_) {
        WaitForSingleObject(process_, 5000);
        CloseHandle(process_);
        process_ = nullptr;
        logLine("helper stopped, pid " + std::to_string(pid_));
    }
}
