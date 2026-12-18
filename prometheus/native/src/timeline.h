// The browser window's position rule, in one place: how far each piece has moved at a timeline position.
// The timeline (0 closed .. 1 open) is cut into segments, one per piece, except that pieces given the same step
// share one segment and move together. A piece walks its moves in order over its own segment.
#pragma once
#include "state.h"

void segment(Part& p);                                   // fills p.segs and p.segOf from the pieces' steps
int nSeg(const Part& p);
double pieceU(const Part& p, int i, double t);           // 0..1: how far piece i is along its own travel at t
V3 offsetAt(const Piece& q, double u);                   // where that puts it, mm from where it sits closed
double solidness(const Piece& q, double u, bool sectionOn); // see-through while closed, solid once on its way
std::string describeOpening(const Part& p, double t);    // "Mold closed.", "Slider-1 moving out.", ...
json stepsJson(const Part& p);                           // the view tool's `steps`
std::string movesText(const Piece& q);                   // "+X then +Z"
std::string dirText(const V3& d);                        // "+Z", "−Y 15°"
