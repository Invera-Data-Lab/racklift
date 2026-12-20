{
    depfiles_format = "gcc",
    files = {
        "src/control/controller.cpp"
    },
    values = {
        "/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin/clang++",
        {
            "-Qunused-arguments",
            "-target",
            "arm64-apple-macos26.3",
            "-isysroot",
            "/Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX26.5.sdk",
            "-fvisibility=hidden",
            "-fvisibility-inlines-hidden",
            "-Wall",
            "-Wextra",
            "-O3",
            "-std=c++20",
            "-Isrc",
            "-DNDEBUG"
        }
    },
    depfiles = "../build/.objs/racklift_control/macosx/arm64/release/src/control/__cpp_controller.cpp.cpp:   src/control/controller.cpp src/control/controller.hpp   src/control/config.hpp src/control/hal.hpp\
"
}