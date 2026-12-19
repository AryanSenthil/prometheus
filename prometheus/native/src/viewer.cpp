#include "common.h"
#include "viewer.h"
#include "app.h"

#include <Aspect_DisplayConnection.hxx>
#include <V3d_AmbientLight.hxx>
#include <V3d_DirectionalLight.hxx>
#include <Bnd_Box.hxx>
#include <Graphic3d_Camera.hxx>
#include <Message.hxx>
#include <Message_Messenger.hxx>
#include <Message_Printer.hxx>
#include <Prs3d_Drawer.hxx>
#include <WNT_HIDSpaceMouse.hxx>
#include <imgui.h>

#include <GL/gl.h>
#include <atomic>

#include "mesh_prs.h"

static const double HOME_YAW = -0.82, HOME_PITCH = 0.52;     // the browser window's home view

// OpenCASCADE's own warnings and errors from the graphics card (a frame buffer it could not make, a copy that
// failed) go to its default messenger, which in a window app prints nowhere: they go to the log here, the first
// 60 of them, so a tester's log says why a view went wrong. A failed copy of the drawn view to the window leaves
// the view black (OpenCASCADE clears the window to black before it copies): that raises g_viewLost, and
// Viewer::render draws the frame again in full.
namespace {
std::atomic<int> g_glMessages{0};
std::atomic<bool> g_viewLost{false};
class GlLog : public Message_Printer {
protected:
    void send(const TCollection_AsciiString& text, const Message_Gravity g) const override {
        if (g < Message_Warning) return;
        if (g >= Message_Alarm && (text.Search("blitting has failed") >= 0 || text.Search("initialization has failed") >= 0))
            g_viewLost = true;
        if (g_glMessages++ >= 60) return;
        std::string t = text.ToCString();
        for (auto& c : t) if (c == '\n' || c == '\r') c = ' ';
        logLine("opencascade: " + t.substr(0, 400));
    }
};
}

bool Controller::UpdateMouseClick(const NCollection_Vec2<int>& point, Aspect_VKeyMouse button, Aspect_VKeyFlags modifiers,
                                  bool isDoubleClick) {
    (void)isDoubleClick;
    logLine("mouse click at " + std::to_string(point.x()) + "," + std::to_string(point.y()) + " button " + std::to_string((int)button));
    if (button != Aspect_VKeyMouse_LeftButton) return false;
    click.x = point.x();
    click.y = point.y();
    click.keep = (modifiers & (Aspect_VKeyFlags_SHIFT | Aspect_VKeyFlags_CTRL)) != 0;
    click.pending = true;
    app_.dirty = true;
    return true;
}

bool Controller::Update3dMouse(const WNT_HIDSpaceMouse& ev) {
    bool idle = false;
    if (ev.IsTranslation()) {
        NCollection_Vec3<double> t = ev.Translation(idle, false);
        for (int k = 0; k < 3; ++k) space.t[k] = idle ? 0 : t[k];
    }
    if (ev.IsRotation()) {
        NCollection_Vec3<double> r = ev.Rotation(idle, false);
        for (int k = 0; k < 3; ++k) space.r[k] = idle ? 0 : r[k];
    }
    space.at = nowSeconds();
    app_.dirty = true;
    return true;
}

void Controller::handleOrbitRotation(const occ::handle<V3d_View>&, const gp_Pnt&, bool) {
    Viewer& v = *app_.viewer;
    if (myGL.OrbitRotation.ToStart) {
        v.yawPitch(startYaw_, startPitch_);
        startPoint_ = myGL.OrbitRotation.PointStart;
    }
    if (!myGL.OrbitRotation.ToRotate) return;
    v.dragTurn(startYaw_, startPitch_, myGL.OrbitRotation.PointTo.x() - startPoint_.x(), myGL.OrbitRotation.PointTo.y() - startPoint_.y());
}

// A drag's turn, from the yaw and pitch the drag began with, by the window pixels moved since: the one turn of the
// window, for a drag on the model and a drag on the corner axes alike. The browser turns 0.0062 radians per CSS
// pixel; here pixels are the screen's own. The tilt stops at 89 degrees either way.
void Viewer::dragTurn(double startYaw, double startPitch, double dx, double dy) {
    const double perPixel = 0.0062 / dpiScale;
    double yaw = startYaw - dx * perPixel;
    double pitch = clampd(startPitch + dy * perPixel, -1.5533, 1.5533);    // 89 degrees
    setYawPitch(yaw, pitch);
}

