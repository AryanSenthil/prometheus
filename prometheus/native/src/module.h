// The seam for the next three jobs. Each module (section, panels, caught) is one class in its own file under
// src/modules/, called by the main loop at the same few moments. A module reads and changes App::state, and may
// add AIS objects to App::viewer.ctx. Nothing else needs to change to add to a module.
#pragma once
#include "common.h"

struct App;

struct InputEvent {
    enum Kind { MouseDown, MouseUp, MouseMove, Wheel, Key } kind = MouseMove;
    int x = 0, y = 0;                      // window pixels, from the top left
    int button = 0;                        // 0 left, 1 middle, 2 right
    bool shift = false, ctrl = false, alt = false;
    double wheel = 0;                      // notches, + away from the user
    int key = 0;                           // Windows virtual key for Key
};

class Module {
public:
    virtual ~Module() = default;
    virtual const char* name() const = 0;
    // once, after the viewer and ImGui exist
    virtual void setup(App&) {}
    // a new result is installed in App::state (its pieces and AIS objects exist)
    virtual void resultArrived(App&) {}
    // a bridge call. Return true if this module answered it (fill result or error).
    virtual bool bridgeCall(App&, const std::string& call, const json& args, json& result, std::string& error) {
        (void)call; (void)args; (void)result; (void)error; return false;
    }
    // one key of the view tool the core does not handle (for example "section", "show_way").
    // Return true if this module took it; set error to refuse it ("what is wrong\nwhat to do instead"; without the
    // second line the tool server adds the tool's own hint, as for the browser window).
    virtual bool viewKey(App&, const std::string& key, const json& value, std::string& error) {
        (void)key; (void)value; (void)error; return false;
    }
    // the core has just shown, hidden or moved the bodies (a new result, a switch, show/hide, the timeline): change
    // how they look here (colours, see-through, lumps shown or not) instead of editing scene.cpp
    virtual void shown(App&) {}
    // add what this module owns to the state the tools read (for example st["section"]). Answering the view tool, a
    // sentence in st["view_words"] is added to the answer's words (and taken out of the state).
    virtual void addState(App&, json& st) { (void)st; }
    // mouse and keys over the model, before the camera gets them. Return true to keep them from the camera.
    virtual bool input(App&, const InputEvent&) { return false; }
    // the window lost the keyboard (Alt+Tab, a window that pops up): a button held now is let go over another window,
    // so no button-up will come. End any drag here.
    virtual void focusLost(App&) {}
    // a click on the model (a press and release with no drag), before the core takes it (marking a face, picking out
    // a piece). Return true to keep it from the core. keep: Shift or Ctrl was held.
    virtual bool click(App&, int x, int y, bool keep) { (void)x; (void)y; (void)keep; return false; }
    // the view tool, after the core has applied its own keys and before the state is read: apply what viewKey kept,
    // add to the answer's sentence (words go right after the timeline's words), or fill refusal {error, do} to refuse
    virtual void viewDone(App&, std::string& words, json& refusal) { (void)words; (void)refusal; }
    // each frame, before the 3D view draws: move or change presentations
    virtual void draw3d(App&) {}
    // each frame, inside the ImGui frame: draw panels
    virtual void drawPanels(App&) {}
};

std::unique_ptr<Module> makeSectionModule();
std::unique_ptr<Module> makePanelsModule();
std::unique_ptr<Module> makeCaughtModule();
