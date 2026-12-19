#include "common.h"
#include "app.h"
#include "bridge.h"
#include "capture.h"
#include "helper.h"
#include "overlay.h"
#include "scene.h"
#include "timeline.h"
#include "viewer.h"

#include <GL/gl.h>
#include <Standard_Version.hxx>

#include <algorithm>
#include <fstream>

App::App() = default;
App::~App() = default;

bool App::init(HWND h, std::string& problemWords) {
    hwnd = h;
    started = nowSeconds();
    state.allParts = opt.allParts;
    state.status = "Starting the tool server";
    viewer = std::make_unique<Viewer>(*this);
    if (!viewer->init(hwnd, problemWords)) return false;
    scene = std::make_unique<Scene>(*this);
    overlay = std::make_unique<Overlay>();
    if (!overlay->init(hwnd, viewer->dpiScale, problemWords)) return false;
    modules.push_back(makeSectionModule());
    modules.push_back(makePanelsModule());
    modules.push_back(makeCaughtModule());
    for (auto& m : modules) m->setup(*this);
    helper = std::make_unique<Helper>(opt);
    // where the tool server keeps its sessions: --home, else its default beside app.py
    std::vector<std::string> homes;
    if (!opt.home.empty()) homes.push_back(opt.home);
    std::string root = findRoot(exeFolder());
    if (!root.empty()) homes.push_back(root + "\\prometheus\\sessions");
    bridge = std::make_unique<Bridge>(opt.port, hwnd, helper.get(), homes);
    bridge->start();
    const GLubyte* renderer = glGetString(GL_RENDERER);
    const GLubyte* version = glGetString(GL_VERSION);
    report["window"] = {{"opencascade", OCC_VERSION_COMPLETE}, {"gl_renderer", renderer ? (const char*)renderer : ""},
                        {"gl_version", version ? (const char*)version : ""}, {"msaa", viewer->view->RenderingParams().NbMsaaSamples},
                        {"vsync", viewer->driver->Options().swapInterval}, {"dpi_scale", viewer->dpiScale}, {"font", overlay->font}};
    report["port"] = opt.port;
    report["problems"] = json::array();
    return true;
}

void App::shutdown() {
    // The bridge's threads are detached by stop() and may still be in a call to the tool server; one that returned
    // as the window closed used to read the freed Bridge (a crash on leaving, bridge.cpp pollLoop, seen once in 21
    // test runs against a server that answers every second). The object is kept for them: the process is ending.
    if (bridge) { bridge->stop(); (void)bridge.release(); }
    if (helper) helper->stop();
    if (overlay) overlay->shutdown();
}

void App::problem(const std::string& words) {
    report["problems"].push_back(words);
    logLine("problem: " + words);
}

void App::say(const std::string& text) { state.text = text; }

void App::setOpening(double t) {
    t = clampd(t, 0, 1);
    if (t == state.opening) return;
    state.opening = t;
    scene->place();
    dirty = true;
}

void App::glideTo(double t) {
    state.glide = State::Glide{true, state.opening, clampd(t, 0, 1), nowSeconds(), 0.32};
    dirty = true;
}

void App::stepBy(int dir) {
    Part* p = state.part();
    int n = p ? nSeg(*p) : 0;
    if (!n) return;
    double t = state.glide.on ? state.glide.b : state.opening;
    if (dir > 0) { for (int i = 0; i <= n; ++i) if (i / (double)n > t + 1e-6) return glideTo(i / (double)n); }
    else { for (int i = n; i >= 0; --i) if (i / (double)n < t - 1e-6) return glideTo(i / (double)n); }
}

bool App::setPart(int i, bool byHand) {
    if (i < 0 || i >= (int)state.parts.size()) return false;
    bool changed = i != state.cur;
    state.cur = i;
    state.highlighted.clear();
    viewer->ctx->ClearSelected(false);
    scene->refresh();
    Part& p = state.parts[i];
    if (changed) viewer->fit(p.envLo, p.envHi);
    if (byHand) bridge->post("/bridge/part", json{{"part", p.name}});
    say(describeOpening(p, state.opening));
    dirty = true;
    return true;
}

