#include "common.h"
#include "capture.h"

#include <GL/gl.h>

#define STB_IMAGE_WRITE_IMPLEMENTATION
#include <stb_image_write.h>
#define STB_IMAGE_RESIZE_IMPLEMENTATION
#include <stb_image_resize2.h>

Pixels readBackBuffer(int w, int h) {
    Pixels px;
    px.w = w;
    px.h = h;
    px.rgb.resize((size_t)w * h * 3);
    std::vector<unsigned char> raw((size_t)w * h * 3);
    glReadBuffer(GL_BACK);
    glPixelStorei(GL_PACK_ALIGNMENT, 1);
    glReadPixels(0, 0, w, h, GL_RGB, GL_UNSIGNED_BYTE, raw.data());
    for (int y = 0; y < h; ++y) memcpy(&px.rgb[(size_t)y * w * 3], &raw[(size_t)(h - 1 - y) * w * 3], (size_t)w * 3);
    return px;
}

bool writePng(const std::string& file, const Pixels& px) {
    std::string bytes;
    stbi_write_png_to_func([](void* ctx, void* data, int size) { ((std::string*)ctx)->append((const char*)data, size); },
                           &bytes, px.w, px.h, 3, px.rgb.data(), px.w * 3);
    FILE* f = _wfopen(wide(file).c_str(), L"wb");
    if (!f) return false;
    size_t n = fwrite(bytes.data(), 1, bytes.size(), f);
    fclose(f);
    return n == bytes.size() && !bytes.empty();
}

static std::string base64(const std::string& in) {
    static const char* t = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string out;
    out.reserve((in.size() + 2) / 3 * 4);
    size_t i = 0;
    for (; i + 2 < in.size(); i += 3) {
        unsigned v = ((unsigned char)in[i] << 16) | ((unsigned char)in[i + 1] << 8) | (unsigned char)in[i + 2];
        out += t[v >> 18]; out += t[(v >> 12) & 63]; out += t[(v >> 6) & 63]; out += t[v & 63];
    }
    if (i + 1 == in.size()) {
        unsigned v = (unsigned char)in[i] << 16;
        out += t[v >> 18]; out += t[(v >> 12) & 63]; out += "==";
    } else if (i + 2 == in.size()) {
        unsigned v = ((unsigned char)in[i] << 16) | ((unsigned char)in[i + 1] << 8);
        out += t[v >> 18]; out += t[(v >> 12) & 63]; out += t[(v >> 6) & 63]; out += '=';
    }
    return out;
}

std::string jpegDataUrl(const Pixels& px, int maxWidth, int quality) {
    const Pixels* src = &px;
    Pixels shrunk;
    if (px.w > maxWidth) {
        shrunk.w = maxWidth;
        shrunk.h = std::max(1, (int)std::lround((double)px.h * maxWidth / px.w));
        shrunk.rgb.resize((size_t)shrunk.w * shrunk.h * 3);
        stbir_resize_uint8_srgb(px.rgb.data(), px.w, px.h, px.w * 3, shrunk.rgb.data(), shrunk.w, shrunk.h, shrunk.w * 3, STBIR_RGB);
        src = &shrunk;
    }
    std::string bytes;
    stbi_write_jpg_to_func([](void* ctx, void* data, int size) { ((std::string*)ctx)->append((const char*)data, size); },
                           &bytes, src->w, src->h, 3, src->rgb.data(), quality);
    return "data:image/jpeg;base64," + base64(bytes);
}
