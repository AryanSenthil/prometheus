// The Comment card's one call: the `comment` tool of the tool server, sent off the window's thread so the window
// never waits for it (the tool asks this same window for its state and a picture before it answers).
#pragma once
#include "common.h"

#include <mutex>

namespace pm {
struct CommentReply {
    std::mutex m;
    bool done = false;                     // the call has ended, one way or the other
    bool reached = false;                  // the tool server answered (its answer may still be a refusal)
    json answer;                           // the tool's answer: say, number, file, picture, or error and do
};
// POST /tool/comment {text, who?} on 127.0.0.1:port; when it ends, the reply is filled and the window asked for a frame
std::shared_ptr<CommentReply> sendComment(int port, const std::string& text, const std::string& who, HWND wake);

// The STEP file's name (no folder) the tool server has open, read from /result/mold.json ("file"), for the title when
// this window has not learned the session's file itself (a window joined to a server with another --home)
struct FileNameReply {
    std::mutex m;
    bool done = false;
    std::string session, name;
};
std::shared_ptr<FileNameReply> fetchFileName(int port, const std::string& session, HWND wake);
}