void Controller::handleViewRedraw(const occ::handle<AIS_InteractiveContext>& ctx, const occ::handle<V3d_View>& view) {
    AIS_ViewController::handleViewRedraw(ctx, view);
    if (toAskNextFrame()) app_.dirty = true;
}

bool Viewer::init(HWND hwnd, std::string& problem) {
    UINT dpi = GetDpiForWindow(hwnd);
    dpiScale = dpi ? dpi / 96.0 : 1.0;
    {
        occ::handle<Message_Printer> log = new GlLog();
        log->SetTraceLevel(Message_Warning);
        Message::DefaultMessenger()->AddPrinter(log);
    }
    occ::handle<Aspect_DisplayConnection> disp = new Aspect_DisplayConnection();
    driver = new OpenGl_GraphicDriver(disp, false);
    driver->ChangeOptions().buffersNoSwap = true;        // the window swaps, after the panels are drawn on top
    driver->ChangeOptions().buffersOpaqueAlpha = true;
    driver->ChangeOptions().swapInterval = app_.opt.vsync ? 1 : 0;    // vertical sync (off only with --no-vsync, to measure)
    viewer = new V3d_Viewer(driver);
    // the browser window's light (app.js LOOKS, pm-gl.js): a strong even light so every colour reads as itself,
    // one key light from over the viewer's left shoulder and a weak fill, both fixed to the camera
    {
        occ::handle<V3d_AmbientLight> amb = new V3d_AmbientLight(Quantity_NOC_WHITE);
        amb->SetIntensity(0.54f);
        occ::handle<V3d_DirectionalLight> key = new V3d_DirectionalLight(gp_Dir(0.45, -0.62, -0.64), Quantity_NOC_WHITE, true);
        key->SetIntensity(0.42f);
        occ::handle<V3d_DirectionalLight> fill = new V3d_DirectionalLight(gp_Dir(-0.7, -0.1, -0.5), Quantity_NOC_WHITE, true);
        fill->SetIntensity(0.12f);
        for (auto& l : {occ::handle<V3d_Light>(amb), occ::handle<V3d_Light>(key), occ::handle<V3d_Light>(fill)}) {
            viewer->AddLight(l);
            viewer->SetLightOn(l);
        }
    }
    viewer->SetDefaultTypeOfView(V3d_ORTHOGRAPHIC);
    ctx = new AIS_InteractiveContext(viewer);
    ctx->SetPixelTolerance((int)std::lround(3 * dpiScale));
    Quantity_Color accent = hexColour("#2f6bff");
    for (auto kind : {Prs3d_TypeOfHighlight_Dynamic, Prs3d_TypeOfHighlight_LocalDynamic}) {
        ctx->HighlightStyle(kind)->SetColor(accent);
        ctx->HighlightStyle(kind)->SetTransparency(0.35f);
    }
    for (auto kind : {Prs3d_TypeOfHighlight_Selected, Prs3d_TypeOfHighlight_LocalSelected}) {
        ctx->HighlightStyle(kind)->SetColor(hexColour("#1f4fd1"));
        ctx->HighlightStyle(kind)->SetTransparency(0.15f);
    }

    view = viewer->CreateView();
    view->SetImmediateUpdate(false);
    window = new WNT_Window((Aspect_Handle)hwnd);
    view->SetWindow(window);
    Graphic3d_RenderingParams& rp = view->ChangeRenderingParams();
    rp.NbMsaaSamples = 4;                                  // 4x anti-aliasing
    rp.Resolution = (unsigned int)std::lround(96 * dpiScale);
    rp.TransparencyMethod = Graphic3d_RTM_BLEND_OIT;       // see-through halves without sorting artefacts
    view->SetBgGradientColors(hexColour("#f7f9fb"), hexColour("#dfe4e9"), Aspect_GradientFillMethod_Vertical, false);
    view->Camera()->SetProjectionType(Graphic3d_Camera::Projection_Orthographic);
    view->SetProj(V3d_XposYnegZpos, false);

    // the browser window's mouse: left drag turns, Shift+left and the middle and right buttons pan
    // (Shift+middle turns), the wheel zooms toward the cursor, a click (no drag) picks
    auto& g = ctl.ChangeMouseGestureMap();
    g.Clear();
    g.Bind(Aspect_VKeyMouse_LeftButton, AIS_MouseGesture_RotateOrbit);
    g.Bind(Aspect_VKeyMouse_LeftButton | Aspect_VKeyFlags_CTRL, AIS_MouseGesture_RotateOrbit);
    g.Bind(Aspect_VKeyMouse_LeftButton | Aspect_VKeyFlags_SHIFT, AIS_MouseGesture_Pan);
    g.Bind(Aspect_VKeyMouse_MiddleButton, AIS_MouseGesture_Pan);
    g.Bind(Aspect_VKeyMouse_MiddleButton | Aspect_VKeyFlags_SHIFT, AIS_MouseGesture_RotateOrbit);
    g.Bind(Aspect_VKeyMouse_RightButton, AIS_MouseGesture_Pan);
    ctl.ChangeMouseSelectionSchemes().Clear();             // clicks are the app's (Controller::UpdateMouseClick)
    ctl.SetNavigationMode(AIS_NavigationMode_Orbit);
    ctl.SetRotationMode(AIS_RotationMode_CameraAt);        // turn about the view's centre, as the browser does
    ctl.SetLockOrbitZUp(true);                             // +Z stays up: turning never rolls or flips over
    ctl.SetShowRotateCenter(false);
    ctl.SetShowPanAnchorPoint(false);
    ctl.SetStickToRayOnZoom(true);
    ctl.SetAllowZFocus(false);
    window->RegisterRawInputDevices(WNT_Window::RawInputMask_SpaceMouse);

    view->MustBeResized();
    view->Redraw();
    hdc = GetDC(hwnd);
    if (!hdc) { problem = "Windows gave no drawing surface for the window."; return false; }
    return true;
}

