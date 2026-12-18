#include "common.h"
#include "caught_prs.h"
#include "mesh_prs.h"

#include <Graphic3d_ArrayOfTriangles.hxx>
#include <Graphic3d_AspectFillArea3d.hxx>
#include <Graphic3d_Group.hxx>
#include <Graphic3d_ShaderObject.hxx>
#include <Message.hxx>
#include <Message_Messenger.hxx>
#include <Message_Printer.hxx>
#include <Prs3d_Presentation.hxx>
#include <Prs3d_ShadingAspect.hxx>

bool StripePrs::shaderOk = true;
std::string StripePrs::shaderProblem;
static double g_stripePx = 8;
static bool g_breakStripes = false;
void setStripePixels(double px) { g_stripePx = std::max(4.0, px); }

// OpenCASCADE reports a program that does not compile or link through its default messenger, naming the program's
// id; this printer catches those for the stripe programs, so a failure turns into the plain tint and a logged problem
// instead of passing silently
namespace {
class StripeWatch : public Message_Printer {
protected:
    void send(const TCollection_AsciiString& text, const Message_Gravity g) const override {
        // TKOpenGl sends these as alarms: "Failed to compile Fragment Shader [prometheus_stripes_0_0_120]. ..."
        if (g < Message_Alarm) return;
        int at = text.Search("Failed to ");
        if (at < 0 || text.Search("[prometheus_stripes") < 0) return;
        StripePrs::shaderOk = false;
        if (StripePrs::shaderProblem.empty()) {
            StripePrs::shaderProblem = std::string(text.ToCString() + at - 1).substr(0, 400);
            logLine("stripe program failed: " + StripePrs::shaderProblem);
        }
    }
};
}
void watchStripePrograms(bool breakThem) {
    static bool added = false;
    g_breakStripes = breakThem;
    if (added) return;
    added = true;
    occ::handle<Message_Printer> w = new StripeWatch();
    w->SetTraceLevel(Message_Alarm);
    Message::DefaultMessenger()->AddPrinter(w);
}

// The stripes of pm-gl.js (SURF_FS, "faces that hold caught steel"), with the window's light (Viewer::init: an even
// light, a key light and a weak fill, both fixed to the camera). Colours arrive linear; the frame buffer is sRGB.
static const char* VS =
    "THE_SHADER_OUT vec3 vN;\n"
    "THE_SHADER_OUT vec4 vPosW;\n"
    "void main() {\n"
    "  vPosW = occModelWorldMatrix * occVertex;\n"
    "  vN = mat3(occWorldViewMatrix) * mat3(occModelWorldMatrix) * occNormal;\n"
    "  gl_Position = occProjectionMatrix * occWorldViewMatrix * vPosW;\n"
    "}\n";
// uHeld, uPart, uStripe, uLit, uDim, uNone are written into each program's source (program() below), not pushed as
// uniforms: OpenCASCADE hands pushed values to the GL program once, and when every object using the program is gone
// it frees the GL program; made again for the next result's stripes, it came up without them (spacing 0: no stripes,
// a flat tint). Constants in the source survive that.
static const char* FS =
    "THE_SHADER_IN vec3 vN;\n"
    "THE_SHADER_IN vec4 vPosW;\n"
    "void main() {\n"
    "#if defined(THE_MAX_CLIP_PLANES) && (THE_MAX_CLIP_PLANES > 0)\n"
    "  for (int i = 0; i < occClipPlaneCount;) {\n"
    "    vec4 e = occClipPlaneEquations[i];\n"
    "    if (dot(e.xyz, vPosW.xyz / vPosW.w) + e.w < 0.0) { if (occClipPlaneChains[i] == 1) discard; i += 1; }\n"
    "    else i += occClipPlaneChains[i];\n"
    "  }\n"
    "#endif\n"
    "  vec3 n = normalize(vN); if (!gl_FrontFacing) n = -n;\n"
    "  float s = (gl_FragCoord.x + gl_FragCoord.y) / uStripe; float w = abs(fract(s) - 0.5) * 2.0; float fw = fwidth(s) * 2.0;\n"
    "  float on = 1.0 - smoothstep(0.50 - fw, 0.50 + fw, w - 0.14 * uLit - 0.04 * uNone);\n"
    "  vec3 gap = mix(uPart, uHeld, 0.16 + 0.10 * uLit);\n"
    "  vec3 base = mix(gap, uHeld, on * mix(1.0, 0.45, uDim));\n"
    "  vec3 L1 = -normalize(vec3(0.45, -0.62, -0.64)), L2 = -normalize(vec3(-0.7, -0.1, -0.5));\n"
    "  float light = 0.54 + 0.42 * max(dot(n, L1), 0.0) + 0.12 * max(dot(n, L2), 0.0);\n"
    "  vec3 c = base * light + vec3(0.08) * pow(max(dot(n, normalize(L1 + vec3(0.0, 0.0, 1.0))), 0.0), 40.0);\n"
    "  occSetFragColor(vec4(c, 1.0));\n"
    "}\n";

