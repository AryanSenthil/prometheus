// The thin ImGui layer over the view, in the light theme with Segoe UI: the file and part, a status line and a
// plain timeline slider. The real panels are the panels module's job.
#pragma once
#include "common.h"

struct App;

class Overlay {
public:
    bool init(HWND hwnd, double dpiScale, std::string& problem);
    void frame(App& app);                  // inside the GL frame, after the 3D view, before the swap
    void shutdown();
    bool wantsMouse() const;
    bool wantsKeys() const;
    std::string font;                      // the font file used
private:
    bool ready_ = false;
};