void App::onStatus() {
    std::string words;
    if (bridge->helperFailed) {
        words = bridge->helperWords();
        if (!report.contains("helper")) { problem(words); report["helper"] = {{"ok", false}, {"words", words}}; }
    } else if (!bridge->helperReady) words = "Starting the tool server";
    else {
        if (!report.contains("helper"))
            report["helper"] = {{"ok", true}, {"words", bridge->helperWords()}, {"started_here", helper->startedHere()},
                                {"pid", (long long)helper->pid()}, {"root", helper->root()}};
        words = bridge->connected ? "Connected to the tool server on port " + std::to_string(opt.port)
                                  : "Not connected to the tool server on port " + std::to_string(opt.port);
        std::string pr = bridge->lastProblem();
        if (!pr.empty() && !state.shown) words += ". " + pr;
    }
    state.connected = bridge->connected;
    state.status = words;
    dirty = true;
}

void App::onResult() {
    auto r = bridge->takeResult();
    if (!r) return;
    double t0 = nowSeconds();
    std::string version = r->version;
    bool upgrade = r->upgrade;
    if (upgrade && version != state.version) return;
    json info{{"version", version}, {"fetch_s", std::round(r->fetchSeconds * 1000) / 1000}, {"step_s", std::round(r->stepSeconds * 1000) / 1000},
              {"parts", r->parts.size()}, {"problems", r->problems}};
    for (auto& w : r->problems) logLine("result problem: " + w);
    scene->install(std::move(r));
    info["install_s"] = std::round((nowSeconds() - t0) * 1000) / 1000;
    int pieces = 0, lumps = 0, built = 0, exact = 0;
    json checking = json::object();                         // parts whose exact build is still going on, in words
    for (auto& p : state.parts) {
        pieces += (int)p.pieces.size(); lumps += (int)p.caught.size(); built += p.built; exact += !p.shape.IsNull();
        if (!p.checking.empty()) checking[p.name] = {{"words", p.checking}, {"stage", p.checkingStage}, {"lumps_drawn", p.caught.size()}};
    }
    info["checking"] = checking;
    info["pieces"] = pieces;
    info["lumps"] = lumps;
    info["built_parts"] = built;
    info["exact_parts"] = exact;
    info["current"] = state.part() ? state.part()->name : "";
    report["result"] = info;
    info["upgrade"] = upgrade;
    resultSeenVersion = version;
    resultSeenAt = nowSeconds();
    // the browser says it has shown a result once it is drawn; this window draws before the next message
    frame();
    if (!upgrade) bridge->shown(version);
    onStatus();
}

void App::onJobs() {
    Job job;
    while (bridge->takeJob(job)) {
        logLine("bridge call " + std::to_string(job.n) + " " + job.call + " " + job.args.dump().substr(0, 200));
        runJob(job);
    }
}

void App::tick() {
    double now = nowSeconds();
    // minimized, the window draws nothing, so a picture would wait for the tool server's 20 s and fail without a
    // reason: say why at once instead
    if (!pictureJobs.empty() && IsIconic(hwnd)) {
        for (long long n : pictureJobs)
            bridge->refuse(n, "it is minimized, so there is nothing on screen to take; restore it from the taskbar first.");
        report["pictures_refused_minimized"] = (int)report.value("pictures_refused_minimized", 0) + (int)pictureJobs.size();
        logLine("picture refused: the window is minimized");
        pictureJobs.clear();
    }
    if (state.glide.on) {
        auto& g = state.glide;
        double k = clampd((now - g.t0) / g.seconds, 0, 1);
        double e = k < 0.5 ? 4 * k * k * k : 1 - std::pow(-2 * k + 2, 3) / 2;
        setOpening(g.a + (g.b - g.a) * e);
        if (k >= 1) g.on = false;
        dirty = true;
    }
    automation();
}

