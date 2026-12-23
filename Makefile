# RackLift5 - short commands. `make` (or `make help`) lists them.
# Each target runs the pixi task of the same name (pixi.toml holds the real commands, inputs and dependencies),
# so `make sim` and `pixi run sim` do the same thing. Needs pixi; the C++ sim also needs xmake + a C++20 compiler.
# Windows: install make with `winget install GnuWin32.Make` or `scoop install make`, or call `pixi run <task>` directly.

PIXI ?= pixi
.DEFAULT_GOAL := help
.PHONY: help setup hooks dashboard build-all build-pod build-crossing build-legs build-body build-full build-compartment \
        build-forklift check-pod drawings machining-drawings light-models rig sim sim-check sim-test sim-build diag diag-test check clean

help:  ## list the commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-z-]+:.*## / {printf "  make %-20s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

setup:  ## install the Python environment (once, and after pixi.toml changes)
	$(PIXI) install

hooks:  ## enable the smart Git pre-commit hook (.githooks/pre-commit)
	git config core.hooksPath .githooks

dashboard:  ## web dashboard = the official docs (http://127.0.0.1:8860/)
	$(PIXI) run dashboard

# ---- CAD: each builder checks collisions and re-exports STEP / STL
build-all:  ## rebuild + collision-check every assembly, in order
	$(PIXI) run build-all
build-pod:  ## Option 1 swivel pod (P parts)
	$(PIXI) run build-pod
build-crossing:  ## pod on a crossing + deadbolt checks
	$(PIXI) run build-crossing
build-legs:  ## dual legs on the 2-bay rails
	$(PIXI) run build-legs
build-body:  ## body, tray, picker
	$(PIXI) run build-body
build-full:  ## full robot on rails + racks
	$(PIXI) run build-full
build-compartment:  ## forklift Objects Compartment
	$(PIXI) run build-compartment
build-forklift:  ## full robot + forklift (the current design)
	$(PIXI) run build-forklift
check-pod:  ## exact pairwise pod collision check at 0 / 45 / 90 deg
	$(PIXI) run check-pod
drawings:  ## ISO A3 2D drawings -> docs/drawings/
	$(PIXI) run drawings
machining-drawings:  ## lathe / shop-cut drawings -> docs/drawings/
	$(PIXI) run machining-drawings

# ---- light models + rig (data for the sim and the dashboard's Light mode)
light-models:  ## low-poly GLBs -> sim/build/light/
	$(PIXI) run light-models
rig:  ## robot_rig.json (parts, colours, masses, rack geometry) for the sim
	$(PIXI) run rig

# ---- C++ sim (raylib + Jolt + the real controller)
sim:  ## sim window: the robot in its rack
	$(PIXI) run sim
sim-check:  ## headless feasibility report (fails if the robot cannot do the cycle)
	$(PIXI) run sim-check
sim-test:  ## controller unit tests
	$(PIXI) run sim-test
sim-build:  ## build the sim only
	$(PIXI) run sim-build

# ---- diagnostics (docs/plans/calibration-diagnostics.md); the dashboard's Diagnostics page shows the report
diag:  ## self-test + CALIBRATE + self-test on the sim robot (SEED=N: randomly assembled robot)
	$(PIXI) run diag $(if $(SEED),--assembly-seed $(SEED))
diag-test:  ## CALIBRATE must recover random assemblies; injected faults raise the right codes
	$(PIXI) run diag-test

check: check-pod build-crossing sim-test sim-check diag-test  ## the quick pre-commit checks (see CLAUDE.md for the full list)

clean:  ## delete generated build output (sim meshes, light models, rig, C++ build) - rebuild with make build-all
	rm -rf sim/build sim3d/build build .xmake sim3d/.xmake
