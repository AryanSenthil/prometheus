#include "options.h"

#include <chrono>
#include <cstdio>
#include <mutex>

std::string utf8(const std::wstring& w) {
    if (w.empty()) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    std::string s(n, '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), s.data(), n, nullptr, nullptr);
    return s;
}

std::wstring wide(const std::string& s) {
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), nullptr, 0);
    std::wstring w(n, L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), w.data(), n);
    return w;
}

double nowSeconds() {
    using namespace std::chrono;
    return duration<double>(steady_clock::now().time_since_epoch()).count();
}

void logLine(const std::string& text) {
    static std::mutex m;
    static FILE* f = nullptr;
    std::lock_guard<std::mutex> lock(m);
    if (!f) {
        wchar_t exe[MAX_PATH];
        GetModuleFileNameW(nullptr, exe, MAX_PATH);
        std::wstring p(exe);
        p = p.substr(0, p.find_last_of(L"\\/") + 1) + L"prometheus-native.log";
        f = _wfopen(p.c_str(), L"ab");
        if (!f) return;
    }
    SYSTEMTIME t;
    GetLocalTime(&t);
    fprintf(f, "%02d:%02d:%02d.%03d [%lu] %s\n", t.wHour, t.wMinute, t.wSecond, t.wMilliseconds, GetCurrentProcessId(), text.c_str());
    fflush(f);
}

bool parseOptions(int argc, wchar_t** argv, Options& o, std::string& problem) {
    auto value = [&](int& i, const char* flag, std::string& out) {
        if (i + 1 >= argc) { problem = std::string(flag) + " needs a value after it."; return false; }
        out = utf8(argv[++i]);
        return true;
    };
    for (int i = 1; i < argc; ++i) {
        std::string a = utf8(argv[i]), v;
        if (a == "--port") {
            if (!value(i, "--port", v)) return false;
            char* end = nullptr;
            long p = strtol(v.c_str(), &end, 10);
            if (!end || *end || p < 1 || p > 65535) { problem = "--port needs a number from 1 to 65535, not \"" + v + "\"."; return false; }
            o.port = (int)p;
        } else if (a == "--home") { if (!value(i, "--home", o.home)) return false; }
        else if (a == "--python") { if (!value(i, "--python", o.python)) return false; }
        else if (a == "--shot") { if (!value(i, "--shot", o.shot)) return false; }
        else if (a == "--report") { if (!value(i, "--report", o.report)) return false; }
        else if (a == "--section-test") { if (!value(i, "--section-test", o.sectionTest)) return false; }
        else if (a == "--spin") { if (!value(i, "--spin", v)) return false; o.spin = std::max(0, atoi(v.c_str())); }
        else if (a == "--settle") { if (!value(i, "--settle", v)) return false; o.settle = std::max(0.0, atof(v.c_str())); }
        else if (a == "--opening") { if (!value(i, "--opening", v)) return false; o.opening = clampd(atof(v.c_str()), 0, 1); }
        else if (a == "--timeout") { if (!value(i, "--timeout", v)) return false; o.timeout = std::max(0.0, atof(v.c_str())); }
        else if (a == "--test") {
            if (!value(i, "--test", v)) return false;
            size_t eq = v.find('=');
            o.test[v.substr(0, eq)] = eq == std::string::npos ? std::string("1") : v.substr(eq + 1);
        }
        else if (a == "--size") {
            if (!value(i, "--size", v)) return false;
            if (sscanf(v.c_str(), "%dx%d", &o.width, &o.height) != 2 || o.width < 200 || o.height < 150) {
                problem = "--size is width x height in pixels, for example 1920x1080."; return false;
            }
        }
        else if (a == "--quit") o.quit = true;
        else if (a == "--all-parts") o.allParts = true;
        else if (a == "--space-test") o.spaceTest = true;
        else if (a == "--click-test") o.clickTest = true;
        else if (a == "--input-test") o.inputTest = true;
        else if (a == "--no-vsync") o.vsync = false;
        else { problem = "I do not know the option \"" + a + "\"."; return false; }
    }
    if (!o.port) {
        problem = "Prometheus needs to be told which port its tool server uses. Start it with --port and a number, "
                  "for example: Prometheus.exe --port 8781";
        return false;
    }
    return true;
}
