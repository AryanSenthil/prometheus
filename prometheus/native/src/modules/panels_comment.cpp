#include <httplib.h>
#include "common.h"
#include "panels_comment.h"

#include <thread>

namespace pm {
std::shared_ptr<CommentReply> sendComment(int port, const std::string& text, const std::string& who, HWND wake) {
    auto reply = std::make_shared<CommentReply>();
    json body{{"text", text}};
    if (!who.empty()) body["who"] = who;
    std::string data = body.dump();
    std::thread([reply, port, data, wake] {
        httplib::Client c("127.0.0.1", port);
        c.set_connection_timeout(std::chrono::seconds(3));
        c.set_read_timeout(std::chrono::seconds(45));     // the tool waits up to 28 s for this window's state and picture
        auto r = c.Post("/tool/comment", data, "application/json");
        json answer;
        bool reached = false;
        if (r && r->status == 200) {
            try { answer = json::parse(r->body); reached = answer.is_object(); } catch (...) { reached = false; }
        }
        {
            std::lock_guard<std::mutex> l(reply->m);
            reply->reached = reached;
            reply->answer = reached ? answer : json();
            reply->done = true;
        }
        logLine(std::string("comment: ") + (reached ? answer.value("say", std::string()) : "the tool server did not answer"));
        if (wake) InvalidateRect(wake, nullptr, FALSE);
    }).detach();
    return reply;
}

std::shared_ptr<FileNameReply> fetchFileName(int port, const std::string& session, HWND wake) {
    auto reply = std::make_shared<FileNameReply>();
    reply->session = session;
    std::thread([reply, port, wake] {
        httplib::Client c("127.0.0.1", port);
        c.set_connection_timeout(std::chrono::seconds(2));
        c.set_read_timeout(std::chrono::seconds(10));
        auto r = c.Get("/result/mold.json");
        std::string name;
        if (r && r->status == 200) {
            try {
                json mold = json::parse(r->body);
                if (mold.value("session", std::string()) == reply->session) name = mold.value("file", std::string());
            } catch (...) {}
        }
        size_t k = name.find_last_of("\\/");               // a name only, whatever the server sent
        if (k != std::string::npos) name = name.substr(k + 1);
        {
            std::lock_guard<std::mutex> l(reply->m);
            reply->name = name.substr(0, 120);
            reply->done = true;
        }
        if (wake) InvalidateRect(wake, nullptr, FALSE);
    }).detach();
    return reply;
}
}
