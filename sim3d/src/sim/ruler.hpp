// sim::Ruler - X / Y / Z guide rulers in the rack frame (z up), labelled in mm or cm.
//
//   Ruler r = Ruler::for_rack(rig);          // spans the rack: x along the rails, y into the shelves, z up
//   inside BeginMode3D:  r.draw_grid();      // floor grid (50 / 100 / 500 mm lines, fading out) + back-wall grid
//                        r.draw_3d();        // axis lines + ticks (10 mm minor, 100 mm major)
//   after EndMode3D:     r.draw_labels(camera, font, cm);   // numbers at every major tick, facing the screen
//
// Colours follow the usual convention: X red, Y green, Z blue. Floor grid: 50 mm squares; back wall: 100 mm.
#pragma once
#include <raylib.h>

#include "sim/rig.hpp"

namespace rl::sim {

struct Ruler {
    Vector3 origin_mm{0, 0, 0};
    float x0 = 0, x1 = 800, y0 = 0, y1 = 400, z0 = 0, z1 = 1000;   // extents along each axis, mm from the origin
    float minor = 10, major = 100;                                  // tick spacing, mm

    static Ruler for_rack(const Rig& rig);
    void draw_3d() const;
    void draw_grid() const;
    void draw_labels(const Camera3D& cam, const Font& font, bool cm) const;
};

}  // namespace rl::sim
