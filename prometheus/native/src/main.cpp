// Prometheus.exe: the native window. The tools, engine, sessions and MCP door stay in the Python tool server
// (prometheus/app.py); this window speaks the window's side of its bridge, as the browser window does.
#include "common.h"
#include "app.h"
#include "bridge.h"
#include "overlay.h"
#include "viewer.h"

#include <imgui.h>
#include <shellapi.h>

#include <exception>
#include <fstream>

extern IMGUI_IMPL_API LRESULT ImGui_ImplWin32_WndProcHandler(HWND hWnd, UINT msg, WPARAM wParam, LPARAM lParam);

static App* g_app = nullptr;
static const UINT_PTR SIZING_TIMER = 0x5052;              // frames while Windows' own sizing or moving loop runs

// Words for someone who started the window wrongly: to the console or pipe that started it, to --report, and in a
// message box only when there is nowhere else (a double click in Explorer).
static void refuse(const std::string& words, const std::string& report) {
    bool said = false;
    HANDLE err = GetStdHandle(STD_ERROR_HANDLE);
    if (err && err != INVALID_HANDLE_VALUE && GetFileType(err) != FILE_TYPE_UNKNOWN) {
        std::string line = words + "\n";
        DWORD n = 0;
        said = WriteFile(err, line.data(), (DWORD)line.size(), &n, nullptr) && n == line.size();
    }
    if (!said && AttachConsole(ATTACH_PARENT_PROCESS)) {
        HANDLE con = CreateFileW(L"CONOUT$", GENERIC_WRITE, FILE_SHARE_WRITE, nullptr, OPEN_EXISTING, 0, nullptr);
        if (con != INVALID_HANDLE_VALUE) {
            std::wstring line = L"\n" + wide(words) + L"\n";
            DWORD n = 0;
            said = WriteConsoleW(con, line.data(), (DWORD)line.size(), &n, nullptr);
            CloseHandle(con);
        }
    }
    if (!report.empty()) {
        std::ofstream f(wide(report), std::ios::binary);
        f << json{{"refused", words}}.dump(1);
        said = true;
    }
    if (!said) MessageBoxW(nullptr, wide(words).c_str(), L"Prometheus", MB_OK | MB_ICONINFORMATION);
}

static bool isMouse(UINT m) {
    return m == WM_MOUSEMOVE || m == WM_LBUTTONDOWN || m == WM_LBUTTONUP || m == WM_MBUTTONDOWN || m == WM_MBUTTONUP ||
           m == WM_RBUTTONDOWN || m == WM_RBUTTONUP || m == WM_MOUSEWHEEL || m == WM_MOUSEHWHEEL;
}

static bool moduleInput(App& app, UINT msg, WPARAM wp, LPARAM lp) {
    InputEvent e;
    switch (msg) {
    case WM_MOUSEMOVE: e.kind = InputEvent::MouseMove; break;
    case WM_LBUTTONDOWN: case WM_MBUTTONDOWN: case WM_RBUTTONDOWN: e.kind = InputEvent::MouseDown; break;
    case WM_LBUTTONUP: case WM_MBUTTONUP: case WM_RBUTTONUP: e.kind = InputEvent::MouseUp; break;
    case WM_MOUSEWHEEL: e.kind = InputEvent::Wheel; e.wheel = GET_WHEEL_DELTA_WPARAM(wp) / (double)WHEEL_DELTA; break;
    case WM_KEYDOWN: e.kind = InputEvent::Key; e.key = (int)wp; break;
    default: return false;
    }
    if (msg == WM_MBUTTONDOWN || msg == WM_MBUTTONUP) e.button = 1;
    if (msg == WM_RBUTTONDOWN || msg == WM_RBUTTONUP) e.button = 2;
    POINT pt{(short)LOWORD(lp), (short)HIWORD(lp)};
    if (msg == WM_MOUSEWHEEL) ScreenToClient(app.hwnd, &pt);
    e.x = pt.x;
    e.y = pt.y;
    e.shift = GetKeyState(VK_SHIFT) < 0;
    e.ctrl = GetKeyState(VK_CONTROL) < 0;
    e.alt = GetKeyState(VK_MENU) < 0;
    for (auto& m : app.modules) if (m->input(app, e)) return true;
    return false;
}

