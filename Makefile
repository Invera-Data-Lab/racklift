.PHONY: setup dashboard dashboard-public deploy-public check sim help

help:
	@echo "RackLift v5 (ASTIK) workspace shortcuts (delegates into private/ submodule):"
	@echo "  make setup             Initialize submodule, enable recursive pulls, install pixi env & hooks"
	@echo "  make dashboard         Launch full local engineering studio (http://127.0.0.1:8860/)"
	@echo "  make dashboard-public  Build public 3D showcase bundle"
	@echo "  make deploy-public     Build and publish interactive 3D showcase to GitHub Pages"
	@echo "  make check             Run private core verification suite"
	@echo "  make sim               Launch C++ 3D physics simulator"

setup:
	git config submodule.recurse true
	git submodule update --init --recursive
	cd private && git lfs pull && git config core.hooksPath .githooks && pixi install

dashboard:
	cd private && pixi run dashboard

dashboard-public:
	cd private && pixi run dashboard-public

deploy-public:
	cd private && ./scripts/deploy_public.sh

check:
	cd private && $(MAKE) check

sim:
	cd private && pixi run sim
