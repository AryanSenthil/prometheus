// The caught module's geometry and words, ported from the browser window (prometheus/window/app.js): which pieces
// touch (touching), the colour rule (assignColours), the part's faces that hold each lump (heldBy, option A's
// stripes), the lines along the pull (holds, option B), a way's preview path, and the words cards and tags use.
// Plain functions on the shared state's meshes; nothing here draws.
#pragma once
#include "state.h"

namespace caught {

// one touching pair of pieces (indices into Part::pieces): face on face (mm2 > 0) or along an edge only (edge mm)
struct Touch { int a = -1, b = -1; double mm2 = 0, edge = 0; };

uint64_t meshKey(const MeshData& m);                          // the triangles' content, for caches
// pieces whose steel touches, among `which` (indices into p.pieces); kept by the meshes' content
std::vector<Touch> touching(const Part& p, const std::vector<int>& which, double* ms = nullptr);

bool half(const Piece& q);                                    // cavity or core
const char* sideHex(const std::string& role, int slot);       // the approved sets (sliders purple to pink, ...)
int setSize(const std::string& role);
// red, pink, red-orange or the way-out green: never a piece's colour (app.js forbidden); "" when allowed
std::string forbidden(const Quantity_Color& c);

// the browser's colour rule: cavity and core fixed; side pieces by kind, touching neighbours of one kind never
// share a shade, a piece keeps the shade it had before (mem, by its decision or name) unless a neighbour forces it.
// Returns each piece's slot (-1 for the halves) and the pieces that had to share (more neighbours than shades).
struct Colouring { std::vector<int> slot; std::vector<std::string> clash, moved; int kept = 0; };
Colouring assignColours(const Part& p, const std::vector<Touch>& touch, std::map<std::string, int>& mem);
std::string pieceKey(const Piece& q);

// option A: for each triangle of the part's own mesh, the lump lying against it (-1 none); area held per lump
struct Held { std::vector<int> own; std::vector<double> area; double ms = 0; };
Held heldBy(const Part& p);

// option B: rays from points just inside a lump along +pull and -pull, to where the part is in the way
struct Ray { V3 from{}; double t = 0; bool hit = false; };
struct HoldDir { V3 d{}; int sg = 1; std::vector<Ray> rays; Ray rest; double min = 1e300, max = 0; };
struct Hold { std::vector<HoldDir> dirs; };
Hold holds(const Part& p, const Lump& c);

V3 lumpAt(const Lump& c);                                     // the lump's own point ("at"), else its box middle
V3 meshCentre(const MeshData& m);
double envR(const Part& p);                                   // half the diagonal of what fit frames
// the ghost's offset at phase k (0..1 of one trip out) along a way (json from the engine)
V3 previewOffset(const Part& p, const Lump& c, const json& way, double k);
V3 outDir(const Part& p, const json& way);

// words
std::string fmt(double x);                                    // 12.5, 3, 0
std::string mm3Text(double v);                                // "1,512 mm³"
std::string dirWords(const V3& d, const V3& pull, bool hasPull);   // "sideways, tilted 20° toward the pull"
std::string movesWords(const Piece& q, const V3& pull, bool hasPull, const char* sep);
std::string movesAxis(const Piece& q, const char* sep);       // the browser's "+X → +Z"
std::string pullWords(const V3& pull);                        // "pull straight up", "pull tilted 45° from straight up"
std::string wayText(const Part& p, const json& way);          // "slider +X 20°" (only with Ways on)
bool axisy(const std::string& t);                             // names an axis ("+X", "−Y 20°")
int issueNo(const Part& p, const Lump& c);
// a draft lump's words: the draft's own name for it, or its feature when that says more; with Ways off the pieces
// that name an axis ("at the -Y wall") are left out, not the whole line
std::string draftLabel(const Lump& c, bool ways);
bool tiny(const Part& p, const Lump& c);
std::string bandKey(const std::string& b);
std::string bandWord(const std::string& b);
std::string bandOfValue(double v);

}  // namespace caught
