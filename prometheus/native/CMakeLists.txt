cmake_minimum_required(VERSION 3.24)
project(prometheus_native CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(OpenCASCADE CONFIG REQUIRED)
find_package(imgui CONFIG REQUIRED)
find_package(nlohmann_json CONFIG REQUIRED)
find_package(httplib CONFIG REQUIRED)
find_path(STB_INCLUDE_DIR stb_image_write.h REQUIRED)

# One executable. The three modules (section, panels, caught) each have their own files under src/modules/; every
# .cpp there is built, so a module that adds a file does not edit this list (build.bat picks new files up).
file(GLOB MODULE_SOURCES CONFIGURE_DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/src/modules/*.cpp)
add_executable(Prometheus WIN32
    src/main.cpp
    src/app.cpp
    src/options.cpp
    src/helper.cpp
    src/bridge.cpp
    src/result.cpp
    src/timeline.cpp
    src/mesh_prs.cpp
    src/scene.cpp
    src/viewer.cpp
    src/calls.cpp
    src/overlay.cpp
    src/capture.cpp
    ${MODULE_SOURCES})
target_include_directories(Prometheus PRIVATE ${OpenCASCADE_INCLUDE_DIR} ${STB_INCLUDE_DIR} src)
target_compile_definitions(Prometheus PRIVATE NOMINMAX UNICODE _UNICODE _CRT_SECURE_NO_WARNINGS)
target_compile_options(Prometheus PRIVATE /utf-8 /W3 /EHsc /MP)
target_link_libraries(Prometheus PRIVATE
    ${OpenCASCADE_LIBRARIES}
    imgui::imgui
    nlohmann_json::nlohmann_json
    httplib::httplib
    opengl32 dwmapi shcore)
# Store only the .pdb's file name in the exe, not the folder it was built in (the exe is shared; the folder would
# carry the builder's account name).
target_link_options(Prometheus PRIVATE /PDBALTPATH:%_PDB%)
