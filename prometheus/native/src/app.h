// The window: one App object that owns everything and runs the main loop's steps.
#pragma once
#include "common.h"
#include "module.h"
#include "options.h"
#include "state.h"

#include <deque>

class Bridge;
class Helper;
class Viewer;
class Scene;
class Overlay;
struct Job;

struct App {
    Options opt;
    State state;
    HWND hwnd = nullptr;
    std::unique_ptr<Helper> helper;
    std::unique_ptr<Bridge> bridge;
    std::unique_ptr<Viewer> viewer;
    std::unique_ptr<Scene> scene;
    std::unique_ptr<Overlay> overlay;
    std::vector<std::unique_ptr<Module>> modules;

    json report = json::object();          // what --report writes
    bool dirty = true;                     // a frame is wanted
    bool sizing = false;                   // Windows' own loop for a hand sizing or moving the window is running
    bool quitting = false;

    App();
    ~App();
    bool init(HWND hwnd, std::string& problem);
    void shutdown();

    // the main loop's steps
    void onStatus();                       // the bridge changed its connection or the helper started
    void onResult();                       // a new result arrived from the bridge thread
    void onJobs();                         // bridge calls to answer
    void tick();                           // timers: glide, automation
    void frame();                          // draw one frame: 3D, panels, swap
    DWORD waitMs();                        // how long the loop may sleep before tick needs to run

    // changing what is shown
    void say(const std::string& text);
    void setOpening(double t);
    void glideTo(double t);
    void stepBy(int dir);
    bool setPart(int i, bool byHand);
    json stateJson();
    void runJob(const Job& job);           // calls.cpp
    void problem(const std::string& words);

    // the picture and shot need the next frame's pixels
    std::vector<long long> pictureJobs;
    std::string shotFile;
    bool spinning = false;
    // a PNG of the whole window (view and panels) taken from the next frame, for a module's own checks
    void requestShot(const std::string& file) { shotFile = file; pendingCapture = true; dirty = true; }

private:
    void automation();
    void writeReport();
    void finishCapture();
    // --spin
    int spinLeft = 0;
    std::vector<double> spinFrame, spinWork;
    double spinLast = 0;
    // --space-test and --click-test
    int spaceStage = 0;
    int clickStage = 0;
    bool shotDone = false, spinDone = false, spaceDone = false, clickDone = false;
    double started = 0;
    bool pendingCapture = false;
    std::string resultSeenVersion;
    double resultSeenAt = 0;
    double clickAt_ = 0;
    json spaceBefore_;
    int spaceSent_ = 0;
    bool reportWritten_ = false;
    bool openingDone_ = false;
    int inputStage_ = 0;
    double inputAt_ = 0;
    json inputLog_ = json::object();
    V3 wheelWorld_{};
    POINT cursorWas_{};
    std::deque<MSG> synth_;
    bool inputTest();
};
