// The tool server (prometheus/app.py) as a helper: attach to one that answers on the port, or start one hidden
// and stop it when the window goes, even if the window crashes or is killed (a Windows job object).
#pragma once
#include "common.h"

struct Options;

class Helper {
public:
    explicit Helper(const Options& o);
    ~Helper();
    // Blocks up to about a minute. True when a Prometheus tool server answers on the port.
    bool ensure(std::string& words);
    void stop();                           // stops it only if this window started it
    bool startedHere() const { return process_ != nullptr; }
    DWORD pid() const { return pid_; }
    std::string root() const { return root_; }

    enum class Probe { Prometheus, Other, Nothing };
    static Probe probe(int port, double timeoutSeconds);

private:
    const Options& o_;
    std::string root_, python_, log_;
    HANDLE job_ = nullptr, process_ = nullptr;
    DWORD pid_ = 0;
};

std::string exeFolder();
std::string findRoot(std::string from);                  // the folder holding prometheus/app.py, walking up
std::string findPython(const std::string& root, const std::string& given);
