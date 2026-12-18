// Drawing helpers for the panels module: the browser window's hand-drawn icons (index.html, 16 x 16 boxes) redrawn
// with ImGui's draw list, and the colours of style.css.
#pragma once
#include <imgui.h>
#include <string>

namespace pm {
// one icon by its browser id ("i-eye", "t-play", "r-slider", ...) in a size x size box at x, y
void icon(ImDrawList* dl, const std::string& id, float x, float y, float size, ImU32 col);

inline ImU32 rgba(int r, int g, int b, float a = 1.f) { return IM_COL32(r, g, b, (int)(a * 255 + 0.5f)); }
inline ImU32 hex(unsigned v, float a = 1.f) { return rgba((v >> 16) & 255, (v >> 8) & 255, v & 255, a); }
inline ImU32 fade(ImU32 c, float k) {                    // the same colour, k times as opaque
    int a = (int)((c >> IM_COL32_A_SHIFT) & 255);
    return (c & ~IM_COL32_A_MASK) | ((ImU32)(a * k + 0.5f) << IM_COL32_A_SHIFT);
}
inline ImU32 mix(ImU32 a, ImU32 b, float k) {            // a toward b by k, alpha of a
    auto ch = [&](int s) { int x = (a >> s) & 255, y = (b >> s) & 255; return (ImU32)(x + (y - x) * k + 0.5f) << s; };
    return ch(IM_COL32_R_SHIFT) | ch(IM_COL32_G_SHIFT) | ch(IM_COL32_B_SHIFT) | (a & IM_COL32_A_MASK);
}

// style.css
const ImU32 TEXT = hex(0x1f2933), DIM = hex(0x5d6975), FAINT = hex(0x98a2ad), ACCENT = hex(0x2f6bff);
const ImU32 ACCENT_SOFT = rgba(47, 107, 255, .12f), LINE = rgba(22, 32, 46, .09f), LINE_STRONG = rgba(22, 32, 46, .16f);
const ImU32 PANEL = rgba(255, 255, 255, .86f), PANEL_SOLID = hex(0xfbfcfd), RED = hex(0xe5483f), NONE = hex(0x7c1d18);
const ImU32 WAY = hex(0x1a9e4b), WAY_TEXT = hex(0x136f35), WHITE = hex(0xffffff), INK = hex(0x2b3540);
const ImU32 TIP = hex(0x1f2933), TIP_TEXT = hex(0xf3f6f9);
}
