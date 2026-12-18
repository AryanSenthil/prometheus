// The whole window's pixels (3D view and panels), read before the swap, as PNG for --shot and as the JPEG the
// picture tool expects (data URL, at most 1100 px wide, like the browser window's).
#pragma once
#include "common.h"

struct Pixels { int w = 0, h = 0; std::vector<unsigned char> rgb; };

Pixels readBackBuffer(int w, int h);
bool writePng(const std::string& file, const Pixels& px);
std::string jpegDataUrl(const Pixels& px, int maxWidth = 1100, int quality = 84);
