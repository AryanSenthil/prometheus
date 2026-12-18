// The one shared state every part of the window reads: what the tool server's result holds, where the timeline is,
// the switches, what is hidden and picked, the last click. Lives on the window's own thread only.
#pragma once
#include "common.h"
#include "modules/caught_state.h"
#include "modules/panels_state.h"
#include "modules/section_state.h"

#include <AIS_InteractiveContext.hxx>
#include <AIS_InteractiveObject.hxx>
#include <Quantity_Color.hxx>
#include <TopoDS_Face.hxx>
#include <TopoDS_Shape.hxx>
#include <V3d_View.hxx>

// Triangles as the engine wrote them (binary STL): 9 floats a triangle, outward facing.
struct MeshData {
    std::vector<float> tri;
    V3 lo{0, 0, 0}, hi{0, 0, 0};
    size_t nT = 0;
};

struct Move { V3 dir{0, 0, 1}; double mm = 0; };

// A mold piece: cavity, core, slider, lifter or ejector. Its moves are the travel the timeline plays.
struct Piece {
    std::string name, role, by;
    bool hasStep = false;
    int step = 0;
    std::vector<Move> moves;
    double total = 0;                      // sum of the moves, mm
    std::string meshUrl;
    std::shared_ptr<MeshData> mesh;
    json forms, asDecision;
    int slot = 0;                          // which shade of its kind (the caught module may replace the rule)
    Quantity_Color colour;
    occ::handle<AIS_InteractiveObject> prs;
    double shownAlpha = -1;                // last transparency given to the presentation
};

// Caught steel: a lump of mold that cannot leave with any piece.
struct Lump {
    std::string name, note;
    json at, ways = json::array(), score;
    double mm3 = 0;
    std::string meshUrl;
    std::shared_ptr<MeshData> mesh;
    occ::handle<AIS_InteractiveObject> prs;
    // a lump of the quick draft (a part's "draft" block in mold.json, status "draft"): approximate, not proved.
    // Drawn as caught steel marked draft (NEXT.md, the colour rules); its proposed move never goes into `ways`.
    bool draft = false;
    int number = 0;                        // the balloon number n: the same in the card, the pictures and here
    std::string label;                     // the draft's own name for it ("snap ledge"); `name` is "draft <n>"
    std::string feature;                   // the draft's plain words for the feature, or ""
    std::string action;                    // the proposed move: "slider", "lifter", or "" (none)
    V3 actionDir{0, 0, 0};
    double frees = -1;                     // the share of the lump the proposed move frees, 0..1 (-1 not given)
    bool boxed = false;                    // no mesh came with it: a cube of its volume at its point stands in
    bool noWay() const { return ways.empty() && !draft; }   // the darker red: the exact engine found no way out
};

struct Part {
    std::string name;
    bool built = false, hasPull = false;
    V3 pull{0, 0, 1};
    // the quick draft: draftStatus is its block's status ("draft", "checked", "stale"; "" when there is none). It is
    // drawn (draft set, its lumps in `caught` with Lump::draft) only while "draft" and no exact result is drawn. Its
    // pull is a proposal, never the decided pull: hasPull stays as it was.
    std::string draftStatus;
    bool draft = false, hasDraftPull = false;
    V3 draftPull{0, 0, 1};
    double draftGrid = 0;                  // the grid the draft was measured on, in mm (0: not given)
    int solid = -1;                        // its solid in the STEP file (the engine's numbering)
    std::vector<Piece> pieces;
    std::vector<Lump> caught;
    json score;
    std::string checking, checkingStage;   // its exact build is still going on (or ended unproved): words; empty when not
    std::string bodyUrl;                   // the part's own triangles, if the STEP file cannot be read here
    std::shared_ptr<MeshData> body;
    std::vector<std::array<int, 2>> faceRuns;   // engine face number -> [first triangle, count] in its triangles
    TopoDS_Shape shape;                    // the exact part from the STEP file
    std::vector<TopoDS_Face> faces;        // its faces in the engine's order: face number = index here
    std::vector<std::vector<int>> segs;    // timeline segments (pieces with one step share one)
    std::vector<int> segOf;
    occ::handle<AIS_InteractiveObject> prs;
    V3 envLo{0, 0, 0}, envHi{0, 0, 0};     // the closed mold and both halves fully open: what fit frames
};

// One result as fetched from the tool server, ready to show. Made on the bridge thread, handed to the window.
struct Result {
    std::string version, session, said, current, stepFile;
    std::vector<Part> parts;
    double fetchSeconds = 0, stepSeconds = 0;
    bool needsSessionFile = false;         // the STEP file's path is not known yet: parts drawn from triangles
    bool upgrade = false;                  // the same result again, now with the exact faces
    std::vector<std::string> problems;     // what could not be read, in words
};

struct Mark { std::string part; int face = -1; int tri = -1; V3 point{}, normal{}; };

struct State {
    // what the tool server sent
    std::string version, session, said, stepFile;
    std::vector<Part> parts;
    int cur = 0;
    bool shown = false;                    // a result is on screen
    double shownAt = 0;                    // when it was put on screen (nowSeconds)

    // the timeline, 0 closed .. 1 fully open
    double opening = 0;
    struct Glide { bool on = false; double a = 0, b = 0, t0 = 0, seconds = 0.32; } glide;

    // the switches, kept as state (the panels job draws them)
    bool labels = true, issues = true, ways = false, allParts = false;
    std::set<std::string> hidden;          // "<part>/<body>"
    std::string highlighted;               // a picked-out piece or lump, or empty

    // clicking
    json lastClick;                        // null until the first click
    int clickSeq = 0;
    std::vector<Mark> marks;               // faces marked on the current part (Shift adds)

    // words and status
    std::string text;                      // the last sentence (view answers carry it)
    bool connected = false;
    std::string status;                    // the bridge, in words
    double lastFrameMs = 0;

    // how far the panels reach in from each edge of the window, in pixels, as the browser window's "inset": fit and
    // home frame the model in the space left free, and turning keeps that space's middle still. Whoever draws
    // panels sets it each frame (the thin layer in overlay.cpp now; the panels module when it takes over).
    struct Covered { double left = 0, top = 0, right = 0, bottom = 0; } covered;

    // each module's own part of the shared state, declared in its own header under modules/ so the three jobs
    // never edit this file for it
    SectionState section;
    PanelsState panels;
    CaughtState caught;

    Part* part() { return cur >= 0 && cur < (int)parts.size() ? &parts[cur] : nullptr; }
};