// A new size. The view must also be marked for a full redraw: a resize alone leaves OpenCASCADE free to draw the
// next frame as an "immediate" redraw, which copies its anti-aliased picture, still at the old size, to the window
// at the new size. That copy fails (GL_INVALID_OPERATION: a multisampled copy must keep its size), the window
// stays black where the view is, and OpenCASCADE then turns anti-aliasing off for the rest of the run. A full
// redraw makes its buffers again at the new size first. Minimized (0 x 0) there is nothing to size.
// --test viewer.resize_as_before=1 leaves the full redraw out, as before this fix, to try the repair in render().
void Viewer::resized(bool minimized) {
    if (!view.IsNull() && !minimized) {
        view->MustBeResized();
        if (!app_.opt.test.count("viewer.resize_as_before")) view->Invalidate();
    }
    app_.dirty = true;
}

json Viewer::glJson() const {
    return json{{"opencascade_messages", glMessages}, {"black_frames_redrawn", glRedrawn}, {"gl_errors_pending_before_view", glPending}};
}

bool Viewer::spaceMouse(unsigned long vendor, unsigned long product, const unsigned char* data, unsigned size) {
    if (vendor != WNT_HIDSpaceMouse::VENDOR_ID_LOGITECH && vendor != WNT_HIDSpaceMouse::VENDOR_ID_3DCONNEXION) return false;
    WNT_HIDSpaceMouse ev(product, data, size);
    ++spaceEvents;
    bool moved = ctl.Update3dMouse(ev);
    app_.dirty = true;
    return moved;
}

