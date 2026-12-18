#include "common.h"
#include "overlay.h"
#include "app.h"
#include "bridge.h"
#include "timeline.h"

#include <imgui.h>
#include <imgui_impl_opengl3.h>
#include <imgui_impl_win32.h>

#include <filesystem>

bool Overlay::init(HWND hwnd, double s, std::string& problem) {
    IMGUI_CHECKVERSION();
    ImGui::CreateContext();
    ImGuiIO& io = ImGui::GetIO();
    io.IniFilename = nullptr;                  // nothing written beside the exe
    io.LogFilename = nullptr;
    ImGui::StyleColorsLight();
    ImGuiStyle& st = ImGui::GetStyle();
    st.WindowRounding = 8;
    st.FrameRounding = 6;
    st.GrabRounding = 6;
    st.WindowBorderSize = 1;
    st.WindowPadding = ImVec2(10, 8);
    st.ItemSpacing = ImVec2(8, 6);
    ImVec4* c = st.Colors;
    c[ImGuiCol_WindowBg] = ImVec4(1, 1, 1, 0.88f);
    c[ImGuiCol_Border] = ImVec4(22 / 255.f, 32 / 255.f, 46 / 255.f, 0.12f);
    c[ImGuiCol_Text] = ImVec4(0x1f / 255.f, 0x29 / 255.f, 0x33 / 255.f, 1);
    c[ImGuiCol_TextDisabled] = ImVec4(0x5d / 255.f, 0x69 / 255.f, 0x75 / 255.f, 1);
    c[ImGuiCol_FrameBg] = ImVec4(22 / 255.f, 32 / 255.f, 46 / 255.f, 0.06f);
    c[ImGuiCol_FrameBgHovered] = ImVec4(22 / 255.f, 32 / 255.f, 46 / 255.f, 0.10f);
    c[ImGuiCol_FrameBgActive] = ImVec4(47 / 255.f, 107 / 255.f, 1, 0.16f);
    c[ImGuiCol_SliderGrab] = ImVec4(47 / 255.f, 107 / 255.f, 1, 0.85f);
    c[ImGuiCol_SliderGrabActive] = ImVec4(47 / 255.f, 107 / 255.f, 1, 1);
    st.ScaleAllSizes((float)s);
    st.FontScaleDpi = (float)s;
    wchar_t win[MAX_PATH];
    GetWindowsDirectoryW(win, MAX_PATH);
    std::filesystem::path f = std::filesystem::path(win) / "Fonts" / "segoeui.ttf";
    if (std::filesystem::is_regular_file(f)) {
        font = utf8(f.wstring());
        io.Fonts->AddFontFromFileTTF(font.c_str(), 15.0f);
    } else {
        font = "ImGui's own";
        io.Fonts->AddFontDefault();
    }
    st.FontSizeBase = 15.0f;
    if (!ImGui_ImplWin32_Init(hwnd)) { problem = "The panel layer could not attach to the window."; return false; }
    if (!ImGui_ImplOpenGL3_Init()) { problem = "The panel layer could not start on this graphics card."; return false; }
    ready_ = true;
    return true;
}

void Overlay::shutdown() {
    if (!ready_) return;
    ImGui_ImplOpenGL3_Shutdown();
    ImGui_ImplWin32_Shutdown();
    ImGui::DestroyContext();
    ready_ = false;
}

bool Overlay::wantsMouse() const { return ready_ && ImGui::GetIO().WantCaptureMouse; }
bool Overlay::wantsKeys() const { return ready_ && ImGui::GetIO().WantCaptureKeyboard; }

static std::string fileName(const std::string& path) {
    size_t k = path.find_last_of("\\/");
    return k == std::string::npos ? path : path.substr(k + 1);
}

void Overlay::frame(App& app) {
    if (!ready_) return;
    ImGui_ImplOpenGL3_NewFrame();
    ImGui_ImplWin32_NewFrame();
    ImGui::NewFrame();
    State& S = app.state;
    ImGuiIO& io = ImGui::GetIO();
    if (S.panels.replacesThinLayer) {                    // the panels module draws its own (and sets S.covered)
        for (auto& m : app.modules) m->drawPanels(app);
        ImGui::Render();
        ImGui_ImplOpenGL3_RenderDrawData(ImGui::GetDrawData());
        return;
    }
    float pad = 10 * ImGui::GetStyle().FontScaleDpi;
    ImGuiWindowFlags chip = ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_AlwaysAutoResize | ImGuiWindowFlags_NoSavedSettings |
                            ImGuiWindowFlags_NoFocusOnAppearing | ImGuiWindowFlags_NoNav | ImGuiWindowFlags_NoMove;

    // the file and the part
    ImGui::SetNextWindowPos(ImVec2(pad, pad));
    ImGui::Begin("##file", nullptr, chip);
    Part* p = S.part();
    if (S.stepFile.empty() && !p) ImGui::TextUnformatted("No file open");
    else {
        ImGui::TextUnformatted(S.stepFile.empty() ? "File" : fileName(S.stepFile).c_str());
        if (p) {
            ImGui::SameLine();
            ImGui::TextDisabled("%s  (part %d of %d)", p->name.c_str(), S.cur + 1, (int)S.parts.size());
        }
    }
    float chipBottom = ImGui::GetWindowPos().y + ImGui::GetWindowSize().y;
    ImGui::End();

    // the timeline and the status line
    float w = io.DisplaySize.x - 2 * pad;
    ImGui::SetNextWindowPos(ImVec2(pad, io.DisplaySize.y - pad), ImGuiCond_Always, ImVec2(0, 1));
    ImGui::SetNextWindowSize(ImVec2(w, 0));
    ImGui::Begin("##timeline", nullptr, chip & ~ImGuiWindowFlags_AlwaysAutoResize);
    float t = (float)S.opening;
    ImGui::SetNextItemWidth(-1);
    if (ImGui::SliderFloat("##opening", &t, 0.0f, 1.0f, "")) app.setOpening(t);
    ImGui::TextUnformatted(p ? describeOpening(*p, S.opening).c_str() : "Nothing to show yet.");
    ImGui::SameLine();
    char ms[64];
    snprintf(ms, sizeof ms, "   frame %.1f ms", S.lastFrameMs);
    std::string right = (p && !p->checking.empty() ? "Checking: " + p->checking + "   " : std::string()) + S.status + ms;
    float rw = ImGui::CalcTextSize(right.c_str()).x;
    ImGui::SetCursorPosX(std::max(ImGui::GetCursorPosX() + pad, ImGui::GetWindowWidth() - rw - pad));
    ImGui::TextDisabled("%s", right.c_str());
    float timelineTop = ImGui::GetWindowPos().y;
    ImGui::End();

    // the space these panels take, as the browser window measures it (app.js measure): a strip along the top for
    // the file chip, the timeline along the bottom; modules drawing more panels below may widen it
    S.covered = State::Covered{0, chipBottom + pad * 0.4, 0, io.DisplaySize.y - timelineTop + pad * 0.4};

    for (auto& m : app.modules) m->drawPanels(app);
    ImGui::Render();
    ImGui_ImplOpenGL3_RenderDrawData(ImGui::GetDrawData());
}