DWORD App::waitMs() {
    // minimized, no frame is drawn, so `dirty` is never cleared: not waiting then spun a whole core (round 5). The
    // window waits for its messages instead (results, jobs, the restore), ticking glides and automation as before.
    bool iconic = hwnd && IsIconic(hwnd);
    if (!iconic && (dirty || state.glide.on || spinLeft > 0)) return 0;
    bool automating = !opt.shot.empty() || opt.spin || opt.spaceTest || opt.clickTest || opt.quit;
    return automating || (iconic && (state.glide.on || spinLeft > 0)) ? 50 : INFINITE;
}

void App::frame() {
    double t0 = nowSeconds();
    if (viewer->ctl.click.pending) {
        viewer->ctl.click.pending = false;
        bool taken = false;                                // a module may take the click (the section's face choosing)
        for (auto& m : modules) if (m->click(*this, viewer->ctl.click.x, viewer->ctl.click.y, viewer->ctl.click.keep)) { taken = true; break; }
        json rec = taken ? json() : scene->click(viewer->ctl.click.x, viewer->ctl.click.y, viewer->ctl.click.keep);
        if (!rec.is_null()) logLine("click " + rec.dump());
    }
    bool measuring = spinLeft > 0;
    if (measuring) { glFinish(); t0 = nowSeconds(); }      // the last swap is done: time only this frame's drawing
    for (auto& m : modules) m->draw3d(*this);
    bool spaceMoving = viewer->applySpace();
    viewer->render();
    overlay->frame(*this);
    if (measuring) glFinish();
    double t1 = nowSeconds();
    if (pendingCapture || !pictureJobs.empty()) finishCapture();
    SwapBuffers(viewer->hdc);
    double t2 = nowSeconds();
    state.lastFrameMs = (t1 - t0) * 1000;
    dirty = viewer->ctl.wantsNextFrame() || state.glide.on || spaceMoving;
    if (spinLeft > 0) {
        if (spinLast > 0) spinFrame.push_back((t2 - spinLast) * 1000);
        spinWork.push_back((t1 - t0) * 1000);
        spinLast = t2;
        viewer->turn(2 * 3.14159265358979 / 360);          // one degree a frame
        if (--spinLeft == 0) {
            auto stats = [](std::vector<double> v) {
                if (v.empty()) return json();
                std::sort(v.begin(), v.end());
                auto at = [&](double q) { return v[std::min(v.size() - 1, (size_t)std::floor(q * (v.size() - 1) + 0.5))]; };
                return json{{"n", v.size()}, {"median_ms", std::round(at(0.5) * 100) / 100}, {"p95_ms", std::round(at(0.95) * 100) / 100},
                            {"worst_ms", std::round(v.back() * 100) / 100}, {"over_33ms", std::count_if(v.begin(), v.end(), [](double x) { return x > 33; })}};
            };
            RECT rc;
            GetClientRect(hwnd, &rc);
            report["spin"] = {{"frames", opt.spin}, {"size", {rc.right - rc.left, rc.bottom - rc.top}},
                              {"triangles_shown", scene->triangles()}, {"objects", scene->objects()},
                              {"frame_interval", stats(spinFrame)}, {"frame_work", stats(spinWork)},
                              {"note", std::string(opt.vsync ? "frame_interval is swap to swap with vertical sync on (the screen's rate caps it); "
                                                  : "frame_interval is swap to swap with vertical sync OFF (--no-vsync): as fast as frames come; ") +
                                       "frame_work is the time to draw the view and panels, from a finished GPU to glFinish before the swap"}};
            spinDone = true;
            spinning = false;
        }
        dirty = true;
    }
}

void App::finishCapture() {
    RECT rc;
    GetClientRect(hwnd, &rc);
    int w = rc.right - rc.left, h = rc.bottom - rc.top;
    if (w <= 0 || h <= 0) return;
    Pixels px = readBackBuffer(w, h);
    if (pendingCapture) {
        pendingCapture = false;
        bool ok = writePng(shotFile, px);
        report["shot"] = {{"file", shotFile}, {"ok", ok}, {"size", {w, h}}};
        if (!ok) problem("Could not write the picture to " + shotFile + ".");
        shotDone = true;
    }
    if (!pictureJobs.empty()) {
        std::string url = jpegDataUrl(px);
        for (long long n : pictureJobs) bridge->answer(n, url);
        report["pictures"] = (int)report.value("pictures", 0) + (int)pictureJobs.size();
        pictureJobs.clear();
    }
}

