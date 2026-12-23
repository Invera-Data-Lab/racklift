-- RackLift5 sim: raylib (render) + Jolt Physics, running the real controller (src/control) against a simulated HAL.
--   xmake f -m release -y      # first time: fetches raylib, joltphysics, nlohmann_json
--   xmake                      # build
--   xmake run racklift_sim     # window;  xmake run racklift_sim --headless  -> feasibility report
--   xmake run control_tests    # controller unit tests (no graphics, no physics)
--   xmake run sim_tests        # calibration + diagnostics on randomly assembled sim robots (physics, no graphics)
set_project("racklift5_sim")
set_version("0.1.0")
set_languages("c++20")
add_rules("mode.debug", "mode.release")
set_defaultmode("release")

add_requires("raylib 5.5", "joltphysics", "nlohmann_json")

-- the controller: plain C++, only talks to control::Hal. The firmware can build this same library.
target("racklift_control")
    set_kind("static")
    add_files("src/control/*.cpp")
    add_includedirs("src", {public = true})
    set_warnings("all", "extra")

target("racklift_sim")
    set_kind("binary")
    add_deps("racklift_control")
    add_files("src/sim/*.cpp", "src/main.cpp")
    add_packages("raylib", "joltphysics", "nlohmann_json")
    set_rundir("$(projectdir)/..")        -- repo root, so sim/build/... paths resolve
    if is_plat("macosx") then
        add_frameworks("Cocoa", "IOKit", "CoreVideo", "OpenGL")
    end

target("control_tests")
    set_kind("binary")
    add_deps("racklift_control")
    add_files("tests/*.cpp")
    set_rundir("$(projectdir)/..")

-- the controller on the Jolt sim without graphics: CALIBRATE over random assemblies, fault injection
target("sim_tests")
    set_kind("binary")
    add_deps("racklift_control")
    add_files("tests/sim/*.cpp", "src/sim/sim_hal.cpp", "src/sim/physics.cpp", "src/sim/devices.cpp", "src/sim/power.cpp", "src/sim/rig.cpp", "src/sim/report.cpp")
    add_packages("joltphysics", "nlohmann_json")
    set_rundir("$(projectdir)/..")
