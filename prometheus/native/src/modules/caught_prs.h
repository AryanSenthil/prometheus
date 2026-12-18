// Option A's stripes as an OpenCASCADE object: the part's triangles that hold one caught lump, drawn just in front
// of the part with diagonal stripes fixed to the screen, as pm-gl.js draws them (stripes every few pixels, a faint
// red tint between). Not pickable: a click goes through to the part under it.
#pragma once
#include "common.h"

#include <AIS_InteractiveObject.hxx>
#include <Graphic3d_ShaderProgram.hxx>

class StripePrs : public AIS_InteractiveObject {
    DEFINE_STANDARD_RTTI_INLINE(StripePrs, AIS_InteractiveObject)
public:
    // tri: 9 floats a triangle (outward), already pushed a hair off the part's surface
    StripePrs(std::vector<float> tri, bool noWay);
    // 0 at rest, 1 its issue lit, 2 another issue lit (dimmer); applied in place, no rebuild
    void setLook(int look);
    int look() const { return look_; }
    size_t triangles() const { return tri_.size() / 9; }
    bool AcceptDisplayMode(const int mode) const override { return mode == 0; }
    static bool shaderOk;                  // false if the stripe program could not be made (then plain tint)
    static std::string shaderProblem;      // OpenCASCADE's words when it could not

private:
    void Compute(const occ::handle<PrsMgr_PresentationManager>&, const occ::handle<Prs3d_Presentation>& prs, const int mode) override;
    void ComputeSelection(const occ::handle<SelectMgr_Selection>&, const int) override {}
    std::vector<float> tri_;
    bool noWay_ = false;
    int look_ = 0;
};

// stripe spacing in pixels (pm-gl.js uStripe), set once from the screen's scale
void setStripePixels(double px);
// catch OpenCASCADE's word that a stripe program failed (then shaderOk goes false); breakThem: a test that the
// failure is caught (the programs get a line that does not compile)
void watchStripePrograms(bool breakThem);
