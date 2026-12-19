// The 3D view: OpenCASCADE's viewer in the window, its view controller for the mouse and the 3D mouse, and the
// camera moves the tools ask for.
#pragma once
#include "common.h"

#include <AIS_InteractiveContext.hxx>
#include <AIS_ViewController.hxx>
#include <OpenGl_GraphicDriver.hxx>
#include <V3d_View.hxx>
#include <V3d_Viewer.hxx>
#include <WNT_Window.hxx>

struct App;

// The view controller, with two changes: a click goes to the app (it decides what a click means, as the browser
// window does) and the next-frame wish is kept for the main loop.
class Controller : public AIS_ViewController {
public:
    explicit Controller(App& app) : app_(app) {}
    bool UpdateMouseClick(const NCollection_Vec2<int>& point, Aspect_VKeyMouse button, Aspect_VKeyFlags modifiers,
                          bool isDoubleClick) override;
    // the 3D mouse: kept here and applied each frame by Viewer::applySpace (turn about the view's centre, +Z up)
    bool Update3dMouse(const WNT_HIDSpaceMouse& ev) override;
    // turning with the mouse, as the browser window turns: a turntable about the view's centre, +Z up, the tilt
    // stopping just short of straight down or up, so it never rolls or flips over
    void handleOrbitRotation(const occ::handle<V3d_View>& view, const gp_Pnt& pnt, bool lockZUp) override;
    void handleViewRedraw(const occ::handle<AIS_InteractiveContext>& ctx, const occ::handle<V3d_View>& view) override;
    bool wantsNextFrame() const { return toAskNextFrame(); }
    double clickThreshold() const { return myMouseClickThreshold; }    // a press that moves further is a drag, not a click

    struct Click { int x = 0, y = 0; bool keep = false; bool pending = false; } click;
    struct Space { double t[3] = {0, 0, 0}, r[3] = {0, 0, 0}; double at = 0; } space;

private:
    App& app_;
    double startYaw_ = 0, startPitch_ = 0;
    NCollection_Vec2<double> startPoint_;
};

class Viewer {
public:
    explicit Viewer(App& app) : app_(app), ctl(app) {}
    bool init(HWND hwnd, std::string& problem);

    // window messages for the view (mouse, keys, size, raw input). True if handled.
    bool message(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp);
    // one HID report from a 3D mouse; the same path WM_INPUT uses. True if the view will move.
    bool spaceMouse(unsigned long vendor, unsigned long product, const unsigned char* data, unsigned size);

    bool applySpace();                     // move the camera by the 3D mouse; true while it is moving
    void render();                         // OpenCASCADE draws the frame (no swap)
    void resized(bool minimized = false);

    // the camera, in the browser window's terms: look from a direction, home, fit
    void lookFrom(const V3& from, double yawIfVertical = 1e9);
    void home(const V3& lo, const V3& hi);
    void fit(const V3& lo, const V3& hi);
    void turn(double yawDelta);            // turn about the vertical through the view's centre
    V3 from() const;                       // from the target toward the eye
    gp_Pnt pivot() const;                  // what the view turns about: the point at the middle of the free space
    void centreOn(const gp_Pnt& p);        // move the camera so p sits at the middle of the free space
    json viewJson() const;                 // the state's "view"

    occ::handle<OpenGl_GraphicDriver> driver;
    occ::handle<V3d_Viewer> viewer;
    occ::handle<V3d_View> view;
    occ::handle<AIS_InteractiveContext> ctx;
    occ::handle<WNT_Window> window;
    Controller ctl;
    HDC hdc = nullptr;
    double dpiScale = 1.0;
    bool dragging = false;
    int spaceEvents = 0;                   // 3D mouse reports taken (real or made up)
    // the graphics card, for the report: OpenCASCADE's own error messages, frames it left black that were drawn
    // again in full, and GL errors that other drawing left pending before the view drew
    int glMessages = 0, glRedrawn = 0, glPending = 0;
    json glJson() const;

    // the space the panels leave free (State::covered), in window pixels
    struct Free { int W = 1, H = 1; double dx = 0, dy = 0, w = 1, h = 1, mmPerPx = 1; };
    Free free() const;

private:
    App& app_;
    double smooth_[6] = {0, 0, 0, 0, 0, 0};
    double spaceT_ = 0;
public:
    void yawPitch(double& yaw, double& pitch) const;
    void setYawPitch(double yaw, double pitch);
    // the window's one drag turn: from the yaw and pitch a drag began with, by the window pixels moved since
    void dragTurn(double startYaw, double startPitch, double dx, double dy);
};
