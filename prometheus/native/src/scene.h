// What is on screen: the result's parts, pieces and lumps as OpenCASCADE objects, where the timeline puts them,
// what a click lands on.
#pragma once
#include "state.h"

struct App;

struct BodyRef {
    int part = -1;
    int kind = -1;                         // 0 the part, 1 a piece, 2 a caught lump
    int index = -1;
    bool ok() const { return part >= 0; }
};

class Scene {
public:
    explicit Scene(App& app) : app_(app) {}
    void install(std::unique_ptr<Result> r);   // put a new result on screen
    void refresh();                        // show the current part (or every part) and what is not hidden
    void place();                          // pieces where the timeline puts them, see-through while closed
    BodyRef find(const occ::handle<AIS_InteractiveObject>& o) const;
    std::string name(const BodyRef& b) const;
    occ::handle<AIS_InteractiveObject> prs(const BodyRef& b) const;
    BodyRef byName(const std::string& name) const;   // a piece or lump of the current part
    json click(int x, int y, bool keep);   // a click at window pixels: the record the browser sends, or null
    void highlight(const std::string& name);   // pick out a piece or lump ("" for none)
    bool hidden(const Part& p, const std::string& body) const;
    int objects() const { return (int)refs_.size(); }
    size_t triangles() const;              // shown triangles (for the frame-time report)

private:
    void makeObjects(Part& p, int index);
    App& app_;
    std::map<const Standard_Transient*, BodyRef> refs_;
};

std::string draftWords(const Lump& c);                      // what a click on a lump says (draft or caught)
const char* roleHex(const std::string& role, int slot);    // the approved colours
