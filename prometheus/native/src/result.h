// Reading a result: mold.json, session.json, the mesh files, and the STEP file's exact faces.
#pragma once
#include "common.h"
#include "state.h"

namespace httplib { class Client; }

// Fetch the result now on the server. Meshes are kept by address (a result file never changes once written) and
// the STEP file by path, size and time. Returns null with `problem` set when there is nothing to show.
// `homes`: folders that may hold the session folders (the --home given, else prometheus/sessions), where the
// session's own session.json is read from disk for the STEP file's path.
std::unique_ptr<Result> fetchResult(httplib::Client& c, const std::string& version, std::string& problem,
                                    const std::vector<std::string>& homes);

std::shared_ptr<MeshData> parseStl(const std::string& bytes);

// Reads the session's session.json from disk once, for the STEP file's path, and keeps it. Call it only when the
// tool server has been quiet for a moment: while this window holds the file open, the server cannot replace it.
bool learnSessionFile(const std::vector<std::string>& homes, const std::string& session);
