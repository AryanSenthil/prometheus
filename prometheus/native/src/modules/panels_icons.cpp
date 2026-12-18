// The browser window's own icons (prometheus/window/index.html, every one drawn there by hand in a 16 x 16 box),
// redrawn here point for point with ImGui's draw list. Nothing copied from any CAD program.
#include "panels_draw.h"

#include <initializer_list>
#include <vector>

namespace pm {

namespace {
struct Pen {
    ImDrawList* dl;
    float x, y, k;
    ImU32 col;
    ImVec2 P(float a, float b) const { return ImVec2(x + a * k, y + b * k); }
    void line(std::initializer_list<float> xy, float w, bool closed = false, float alpha = 1.f) const {
        std::vector<ImVec2> pts;
        for (auto it = xy.begin(); it != xy.end(); it += 2) pts.push_back(P(*it, *(it + 1)));
        dl->AddPolyline(pts.data(), (int)pts.size(), fade(col, alpha), closed ? ImDrawFlags_Closed : 0, w * k);
    }
    void fill(std::initializer_list<float> xy, float alpha = 1.f) const {
        std::vector<ImVec2> pts;
        for (auto it = xy.begin(); it != xy.end(); it += 2) pts.push_back(P(*it, *(it + 1)));
        dl->AddConvexPolyFilled(pts.data(), (int)pts.size(), fade(col, alpha));
    }
    void rect(float a, float b, float w, float h, float r, float lw, float alpha = 1.f) const {
        dl->AddRect(P(a, b), P(a + w, b + h), fade(col, alpha), r * k, 0, lw * k);
    }
    void rectFill(float a, float b, float w, float h, float r, float alpha = 1.f) const {
        dl->AddRectFilled(P(a, b), P(a + w, b + h), fade(col, alpha), r * k);
    }
    void circle(float a, float b, float r, float lw) const { dl->AddCircle(P(a, b), r * k, col, 0, lw * k); }
    void dot(float a, float b, float r, float alpha = 1.f) const { dl->AddCircleFilled(P(a, b), r * k, fade(col, alpha)); }
    void ellipse(float a, float b, float rx, float ry, float lw) const { dl->AddEllipse(P(a, b), ImVec2(rx * k, ry * k), col, 0, 0, lw * k); }
    void ellipseFill(float a, float b, float rx, float ry, float alpha) const { dl->AddEllipseFilled(P(a, b), ImVec2(rx * k, ry * k), fade(col, alpha)); }
    // the lower half of an ellipse, as an open stroke
    void halfEllipse(float a, float b, float rx, float ry, float lw) const {
        dl->PathClear();
        for (int i = 0; i <= 16; ++i) {
            float t = 3.14159265f * i / 16;
            dl->PathLineTo(P(a + rx * cosf(t), b + ry * sinf(t)));
        }
        dl->PathStroke(col, 0, lw * k);
    }
    void eyeShape(float lw, float alpha) const {
        dl->PathClear();
        dl->PathLineTo(P(1.8f, 8));
        dl->PathBezierCubicCurveTo(P(3.4f, 5.2f), P(5.6f, 3.8f), P(8, 3.8f));
        dl->PathBezierCubicCurveTo(P(10.4f, 3.8f), P(12.6f, 5.2f), P(14.2f, 8));
        dl->PathBezierCubicCurveTo(P(12.6f, 10.8f), P(10.4f, 12.2f), P(8, 12.2f));
        dl->PathBezierCubicCurveTo(P(5.6f, 12.2f), P(3.4f, 10.8f), P(1.8f, 8));
        dl->PathStroke(fade(col, alpha), ImDrawFlags_Closed, lw * k);
    }
};
}

void icon(ImDrawList* dl, const std::string& id, float x, float y, float size, ImU32 col) {
    Pen p{dl, x, y, size / 16.f, col};
    if (id == "i-left") p.line({10, 3.5f, 5.5f, 8, 10, 12.5f}, 1.6f);
    else if (id == "i-right") p.line({6, 3.5f, 10.5f, 8, 6, 12.5f}, 1.6f);
    else if (id == "i-down") p.line({4, 6, 8, 10, 12, 6}, 1.5f);
    else if (id == "i-chev-right") p.line({6, 4, 10, 8, 6, 12}, 1.5f);      // i-down turned a quarter, as the css does
    else if (id == "i-home") { p.line({2.5f, 8, 8, 3, 13.5f, 8}, 1.4f); p.line({4.2f, 7, 4.2f, 13, 11.8f, 13, 11.8f, 7}, 1.4f); }
    else if (id == "i-eye") { p.eyeShape(1.3f, 1); p.dot(8, 8, 2.1f); }
    else if (id == "i-eye-off") { p.eyeShape(1.3f, .55f); p.line({3, 13, 13, 3}, 1.5f); }
    else if (id == "i-comment") {        // a speech bubble (not in the browser window: the Comment button is new here)
        p.rect(2, 2.5f, 12, 8.6f, 2.4f, 1.3f);
        p.line({5.2f, 11.1f, 5.2f, 14, 8.6f, 11.1f}, 1.3f);
        p.line({5, 5.6f, 11, 5.6f}, 1.1f, false, .7f); p.line({5, 8, 9, 8}, 1.1f, false, .7f);
    } else if (id == "i-panel") { p.rect(2, 2.5f, 12, 11, 2.2f, 1.3f); p.line({6, 2.8f, 6, 13.2f}, 1.3f); }
    else if (id == "i-part") {
        p.line({8, 1.8f, 13.6f, 5, 13.6f, 11, 8, 14.2f, 2.4f, 11, 2.4f, 5}, 1.3f, true);
        p.line({2.6f, 5.1f, 8, 8.2f, 13.4f, 5.1f}, 1.1f);
        p.line({8, 8.2f, 8, 14}, 1.1f);
    } else if (id == "i-issue") {
        p.circle(8, 7, 4.6f, 1.4f); p.line({8, 4.6f, 8, 7.5f}, 1.5f); p.dot(8, 9.4f, .9f); p.line({8, 11.6f, 8, 14.2f}, 1.3f);
    } else if (id == "i-way") {
        p.rect(2.3f, 6, 5, 5, 1, 1.3f);
        p.line({8.8f, 8.5f, 10.8f, 8.5f}, 1.4f); p.line({12.2f, 8.5f, 13.4f, 8.5f}, 1.4f);
        p.line({11.4f, 6.3f, 13.6f, 8.5f, 11.4f, 10.7f}, 1.4f);
    } else if (id == "i-all") {
        p.rect(1.8f, 2.5f, 5.4f, 5, 1, 1.3f); p.rect(8.8f, 2.5f, 5.4f, 5, 1, 1.3f);
        p.rectFill(5.3f, 9, 5.4f, 5, 1, .4f); p.rect(5.3f, 9, 5.4f, 5, 1, 1.3f);
    } else if (id == "i-tag") {
        p.line({2.5f, 3.2f, 7.7f, 3.2f, 13.5f, 9, 9, 13.5f, 3.2f, 7.7f}, 1.3f, true); p.dot(5.4f, 6, 1.1f);
    } else if (id == "n-zoom") {
        p.circle(6.8f, 6.8f, 4.4f, 1.4f); p.line({10.1f, 10.1f, 14, 14}, 1.6f);
        p.line({4.8f, 6.8f, 8.8f, 6.8f}, 1.2f); p.line({6.8f, 4.8f, 6.8f, 8.8f}, 1.2f);
    } else if (id == "n-fit") {
        p.line({2.5f, 5.5f, 2.5f, 2.5f, 5.5f, 2.5f}, 1.4f); p.line({10.5f, 2.5f, 13.5f, 2.5f, 13.5f, 5.5f}, 1.4f);
        p.line({13.5f, 10.5f, 13.5f, 13.5f, 10.5f, 13.5f}, 1.4f); p.line({5.5f, 13.5f, 2.5f, 13.5f, 2.5f, 10.5f}, 1.4f);
        p.rect(5.5f, 5.5f, 5, 5, 1, 1.2f);
    } else if (id == "n-3d") {
        p.line({2.2f, 10.2f, 2.2f, 11.8f}, 1.3f); p.line({13.8f, 10.2f, 13.8f, 11.8f}, 1.3f);
        p.halfEllipse(8, 11.8f, 5.8f, 2.2f, 1.3f);
        p.ellipse(8, 10.2f, 5.8f, 2.2f, 1.3f);
        p.line({4.8f, 9.4f, 4.8f, 6.2f}, 1.3f); p.line({11.2f, 9.4f, 11.2f, 6.2f}, 1.3f);
        p.ellipseFill(8, 6.2f, 3.2f, 1.2f, .35f);
        p.line({8, 1.6f, 8, 3.2f}, 1.1f); p.line({6.6f, 2.4f, 8, 1.4f, 9.4f, 2.4f}, 1.1f);
    } else if (id == "t-start") { p.line({3.5f, 3.5f, 3.5f, 12.5f}, 1.6f); p.fill({12.5f, 3.8f, 12.5f, 12.2f, 5.8f, 8}); }
    else if (id == "t-back") { p.fill({11.5f, 4, 11.5f, 12, 6, 8}); p.line({4.2f, 4.2f, 4.2f, 11.8f}, 1.4f, false, .7f); }
    else if (id == "t-play") p.fill({5, 3.2f, 5, 12.8f, 12.6f, 8});
    else if (id == "t-pause") { p.rectFill(4.2f, 3.4f, 2.6f, 9.2f, .8f); p.rectFill(9.2f, 3.4f, 2.6f, 9.2f, .8f); }
    else if (id == "t-fwd") { p.fill({4.5f, 4, 4.5f, 12, 10, 8}); p.line({11.8f, 4.2f, 11.8f, 11.8f}, 1.4f, false, .7f); }
    else if (id == "t-end") { p.line({12.5f, 3.5f, 12.5f, 12.5f}, 1.6f); p.fill({3.5f, 3.8f, 3.5f, 12.2f, 10.2f, 8}); }
    else if (id == "r-cavity") p.line({2.5f, 3.5f, 13.5f, 3.5f, 13.5f, 11.5f, 10.5f, 11.5f, 10.5f, 8, 5.5f, 8, 5.5f, 11.5f, 2.5f, 11.5f}, 1.5f, true);
    else if (id == "r-core") p.line({2.5f, 12.5f, 13.5f, 12.5f, 13.5f, 8.5f, 10.5f, 8.5f, 10.5f, 4.5f, 5.5f, 4.5f, 5.5f, 8.5f, 2.5f, 8.5f}, 1.5f, true);
    else if (id == "r-slider") { p.line({2.5f, 5, 8, 5, 8, 11, 2.5f, 11}, 1.5f, true); p.line({9.8f, 8, 13.8f, 8}, 1.5f); p.line({12, 6, 14, 8, 12, 10}, 1.5f); }
    else if (id == "r-lifter") p.line({4.5f, 13.5f, 7.5f, 4, 11, 4, 10, 7.2f, 8.8f, 7.2f, 6.8f, 13.5f}, 1.5f, true);
    else if (id == "r-ejector") { p.line({7, 2.5f, 9, 2.5f, 9, 11.5f, 7, 11.5f}, 1.5f, true); p.line({5.2f, 11.5f, 10.8f, 11.5f, 10.8f, 13.5f, 5.2f, 13.5f}, 1.5f, true); }
    else if (id == "r-pin") {
        p.ellipse(8, 3.6f, 3.2f, 1.3f, 1.3f); p.line({4.8f, 3.6f, 4.8f, 12.4f}, 1.3f); p.line({11.2f, 3.6f, 11.2f, 12.4f}, 1.3f);
        p.halfEllipse(8, 12.4f, 3.2f, 1.3f, 1.3f);
    } else if (id == "r-caught") { p.line({8, 2.2f, 14, 13, 2, 13}, 1.5f, true); p.line({8, 6.5f, 8, 9.5f}, 1.5f); p.dot(8, 11.2f, .9f); }
}

}