void App::automation() {
    double now = nowSeconds();
    if (opt.quit && opt.timeout > 0 && now - started > opt.timeout && !quitting) {
        problem("Stopped after " + std::to_string((int)opt.timeout) + " s (--timeout) before everything asked for was done.");
        writeReport();
        quitting = true;
        DestroyWindow(hwnd);
        return;
    }
    if (bridge && bridge->helperFailed && opt.quit && !quitting) {
        writeReport();
        quitting = true;
        DestroyWindow(hwnd);
        return;
    }
    bool settled = state.shown && now - resultSeenAt >= opt.settle;
    if (!settled) return;
    if (!openingDone_) {
        if (opt.opening >= 0) setOpening(opt.opening);
        if (state.allParts && !state.parts.empty()) {          // every part shown: frame them all, from home
            V3 lo = state.parts[0].envLo, hi = state.parts[0].envHi;
            for (auto& q : state.parts)
                for (int k = 0; k < 3; ++k) { lo[k] = std::min(lo[k], q.envLo[k]); hi[k] = std::max(hi[k], q.envHi[k]); }
            viewer->home(lo, hi);
        }
        openingDone_ = true;
        return;
    }
    if (!opt.shot.empty() && !shotDone) {
        if (!pendingCapture) { shotFile = opt.shot; pendingCapture = true; dirty = true; }
        return;
    }
    if (opt.clickTest && !clickDone) {
        RECT rc;
        GetClientRect(hwnd, &rc);
        int x = (rc.right - rc.left) / 2, y = (rc.bottom - rc.top) / 2;
        if (clickStage == 0) {
            // through the window's own message path: move, press, release, the way a hand click arrives
            LPARAM at = MAKELPARAM(x, y);
            PostMessageW(hwnd, WM_MOUSEMOVE, 0, at);
            PostMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, at);
            PostMessageW(hwnd, WM_LBUTTONUP, 0, at);
            clickStage = 1;
            clickAt_ = now;
            return;
        }
        if (now - clickAt_ < 4.0) return;                 // time for a tool to ask what was clicked
        report["click_test"] = {{"at", {x, y}}, {"record", state.lastClick}};
        clickDone = true;
    }
    if (opt.inputTest && inputStage_ >= 0) { if (inputTest()) return; }
    if (opt.spaceTest && !spaceDone) {
        // made-up SpaceMouse reports (report id 2: rotation, three little-endian 16-bit values) fed through the
        // same function WM_INPUT calls, one per frame, as a device sends them
        if (spaceStage == 0) {
            spaceBefore_ = viewer->viewJson();
            spaceStage = 1;
            spaceSent_ = 0;
        }
        // --test space.slide=1: slide and push the cap instead (report id 1, translation): the view pans and zooms
        bool slide = opt.test.count("space.slide") > 0;
        if (spaceStage == 1) {
            unsigned char pkt[7] = {(unsigned char)(slide ? 1 : 2), 0, 0, 0, 0, 0, 0};
            short rz = 250;                               // twist the cap: turn about the vertical
            short t[3] = {250, -150, 100};                // slide right, push in (zoom), slide up or down
            if (slide) memcpy(pkt + 1, t, 6);
            else memcpy(pkt + 5, &rz, 2);
            viewer->spaceMouse(0x256F, 0xC62E, pkt, sizeof pkt);
            if (++spaceSent_ >= 60) {
                unsigned char rest[7] = {(unsigned char)(slide ? 1 : 2), 0, 0, 0, 0, 0, 0};
                viewer->spaceMouse(0x256F, 0xC62E, rest, sizeof rest);
                spaceStage = 2;
            }
            dirty = true;
            return;
        }
        json after = viewer->viewJson();
        V3 a{spaceBefore_["from"][0], spaceBefore_["from"][1], spaceBefore_["from"][2]};
        V3 b{after["from"][0], after["from"][1], after["from"][2]};
        double angle = std::acos(clampd(dot3(unit3(a), unit3(b)), -1, 1)) * 180 / 3.14159265358979;
        report["space_test"] = {{"packets", spaceSent_ + 1}, {"events_taken", viewer->spaceEvents}, {"before", spaceBefore_},
                                {"after", after}, {"turned_deg", std::round(angle * 100) / 100},
                                {"note", "made-up packets through Viewer::spaceMouse, the function WM_INPUT calls; no real device was connected"}};
        spaceDone = true;
        Part* p = state.part();
        if (p) viewer->home(p->envLo, p->envHi);
        dirty = true;
        return;
    }
    if (opt.spin && !spinDone) {
        if (!spinning) { spinning = true; spinLeft = opt.spin; spinLast = 0; spinFrame.clear(); spinWork.clear(); dirty = true; }
        return;
    }
    if (opt.quit && !quitting) {
        writeReport();
        quitting = true;
        DestroyWindow(hwnd);
    } else if (!opt.report.empty() && !reportWritten_) {
        writeReport();
        reportWritten_ = true;
    }
}

