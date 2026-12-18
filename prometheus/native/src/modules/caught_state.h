// What the caught module keeps in the shared state (State::caught). Only the caught job edits this file.
#pragma once
#include <string>

struct CaughtState {
    // the body under the mouse on the model (a piece, a lump or a part's name; "" for none). Set by the caught module
    // each frame; read by anyone (the panels may light the matching row).
    std::string hover;
    // set by the panels while the cursor rests on an issue's row in the list: lights that issue on the model as a
    // hover on it does (stripes, lines and pin stronger, the others quieter). A lump name, or "" for none.
    std::string listHover;
    // set by the panels while the cursor rests on a way-out chip (Ways on): the caught module plays that way's preview
    // on the model, as the browser does; clear both when the cursor leaves. way is 1-based.
    std::string chipLump;
    int chipWay = 0;
    // what is being played now (the view tool's show_way, or a chip): read only
    struct Showing {
        bool on = false, agent = false, hold = false;
        std::string lump;
        int issue = 0, way = 0;
        std::string kind;
        double t0 = 0;
        int cycles = 2;
    } showing;
};