bool Viewer::message(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    if (window.IsNull()) return false;
    switch (msg) {
    case WM_INPUT: {
        UINT size = 0;
        GetRawInputData((HRAWINPUT)lp, RID_INPUT, nullptr, &size, sizeof(RAWINPUTHEADER));
        if (!size) return false;
        std::vector<BYTE> buf(size);
        if (GetRawInputData((HRAWINPUT)lp, RID_INPUT, buf.data(), &size, sizeof(RAWINPUTHEADER)) != size) return false;
        const RAWINPUT* raw = (const RAWINPUT*)buf.data();
        if (raw->header.dwType != RIM_TYPEHID) return false;
        RID_DEVICE_INFO info{};
        info.cbSize = sizeof info;
        UINT infoSize = sizeof info;
        if (GetRawInputDeviceInfoW(raw->header.hDevice, RIDI_DEVICEINFO, &info, &infoSize) != sizeof info) return false;
        spaceMouse(info.hid.dwVendorId, info.hid.dwProductId, raw->data.hid.bRawData, raw->data.hid.dwSizeHid);
        return true;
    }
    case WM_LBUTTONDOWN: case WM_MBUTTONDOWN: case WM_RBUTTONDOWN:
    case WM_LBUTTONUP: case WM_MBUTTONUP: case WM_RBUTTONUP:
    case WM_MOUSEMOVE: case WM_MOUSEWHEEL: {
        // translated here rather than by WNT_Window::ProcessMessage: through that one, made-up drags did nothing in
        // testing (the reason was not pinned down; it may skip moves it takes for touch while the cursor is hidden)
        bool down = msg == WM_LBUTTONDOWN || msg == WM_MBUTTONDOWN || msg == WM_RBUTTONDOWN;
        bool up = msg == WM_LBUTTONUP || msg == WM_MBUTTONUP || msg == WM_RBUTTONUP;
        Aspect_VKeyFlags flags = WNT_Window::MouseKeyFlagsFromEvent(wp);
        if (GetKeyState(VK_MENU) < 0) flags |= Aspect_VKeyFlags_ALT;
        if (msg == WM_MOUSEWHEEL) {
            POINT pt{(short)LOWORD(lp), (short)HIWORD(lp)};
            ScreenToClient(hwnd, &pt);
            double notches = GET_WHEEL_DELTA_WPARAM(wp) / (double)WHEEL_DELTA;
            ctl.UpdateMouseScroll(Aspect_ScrollDelta(NCollection_Vec2<int>(pt.x, pt.y), notches, flags));
            app_.dirty = true;
            return true;
        }
        NCollection_Vec2<int> pos((short)LOWORD(lp), (short)HIWORD(lp));
        Aspect_VKeyMouse buttons = WNT_Window::MouseButtonsFromEvent(wp);
        if (down) { SetCapture(hwnd); dragging = true; }
        if (msg == WM_MOUSEMOVE) ctl.UpdateMousePosition(pos, buttons, flags, false);
        else ctl.UpdateMouseButtons(pos, buttons, flags, false);
        if (up && !(wp & (MK_LBUTTON | MK_MBUTTON | MK_RBUTTON))) { ReleaseCapture(); dragging = false; }
        app_.dirty = true;
        return true;
    }
    default:
        return false;
    }
}

// The browser window's 3D mouse rule (app.js nudge): six motions, each -1..1, in the camera's frame. Turning is
// about the view's centre and keeps +Z up (tilt about the screen's right axis, spin about the vertical); slide
// moves the model across the screen; pushing the cap in zooms. Speeds per second at full deflection, smoothed so a
// stream of reports moves evenly. The device axes' signs are a guess until a real device is tried.
bool Viewer::applySpace() {
    double now = nowSeconds();
    double dt = spaceT_ > 0 ? clampd(now - spaceT_, 0.001, 0.05) : 0.016;
    spaceT_ = now;
    auto& sp = ctl.space;
    bool stale = now - sp.at > 0.25;                      // no report for a while: the cap was let go
    double raw[6] = {sp.r[0], -sp.r[2], sp.r[1], sp.t[0], -sp.t[2], -sp.t[1]};
    bool any = false;
    for (int i = 0; i < 6; ++i) {
        double v = stale ? 0 : clampd(raw[i], -1, 1);
        smooth_[i] += (v - smooth_[i]) * 0.35;
        if (std::fabs(smooth_[i]) < 1e-4) smooth_[i] = 0;
        any = any || smooth_[i] != 0;
    }
    if (!any) { spaceT_ = 0; return false; }
    const double turn = 1.8, slide = 0.9, zoom = 1.3;
    double yaw, pitch;
    yawPitch(yaw, pitch);
    pitch = clampd(pitch + smooth_[0] * turn * dt, -1.5533, 1.5533);    // stops short of straight up or down
    yaw -= smooth_[1] * turn * dt;
    setYawPitch(yaw, pitch);
    occ::handle<Graphic3d_Camera> cam = view->Camera();
    double k = cam->ViewDimensions().Y() * slide * dt;
    gp_Dir up = cam->Up(), dir = cam->Direction();
    gp_Vec right = gp_Vec(dir).Crossed(gp_Vec(up));
    gp_Vec move = right * (-smooth_[3] * k) + gp_Vec(up) * (-smooth_[4] * k);
    cam->SetEyeAndCenter(cam->Eye().Translated(move), cam->Center().Translated(move));
    cam->SetScale(cam->Scale() * std::exp(-smooth_[5] * zoom * dt));
    view->Invalidate();
    app_.dirty = true;
    return true;
}