void App::writeReport() {
    if (opt.report.empty()) return;
    report["bridge_connected"] = bridge ? (bool)bridge->connected : false;
    if (viewer) report["gl"] = viewer->glJson();
    report["status"] = state.status;
    report["seconds"] = std::round((nowSeconds() - started) * 100) / 100;
    std::ofstream f(wide(opt.report), std::ios::binary);
    f << report.dump(1);
}

// Mouse input made up as window messages, so it takes exactly the path a hand on the mouse takes:
// wndProc -> Viewer::message -> WNT_Window::ProcessMessage -> the view controller. Returns true while busy.
bool App::inputTest() {
    double now = nowSeconds();
    if (!synth_.empty()) {                                 // one message a frame, as a hand's mouse sends them
        MSG m = synth_.front();
        synth_.pop_front();
        if (m.message == WM_LBUTTONDOWN || m.message == WM_RBUTTONDOWN || m.message == WM_MBUTTONDOWN) {
            // Windows sends a mouse move from the real cursor when a press takes the mouse (SetCapture): the
            // cursor is put where the made-up press is, and put back at the end of the test
            POINT sp{(short)LOWORD(m.lParam), (short)HIWORD(m.lParam)};
            ClientToScreen(hwnd, &sp);
            SetCursorPos(sp.x, sp.y);
        }
        PostMessageW(hwnd, m.message, m.wParam, m.lParam);
        inputAt_ = now;
        dirty = true;
        return true;
    }
    if (now - inputAt_ < 0.3) return true;                  // let the last frames run before reading the camera
    inputAt_ = now;
    RECT rc;
    GetClientRect(hwnd, &rc);
    int W = rc.right - rc.left, H = rc.bottom - rc.top, cx = W / 2, cy = H / 2;
    auto post = [&](UINT m, WPARAM w, int x, int y) {
        MSG msg{};
        msg.message = m;
        msg.wParam = w;
        msg.lParam = MAKELPARAM(x, y);
        synth_.push_back(msg);
    };
    auto yp = [&]() { double y, p; viewer->yawPitch(y, p); return std::make_pair(y, p); };
    auto pixelWorld = [&](int x, int y) {
        double X, Y, Z;
        viewer->view->Convert(x, y, X, Y, Z);
        gp_Dir d = viewer->view->Camera()->Direction();
        gp_Pnt c = viewer->view->Camera()->Center();
        double k = (X - c.X()) * d.X() + (Y - c.Y()) * d.Y() + (Z - c.Z()) * d.Z();
        return V3{X - d.X() * k, Y - d.Y() * k, Z - d.Z() * k};
    };
    switch (inputStage_) {
    case 0: {                                              // a left drag across: turns about the vertical
        GetCursorPos(&cursorWas_);
        auto [y0, p0] = yp();
        inputLog_["turn"] = {{"yaw_before", y0}, {"pitch_before", p0}};
        inputLog_["clicks_before"] = state.clickSeq;
        post(WM_MOUSEMOVE, 0, cx, cy);
        post(WM_LBUTTONDOWN, MK_LBUTTON, cx, cy);
        for (int i = 1; i <= 20; ++i) post(WM_MOUSEMOVE, MK_LBUTTON, cx + i * 15, cy);
        post(WM_LBUTTONUP, 0, cx + 300, cy);
        break;
    }
    case 1: {
        auto [y1, p1] = yp();
        inputLog_["turn"]["yaw_after"] = y1;
        inputLog_["turn"]["pitch_after"] = p1;
        inputLog_["turn"]["drag_px"] = 300;
        // a long drag down and up again: the view must stop at straight down and up, never roll over
        post(WM_LBUTTONDOWN, MK_LBUTTON, cx, cy);
        for (int i = 1; i <= 40; ++i) post(WM_MOUSEMOVE, MK_LBUTTON, cx, cy + i * 40);
        post(WM_LBUTTONUP, 0, cx, cy + 1600);
        break;
    }
    case 2: {
        auto [y2, p2] = yp();
        gp_Dir up = viewer->view->Camera()->Up();
        inputLog_["tilt"] = {{"drag_px", 1600}, {"pitch_after", p2}, {"up_after", {up.X(), up.Y(), up.Z()}}};
        post(WM_LBUTTONDOWN, MK_LBUTTON, cx, cy);
        for (int i = 1; i <= 40; ++i) post(WM_MOUSEMOVE, MK_LBUTTON, cx, cy - i * 40);
        post(WM_LBUTTONUP, 0, cx, cy - 1600);
        break;
    }
    case 3: {
        auto [y3, p3] = yp();
        gp_Dir up = viewer->view->Camera()->Up();
        inputLog_["tilt"]["pitch_back"] = p3;
        inputLog_["tilt"]["up_back"] = {up.X(), up.Y(), up.Z()};
        // a right drag pans: the centre moves, the direction does not
        inputLog_["pan"] = {{"before", viewer->viewJson()}};
        post(WM_RBUTTONDOWN, MK_RBUTTON, cx, cy);
        for (int i = 1; i <= 10; ++i) post(WM_MOUSEMOVE, MK_RBUTTON, cx + i * 20, cy + i * 10);
        post(WM_RBUTTONUP, 0, cx + 200, cy + 100);
        break;
    }
    case 4: {
        inputLog_["pan"]["after"] = viewer->viewJson();
        // the wheel toward a point a quarter in from the left: that point stays under the cursor
        int wx = W / 4, wy = H / 3;
        wheelWorld_ = pixelWorld(wx, wy);
        inputLog_["wheel"] = {{"at_px", {wx, wy}}, {"world_before", round3(wheelWorld_, 3)}, {"mmHigh_before", viewer->viewJson()["mmHigh"]}};
        POINT sp{wx, wy};
        ClientToScreen(hwnd, &sp);
        post(WM_MOUSEMOVE, 0, wx, wy);
        for (int i = 0; i < 3; ++i) post(WM_MOUSEWHEEL, MAKEWPARAM(0, WHEEL_DELTA), sp.x, sp.y);
        break;
    }
    case 5: {
        int wx = W / 4, wy = H / 3;
        V3 after = pixelWorld(wx, wy);
        V3 d = sub3(after, wheelWorld_);
        inputLog_["wheel"]["world_after"] = round3(after, 3);
        inputLog_["wheel"]["mmHigh_after"] = viewer->viewJson()["mmHigh"];
        inputLog_["wheel"]["drift_mm"] = std::round(std::sqrt(dot3(d, d)) * 1000) / 1000;
        SetCursorPos(cursorWas_.x, cursorWas_.y);
        inputLog_["clicks_after"] = state.clickSeq;    // drags are not clicks: this stays as it was
        report["input_test"] = inputLog_;
        Part* p = state.part();
        if (p) viewer->home(p->envLo, p->envHi);
        inputStage_ = -1;
        return true;
    }
    }
    ++inputStage_;
    dirty = true;
    return true;
}
