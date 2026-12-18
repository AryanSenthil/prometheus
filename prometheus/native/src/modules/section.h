// The section module's place on screen, for the panels job (so the two never land on the same spot).
#pragma once

struct App;

// Window pixels, from the top left. The Section button sits at the right end of the bottom bar, as in the browser
// window; the cut bar (Face, X, Y, Z, Pull, Across, View, the words, the distance box, flip) sits above it at the
// right, only while a cut is on or a face is being chosen.
struct SectionRects {
    float button[4] = {0, 0, 0, 0};        // x0, y0, x1, y1
    float bar[4] = {0, 0, 0, 0};
    bool barShown = false;
};
SectionRects sectionRects(const App& app);
