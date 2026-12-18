// A mold piece or caught lump drawn from the engine's triangles. Its shaded triangles sit in a closed group, so a
// section plane with capping fills the cut (the section job turns capping on). Feature edges are drawn as lines.
#pragma once
#include "state.h"

#include <AIS_InteractiveObject.hxx>
#include <Graphic3d_MaterialAspect.hxx>
#include <Poly_Triangulation.hxx>

class MeshPrs : public AIS_InteractiveObject {
    DEFINE_STANDARD_RTTI_INLINE(MeshPrs, AIS_InteractiveObject)
public:
    MeshPrs(std::shared_ptr<MeshData> mesh, const Quantity_Color& colour, const Quantity_Color& edge);
    void setColour(const Quantity_Color& c);
    void setSeeThrough(double transparency);        // 0 solid .. 1 invisible; changes aspects in place, no rebuild
    const std::shared_ptr<MeshData>& mesh() const { return mesh_; }
    // the triangle under the last pick, from the selector's detected entity (-1 if none)
    static int pickedTriangle(const occ::handle<class Select3D_SensitiveEntity>& e);

    bool AcceptDisplayMode(const int mode) const override { return mode == 0; }

private:
    void Compute(const occ::handle<PrsMgr_PresentationManager>& mgr, const occ::handle<Prs3d_Presentation>& prs,
                 const int mode) override;
    void ComputeSelection(const occ::handle<SelectMgr_Selection>& sel, const int mode) override;

    std::shared_ptr<MeshData> mesh_;
    Quantity_Color edge_, colour_;
    occ::handle<Poly_Triangulation> picking_;
};

Quantity_Color hexColour(const char* hex);          // "#3d7be0", read as sRGB
Graphic3d_MaterialAspect plainMaterial();           // the surface every body uses: its colour, evenly lit