void Viewer::setYawPitch(double yaw, double pitch) {
    double cp = std::cos(pitch);
    lookFrom({cp * std::cos(yaw), cp * std::sin(yaw), std::sin(pitch)}, yaw);
}

void Viewer::render() {
    // a GL error left by other drawing (the panels, a module) would be read by OpenCASCADE after its copy to the
    // window and taken for that copy failing: it would leave the view black and turn anti-aliasing off. Cleared
    // here, and counted.
    for (int i = 0; i < 8; ++i) {
        GLenum e = glGetError();
        if (e == GL_NO_ERROR) break;
        if (glPending++ < 5) logLine("a GL error was pending before the view drew: " + std::to_string((unsigned)e));
    }
    if (g_viewLost.exchange(false)) view->Invalidate();
    view->InvalidateImmediate();                           // redraw even when nothing moved: the panels go on top
    ctl.FlushViewEvents(ctx, view, true);
    glMessages = g_glMessages;
    if (g_viewLost.exchange(false)) {
        // OpenCASCADE could not put the view on the window this frame (it is black there): draw it again in full
        // now, which makes its buffers again at the window's size, so this frame and any picture of it show the model
        ++glRedrawn;
        logLine("the view was left black by a failed copy; drawn again in full");
        view->Invalidate();
        view->Redraw();
    }
}

void Viewer::yawPitch(double& yaw, double& pitch) const {
    V3 f = from();
    pitch = std::asin(clampd(f[2], -1, 1));
    if (std::hypot(f[0], f[1]) > 1e-4) { yaw = std::atan2(f[1], f[0]); return; }
    gp_Dir u = view->Camera()->Up();
    yaw = f[2] > 0 ? std::atan2(-u.Y(), -u.X()) : std::atan2(u.Y(), u.X());
}

V3 Viewer::from() const {
    gp_Dir d = view->Camera()->Direction();                // from the eye toward the centre
    return {-d.X(), -d.Y(), -d.Z()};
}

// The free space the panels leave (State::covered), as the browser window's inset: its middle's offset from the
// window's middle in pixels (right, down), its size, the window's size and the millimetres per pixel now.
Viewer::Free Viewer::free() const {
    Free f;
    int w = 0, h = 0;
    if (!window.IsNull()) window->Size(w, h);
    f.W = std::max(1, w);
    f.H = std::max(1, h);
    const auto& c = app_.state.covered;
    double l = c.left, r = c.right, t = c.top, b = c.bottom;
    if (t + b > f.H * 0.6) { t = 0; b = 0; }              // a very low window: use all of it (app.js measure)
    if (l + r > f.W * 0.6) { l = 0; r = 0; }
    f.dx = (l - r) / 2;
    f.dy = (t - b) / 2;
    f.w = std::max(40.0, f.W - l - r);
    f.h = std::max(40.0, f.H - t - b);
    f.mmPerPx = view.IsNull() ? 1 : view->Camera()->ViewDimensions().Y() / f.H;
    return f;
}

// the point the view turns about: what sits at the middle of the free space, on the plane through the centre
gp_Pnt Viewer::pivot() const {
    occ::handle<Graphic3d_Camera> cam = view->Camera();
    Free f = free();
    gp_Vec up(cam->Up()), right = gp_Vec(cam->Direction()).Crossed(up);
    return cam->Center().Translated(right * (f.dx * f.mmPerPx) - up * (f.dy * f.mmPerPx));
}

