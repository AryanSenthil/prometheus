// What the section module keeps in the shared state (State::section). Only the section job edits this file.
// The cut is the browser window's (prometheus/window/app.js, S.cut): a plane with a normal n that points at the side
// taken away, and an offset in mm along n from the middle of the current part.
#pragma once
#include <array>
#include <string>

struct SectionState {
    bool on = false;                       // a cut is shown; the core then draws every piece solid (Scene::place)
    bool picking = false;                  // waiting for a click on a face (the Section button, S, the Face chip)
    std::array<double, 3> n{1, 0, 0};      // the cut's normal: the side it points at is taken away
    double offset = 0;                     // mm along n from the middle of the current part
    std::array<double, 3> center{0, 0, 0}; // the middle of the current part (where offset counts from)
    // the plane as an equation, n . x = d (world mm), for modules that want to know what is cut away
    double d() const { return n[0] * center[0] + n[1] * center[1] + n[2] * center[2] + offset; }
};