static NCollection_Vec3<float> lin(const char* hex) { return (NCollection_Vec3<float>)hexColour(hex).Rgb(); }
static NCollection_Vec3<float> linRgb(double r, double g, double b) {      // pm-gl's held colours, written as sRGB
    return (NCollection_Vec3<float>)Quantity_Color(r, g, b, Quantity_TOC_sRGB).Rgb();
}

// one program per look (rest, lit, dim) and kind (a way out, none), made once and shared by every lump
static occ::handle<Graphic3d_ShaderProgram> program(int look, bool none) {
    static occ::handle<Graphic3d_ShaderProgram> made[3][2];
    static double madeFor = -1;
    if (madeFor != g_stripePx) { for (auto& a : made) for (auto& b : a) b.Nullify(); madeFor = g_stripePx; }
    auto& p = made[look][none ? 1 : 0];
    if (!p.IsNull()) return p;
    p = new Graphic3d_ShaderProgram();
    p->SetId(TCollection_AsciiString("prometheus_stripes_") + look + "_" + (none ? 1 : 0) + "_" + (int)std::lround(g_stripePx * 10));
    p->SetNbLightsMax(0);
    p->SetNbClipPlanesMax(8);
    auto v3 = [](const NCollection_Vec3<float>& c) {
        char b[96];
        snprintf(b, sizeof b, "vec3(%.6f, %.6f, %.6f)", c.x(), c.y(), c.z());
        return std::string(b);
    };
    auto f1 = [](double x) { char b[32]; snprintf(b, sizeof b, "%.4f", x); return std::string(b); };
    std::string defs = "#define uHeld " + v3(none ? linRgb(0.49, 0.11, 0.09) : linRgb(0.9, 0.28, 0.25)) + "\n" +
                       "#define uPart " + v3(lin("#e2d9c8")) + "\n" +
                       "#define uStripe " + f1(g_stripePx) + "\n" +
                       "#define uLit " + f1(look == 1 ? 1 : 0) + "\n" +
                       "#define uDim " + f1(look == 2 ? 1 : 0) + "\n" +
                       "#define uNone " + f1(none ? 1 : 0) + "\n";
    std::string fs = defs + (g_breakStripes ? "this does not compile;\n" : "") + FS;
    p->AttachShader(Graphic3d_ShaderObject::CreateFromSource(Graphic3d_TOS_VERTEX, VS));
    p->AttachShader(Graphic3d_ShaderObject::CreateFromSource(Graphic3d_TOS_FRAGMENT, fs.c_str()));
    if (!p->IsDone()) StripePrs::shaderOk = false;
    return p;
}

StripePrs::StripePrs(std::vector<float> tri, bool noWay) : tri_(std::move(tri)), noWay_(noWay) {
    Graphic3d_MaterialAspect mat = plainMaterial();
    Quantity_Color c = hexColour(noWay ? "#7c1d18" : "#e5483f");
    mat.SetColor(c);
    myDrawer->SetShadingAspect(new Prs3d_ShadingAspect());
    myDrawer->ShadingAspect()->SetMaterial(mat);
    myDrawer->ShadingAspect()->SetColor(c);
    myDrawer->ShadingAspect()->Aspect()->SetInteriorStyle(Aspect_IS_SOLID);
    // just in front of the part's own faces
    myDrawer->ShadingAspect()->Aspect()->SetPolygonOffsets(Aspect_POM_Fill, -1.0f, -2.0f);
    SetDisplayMode(0);
    setLook(0);
}

void StripePrs::setLook(int look) {
    look_ = look;
    occ::handle<Graphic3d_ShaderProgram> prog = shaderOk ? program(look, noWay_) : nullptr;
    myDrawer->ShadingAspect()->Aspect()->SetShaderProgram(shaderOk ? prog : nullptr);
    SynchronizeAspects();
}

void StripePrs::Compute(const occ::handle<PrsMgr_PresentationManager>&, const occ::handle<Prs3d_Presentation>& prs, const int mode) {
    if (mode != 0 || tri_.empty()) return;
    size_t nT = tri_.size() / 9;
    occ::handle<Graphic3d_ArrayOfTriangles> a = new Graphic3d_ArrayOfTriangles((int)(nT * 3), 0, Graphic3d_ArrayFlags_VertexNormal);
    for (size_t t = 0; t < nT; ++t) {
        const float* q = &tri_[t * 9];
        gp_Vec e1(q[3] - q[0], q[4] - q[1], q[5] - q[2]), e2(q[6] - q[0], q[7] - q[1], q[8] - q[2]);
        gp_Vec n = e1.Crossed(e2);
        gp_Dir d = n.Magnitude() > 1e-20 ? gp_Dir(n) : gp_Dir(0, 0, 1);
        for (int k = 0; k < 3; ++k) a->AddVertex(gp_Pnt(q[k * 3], q[k * 3 + 1], q[k * 3 + 2]), d);
    }
    occ::handle<Graphic3d_Group> g = prs->NewGroup();
    g->SetGroupPrimitivesAspect(myDrawer->ShadingAspect()->Aspect());
    g->AddPrimitiveArray(a);
}