// put the camera so that point p sits at the middle of the free space, keeping direction and scale
void Viewer::centreOn(const gp_Pnt& p) {
    occ::handle<Graphic3d_Camera> cam = view->Camera();
    Free f = free();
    gp_Vec up(cam->Up()), right = gp_Vec(cam->Direction()).Crossed(up);
    gp_Pnt c = p.Translated(-right * (f.dx * f.mmPerPx) + up * (f.dy * f.mmPerPx));
    gp_Vec move(cam->Center(), c);
    cam->SetEyeAndCenter(cam->Eye().Translated(move), c);
}

void Viewer::lookFrom(const V3& dir, double yawIfVertical) {
    V3 f = unit3(dir);
    double yaw, pitch;
    yawPitch(yaw, pitch);
    pitch = std::asin(clampd(f[2], -1, 1));
    if (std::hypot(f[0], f[1]) > 1e-4) yaw = std::atan2(f[1], f[0]);
    else if (yawIfVertical < 1e8) yaw = yawIfVertical;
    double cp = std::cos(pitch), sp = std::sin(pitch), cy = std::cos(yaw), sy = std::sin(yaw);
    V3 e{cp * cy, cp * sy, sp}, r{-sy, cy, 0}, u = cross3(e, r);
    occ::handle<Graphic3d_Camera> cam = view->Camera();
    gp_Pnt keep = pivot();                                 // turn about the middle of the free space
    gp_Pnt c = cam->Center();
    double dist = cam->Distance();
    cam->SetEyeAndCenter(gp_Pnt(c.X() + e[0] * dist, c.Y() + e[1] * dist, c.Z() + e[2] * dist), c);
    cam->SetUp(gp_Dir(u[0], u[1], u[2]));
    centreOn(keep);
    view->Invalidate();
    app_.dirty = true;
}

// as the browser window's fit (app.js fitHalfH): the box fills 94% of the free space the panels leave, its middle
// at that space's middle
void Viewer::fit(const V3& lo, const V3& hi) {
    occ::handle<Graphic3d_Camera> cam = view->Camera();
    gp_Vec up(cam->Up()), right = gp_Vec(cam->Direction()).Crossed(up);
    double r0 = 1e300, r1 = -1e300, u0 = 1e300, u1 = -1e300;
    for (int i = 0; i < 8; ++i) {
        gp_Vec p((i & 1 ? hi : lo)[0], (i & 2 ? hi : lo)[1], (i & 4 ? hi : lo)[2]);
        double a = p.Dot(right), b = p.Dot(up);
        r0 = std::min(r0, a); r1 = std::max(r1, a); u0 = std::min(u0, b); u1 = std::max(u1, b);
    }
    Free f = free();
    double want = std::max({(r1 - r0) / (f.w * 0.94), (u1 - u0) / (f.h * 0.94), 1e-6});
    if (f.mmPerPx > 0) cam->SetScale(cam->Scale() * want / f.mmPerPx);
    gp_Vec mid((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2);
    gp_Vec dir(cam->Direction());
    gp_Vec at = right * ((r0 + r1) / 2) + up * ((u0 + u1) / 2) + dir * mid.Dot(dir);
    centreOn(gp_Pnt(at.XYZ()));
    view->Invalidate();
    app_.dirty = true;
}

void Viewer::home(const V3& lo, const V3& hi) {
    double cp = std::cos(HOME_PITCH);
    lookFrom({cp * std::cos(HOME_YAW), cp * std::sin(HOME_YAW), std::sin(HOME_PITCH)});
    fit(lo, hi);
}

void Viewer::turn(double d) {
    double yaw, pitch;
    yawPitch(yaw, pitch);
    yaw += d;
    double cp = std::cos(pitch);
    lookFrom({cp * std::cos(yaw), cp * std::sin(yaw), std::sin(pitch)}, yaw);
}

json Viewer::viewJson() const {
    double yaw, pitch;
    yawPitch(yaw, pitch);
    gp_Pnt c = pivot();
    double high = view->Camera()->ViewDimensions().Y();
    return json{{"from", round3(from(), 5)}, {"target", round3({c.X(), c.Y(), c.Z()}, 3)},
                {"mmHigh", std::round(high * 100) / 100}, {"yaw", yaw}, {"pitch", pitch}};
}
