// Shared basics. Every source file includes this first: it brings in the full windows.h (cpp-httplib needs it
// before OpenCASCADE pulls in a smaller one).
#pragma once
#include <winsock2.h>
#include <windows.h>

#include <array>
#include <cmath>
#include <functional>
#include <map>
#include <memory>
#include <optional>
#include <set>
#include <string>
#include <vector>

#include <nlohmann/json.hpp>

using json = nlohmann::json;
using V3 = std::array<double, 3>;

std::string utf8(const std::wstring& w);
std::wstring wide(const std::string& s);
double nowSeconds();                                   // steady clock, seconds
void logLine(const std::string& text);                 // debug log beside the exe (prometheus-native.log)

inline double dot3(const V3& a, const V3& b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
inline V3 add3(const V3& a, const V3& b, double s = 1) { return {a[0] + b[0] * s, a[1] + b[1] * s, a[2] + b[2] * s}; }
inline V3 sub3(const V3& a, const V3& b) { return {a[0] - b[0], a[1] - b[1], a[2] - b[2]}; }
inline V3 cross3(const V3& a, const V3& b) { return {a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]}; }
inline V3 unit3(const V3& a) { double l = std::sqrt(dot3(a, a)); if (l < 1e-300) l = 1; return {a[0] / l, a[1] / l, a[2] / l}; }
inline double clampd(double x, double a, double b) { return x < a ? a : x > b ? b : x; }
inline json round3(const V3& v, int digits) {
    double k = std::pow(10.0, digits);
    return json::array({std::round(v[0] * k) / k, std::round(v[1] * k) / k, std::round(v[2] * k) / k});
}
