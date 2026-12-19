// The STEP file's name (no folder) the tool server has open, read from /result/mold.json ("file"), for the title when
// this window has not learned the session's file itself (a window joined to a server with another --home)
#pragma once
#include "common.h"

#include <mutex>

namespace pm {
struct FileNameReply {
    std::mutex m;
    bool done = false;
    std::string session, name;
};
std::shared_ptr<FileNameReply> fetchFileName(int port, const std::string& session, HWND wake);
}
