#pragma once
#include "common.h"

struct Options {
    int port = 0;                  // required tonight: keeps test runs away from the owner's running app
    std::string home;              // passed through to the tool server when it is started here
    std::string python;            // the Python that runs the tool server
    std::string shot;              // --shot FILE.png: save the whole window once the result is shown
    int spin = 0;                  // --spin N: turn the camera for N frames and write frame times
    std::string report;            // --report FILE.json: numbers and errors
    bool quit = false;             // --quit: leave when the above are done
    int width = 0, height = 0;     // --size WxH: the window's inside, in pixels
    double settle = 3.0;           // --settle S: a result counts as shown once no newer one came for S seconds
    bool allParts = false;         // --all-parts: start with every part shown (the All parts switch)
    bool spaceTest = false;        // --space-test: feed made-up 3D mouse packets through the raw input path
    bool clickTest = false;        // --click-test: click the middle of the window once the result is shown
    bool inputTest = false;        // --input-test: drag, pan and wheel through the window's own mouse messages
    bool vsync = true;             // --no-vsync: frames as fast as they come (only to measure drawing; it may tear)
    double opening = -1;           // --opening T: put the timeline at T (0..1) before the shot
    double timeout = 0;            // --timeout S: with --quit, leave after S seconds whatever happened
    std::string sectionTest;       // --section-test FILE.json: the section module's scripted mouse and key steps
    std::map<std::string, std::string> test;   // --test KEY=VALUE (repeatable): a module's own test settings, read by it
};

// Reads the command line. Returns false with a plain sentence in `problem` when it cannot.
bool parseOptions(int argc, wchar_t** argv, Options& o, std::string& problem);
