#include <httplib.h>
#include "common.h"
#include "panels_title.h"

#include <thread>

namespace pm {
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
