{
    depfiles_format = "gcc",
    files = {
        "tests/test_controller.cpp"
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
            "-O3",
            "-std=c++20",
            "-Isrc",
            "-DNDEBUG"
        }
    },
    depfiles = "../build/.objs/control_tests/macosx/arm64/release/tests/__cpp_test_controller.cpp.cpp:   tests/test_controller.cpp src/control/controller.hpp   src/control/config.hpp src/control/hal.hpp\
"
}