static void appKey(App& app, WPARAM key) {
    Part* p = app.state.part();
    switch (key) {
    case VK_RIGHT: app.stepBy(1); break;
    case VK_LEFT: app.stepBy(-1); break;
    case VK_HOME: app.glideTo(0); break;
    case VK_END: app.glideTo(1); break;
    case 'H': if (p) app.viewer->home(p->envLo, p->envHi); break;
    case 'F': if (p) app.viewer->fit(p->envLo, p->envHi); break;
    case VK_OEM_6: case VK_NEXT: app.setPart(app.state.cur + 1, true); break;
    case VK_OEM_4: case VK_PRIOR: app.setPart(app.state.cur - 1, true); break;
    default: break;
    }
}

static LRESULT CALLBACK wndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    App* app = g_app;
    if (app && app->overlay && ImGui::GetCurrentContext() && ImGui_ImplWin32_WndProcHandler(hwnd, msg, wp, lp)) return 1;
    if (!app || !app->viewer) return DefWindowProcW(hwnd, msg, wp, lp);
    switch (msg) {
    case WM_APP_JOB: app->onJobs(); return 0;
    case WM_APP_RESULT: app->onResult(); return 0;
    case WM_APP_STATUS: app->onStatus(); return 0;
    case WM_SIZE:
        app->viewer->resized(wp == SIZE_MINIMIZED);
        // a hand on the border or the title bar: Windows runs its own message loop until the mouse is let go, so
        // the main loop below draws nothing meanwhile. Draw each new size here, and keep frames (pictures, glides)
        // coming on a timer, so the window is never left blank or stretched and a picture is answered.
        if (app->sizing && wp != SIZE_MINIMIZED) app->frame();
        return 0;
    case WM_ENTERSIZEMOVE: app->sizing = true; SetTimer(hwnd, SIZING_TIMER, 15, nullptr); return 0;
    case WM_EXITSIZEMOVE: app->sizing = false; KillTimer(hwnd, SIZING_TIMER); app->dirty = true; return 0;
    case WM_TIMER:
        if (wp != SIZING_TIMER) break;
        app->tick();
        if (app->dirty && !IsIconic(hwnd)) app->frame();
        return 0;
    case WM_ERASEBKGND: return 1;
    case WM_PAINT: { PAINTSTRUCT ps; BeginPaint(hwnd, &ps); EndPaint(hwnd, &ps); app->dirty = true; return 0; }
    case WM_DPICHANGED: {
        const RECT* r = (const RECT*)lp;
        SetWindowPos(hwnd, nullptr, r->left, r->top, r->right - r->left, r->bottom - r->top, SWP_NOZORDER | SWP_NOACTIVATE);
        return 0;
    }
    case WM_KILLFOCUS:
    case WM_CANCELMODE:
        // the keyboard taken mid-drag (Alt+Tab, a window that pops up): the button is then let go over another
        // window, so no button-up comes here and the view would go on turning as the mouse moves with no button held
        if (app->viewer->dragging) {
            app->viewer->ctl.ResetViewInput();
            app->viewer->dragging = false;
            if (GetCapture() == hwnd) ReleaseCapture();
            app->dirty = true;
        }
        for (auto& m : app->modules) m->focusLost(*app);     // the section handle's drag the same way
        break;
    case WM_CLOSE: DestroyWindow(hwnd); return 0;
    case WM_DESTROY: PostQuitMessage(0); return 0;
    case WM_INPUT: app->viewer->message(hwnd, msg, wp, lp); return DefWindowProcW(hwnd, msg, wp, lp);
    case WM_KEYDOWN:
        app->dirty = true;
        if (app->overlay->wantsKeys()) return 0;
        if (moduleInput(*app, msg, wp, lp)) return 0;
        appKey(*app, wp);                 // keys are the app's; the camera's own walking keys stay off
        return 0;
    default: break;
    }
    if (isMouse(msg)) {
        app->dirty = true;
        bool down = msg == WM_LBUTTONDOWN || msg == WM_MBUTTONDOWN || msg == WM_RBUTTONDOWN;
        if (app->overlay->wantsMouse() && !app->viewer->dragging) {
            // over a panel: the model keeps nothing of it, and nothing under the cursor stays lit
            if (msg == WM_MOUSEMOVE) app->viewer->ctx->ClearDetected(false);
            return 0;
        }
        if (moduleInput(*app, msg, wp, lp) && !app->viewer->dragging) return 0;
        (void)down;
        app->viewer->message(hwnd, msg, wp, lp);
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

static LONG WINAPI crashed(EXCEPTION_POINTERS* e) {
    HMODULE mod = nullptr;
    GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                       (LPCWSTR)e->ExceptionRecord->ExceptionAddress, &mod);
    wchar_t name[MAX_PATH] = L"?";
    if (mod) GetModuleFileNameW(mod, name, MAX_PATH);
    char buf[128];
    snprintf(buf, sizeof buf, "crashed: code %08lx at %s+%llx", e->ExceptionRecord->ExceptionCode, "",
             (unsigned long long)((char*)e->ExceptionRecord->ExceptionAddress - (char*)mod));
    logLine(buf + utf8(name));
    return EXCEPTION_CONTINUE_SEARCH;              // the job object then ends the tool server it started
}

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE, PWSTR, int show) {
    SetUnhandledExceptionFilter(crashed);
    std::set_terminate([] { logLine("stopped: an error nobody caught"); abort(); });
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    int argc = 0;
    wchar_t** argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    Options opt;
    std::string problem;
    if (!parseOptions(argc, argv, opt, problem)) {
        // the report flag may still have been read
        refuse(problem, opt.report);
        return 2;
    }
    logLine("start, port " + std::to_string(opt.port));

    WNDCLASSEXW wc{sizeof wc};
    wc.style = CS_OWNDC;                  // OpenCASCADE and the panels draw through the window's one DC
    wc.lpfnWndProc = wndProc;
    wc.hInstance = inst;
    wc.hCursor = LoadCursorW(nullptr, IDC_ARROW);
    wc.hIcon = LoadIconW(nullptr, IDI_APPLICATION);
    wc.lpszClassName = L"PrometheusWindow";
    RegisterClassExW(&wc);

    // size: --size gives the inside in pixels; otherwise most of the screen
    POINT origin{0, 0};
    HMONITOR mon = MonitorFromPoint(origin, MONITOR_DEFAULTTOPRIMARY);
    MONITORINFO mi{sizeof mi};
    GetMonitorInfoW(mon, &mi);
    UINT dpi = 96;
    {
        UINT dx = 96, dy = 96;
        typedef HRESULT(WINAPI * GetDpiForMonitorFn)(HMONITOR, int, UINT*, UINT*);
        HMODULE shcore = LoadLibraryW(L"shcore.dll");
        if (shcore) {
            auto f = (GetDpiForMonitorFn)GetProcAddress(shcore, "GetDpiForMonitor");
            if (f && SUCCEEDED(f(mon, 0, &dx, &dy))) dpi = dx;
        }
    }
    RECT work = mi.rcWork;
    int cw = opt.width ? opt.width : std::min((int)((work.right - work.left) * 0.8), MulDiv(1400, dpi, 96));
    int ch = opt.height ? opt.height : std::min((int)((work.bottom - work.top) * 0.85), MulDiv(900, dpi, 96));
    RECT r{0, 0, cw, ch};
    AdjustWindowRectExForDpi(&r, WS_OVERLAPPEDWINDOW, FALSE, 0, dpi);
    int ow = r.right - r.left, oh = r.bottom - r.top;
    int x = (int)work.left + std::max(0, (int)(work.right - work.left) - ow) / 2, y = (int)work.top + std::max(0, (int)(work.bottom - work.top) - oh) / 2;
    HWND hwnd = CreateWindowExW(0, wc.lpszClassName, L"Prometheus", WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN | WS_CLIPSIBLINGS,
                                x, y, ow, oh, nullptr, nullptr, inst, nullptr);
    if (!hwnd) { refuse("Windows would not open the Prometheus window.", opt.report); return 1; }

    App app;
    app.opt = opt;
    g_app = &app;
    ShowWindow(hwnd, show == SW_HIDE ? SW_SHOWNORMAL : show);
    if (!app.init(hwnd, problem)) {
        g_app = nullptr;
        DestroyWindow(hwnd);
        refuse("Prometheus could not start its window: " + problem, opt.report);
        app.shutdown();
        return 1;
    }
    UpdateWindow(hwnd);

    MSG msg{};
    bool running = true;
    while (running) {
        DWORD wait = app.waitMs();
        if (wait) MsgWaitForMultipleObjectsEx(0, nullptr, wait, QS_ALLINPUT, MWMO_INPUTAVAILABLE);
        while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
            if (msg.message == WM_QUIT) { running = false; break; }
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
        if (!running || !IsWindow(hwnd)) break;
        app.tick();
        if (app.dirty && IsWindow(hwnd) && !IsIconic(hwnd)) app.frame();
    }
    logLine("leaving");
    g_app = nullptr;
    app.shutdown();
    return 0;
}
