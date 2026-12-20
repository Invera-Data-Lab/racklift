{
    files = {
        "../build/.objs/control_tests/macosx/arm64/release/tests/test_controller.cpp.o",
        "../build/macosx/arm64/release/libracklift_control.a"
    },
    values = {
        "/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin/clang++",
        {
            "-target",
            "arm64-apple-macos26.3",
            "-isysroot",
            "/Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX26.5.sdk",
            "-lz",
            "-L../build/macosx/arm64/release",
            "-Wl,-x",
            "-Wl,-dead_strip",
            "-lracklift_control"
        }
    }
}