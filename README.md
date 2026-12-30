<p align="center">
  <img src="docs/renders/racklift5_cover_banner.png" alt="RackLift v5 ASTIK — Autonomous Rack-Climbing Robot & Custom Embedded Electronics" width="100%" />
</p>

# RackLift v5 · ASTIK

An autonomous **2-axis rack-climbing & warehouse retrieval robot** developed by **Invera Data Lab** (Department of Physics, University of Colombo, Sri Lanka) for the **SLIoT Challenge 2027**.

RackLift v5 combines dual swiveling climb/travel legs, mechanical Center-Presence deadbolt crossings, an embedded two-stage differential forklift (`+240 mm` reach) with integrated load-cell weighing, custom 2-layer SMD electronics, and a real-time 3D physics digital twin.

> **Interactive 3D Showcase (Live):** **[invera-data-lab.github.io/racklift](https://invera-data-lab.github.io/racklift/)**
> Explore the animated 3D robot, step-by-step exploded assembly viewer, and multi-tier autonomous warehouse facility preview directly in your browser.

<table>
  <tr>
    <td width="58%" align="center">
      <img src="docs/renders/racklift5_robot_cad.jpg" alt="RackLift v5 ASTIK Full 3D Robot Assembly" /><br />
      <sub><strong>Full 3D Robot Assembly</strong> — Dual swivel legs, 2020 geared crossings, embedded forklift &amp; active cooling</sub>
    </td>
    <td width="42%" align="center">
      <img src="docs/renders/body_board_rev_o6_3d.png" alt="RackLift v5 ASTIK Custom Controller PCB" /><br />
      <sub><strong>Custom Controller PCB (REV O6)</strong> — Multi-rail DC-DC regulation, stepper &amp; dual H-bridge drive, sensor conditioning</sub>
    </td>
  </tr>
</table>

---

## System Highlights

| Subsystem | Architecture |
|---|---|
| **Dual-Axis Rack Climbing** | Upper and lower swivel pods travel along horizontal and vertical 2020 T-slot rack tracks via 90° geared transitions |
| **Passive Crossing Interlocks** | Mechanical Center-Presence deadbolt crossings keep unvisited track junctions locked automatically |
| **Embedded 2-Stage Forklift** | Compact 1:2 differential reach mechanism (`+240 mm` extension) with load-cell tray and zero stowed overhang |
| **Custom Embedded Electronics** | 2-layer SMD mainboard with dual switching buck rails, silent stepper + H-bridge motor drivers, Hall sensing, and thermal/SI analysis |
| **Physics Digital Twin** | Real-time 3D physics & power simulation validating kinematics, deadbolt interlocks, and closed-loop calibration |

---

## Repository Layout

| Path | Description |
|---|---|
| [`docs/renders/`](docs/renders/) | Public showcase renders and visual media |
| `private/` | Private engineering submodule (`Invera-Data-Lab/racklift-core`) containing CAD, PCB designs, embedded firmware, C++ physics simulator, and internal build/analysis tooling |
| [`Makefile`](Makefile) | Convenience shortcuts forwarding workspace commands into `private/` |

---

## Team Development Setup (Authorized Members)

The engineering core lives in the private submodule `private/`. Team members with repository access can set up the full environment with:

```bash
git lfs install
git clone --recurse-submodules https://github.com/Invera-Data-Lab/racklift.git
cd racklift
make setup          # enables recursive submodule pulls + git hooks inside private/
make dashboard      # launches the full local engineering studio at http://127.0.0.1:8860/
```

To publish an updated 3D showcase to GitHub Pages (`gh-pages`):

```bash
make deploy-public
```

---

## Team & Contact

**Invera Data Lab** · Department of Physics, University of Colombo, Sri Lanka
Built for the **SLIoT Challenge 2027**. For collaboration, sponsorship, or academic inquiries, please reach out via [Invera Data Lab on GitHub](https://github.com/Invera-Data-Lab).
