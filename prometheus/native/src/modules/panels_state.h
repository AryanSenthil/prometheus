// What the panels module keeps in the shared state (State::panels). Only the panels job edits this file.
#pragma once
#include <string>

struct PanelsState {
    // true once the panels module draws its own file chip, timeline and status line: the core's thin layer
    // (overlay.cpp) then draws nothing, and the panels module sets State::covered itself each frame
    bool replacesThinLayer = false;

    // the body the cursor rests on in a panel (parts bar row, issue row, timeline marker), or on the model: a piece
    // or lump name of the current part, or empty. The caught job may show its hover card for it.
    std::string hover;
    bool hoverFromPanel = false;           // the hover came from a panel (not from the model)

    // the way-out chip the cursor rests on in an opened issue row (only with Ways on): the caught job's "showing a
    // way" may play it. Empty lump = none.
    std::string wayLump;
    int wayIndex = -1;

    // where the Section button goes in the bottom bar, window pixels (the section job draws it there)
    float sectionX = 0, sectionY = 0, sectionW = 0, sectionH = 0;

    // where the nav cluster (zoom, fit, 3D mouse) is this frame, window pixels: the section job keeps its cut bar
    // off it in a narrow window
    float navX0 = 0, navY0 = 0, navX1 = 0, navY1 = 0;

    // where the issue list is this frame, window pixels (all 0 while it is not drawn). It is not part of
    // State::covered, as in the browser, so the caught job keeps its tags and cards off it
    float listX0 = 0, listY0 = 0, listX1 = 0, listY1 = 0;

    bool playing = false;                  // the timeline's play (Space)
};
