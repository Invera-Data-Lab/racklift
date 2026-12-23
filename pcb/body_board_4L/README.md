# Body board REV O, 4-layer experiment (not ordered)

This is a copy of the REV O body board (commit 0632ba0, the board that was ordered), turned into
4 layers: **F.Cu signals / In1 solid GND / In2 solid GND / B.Cu signals**. Parts, placement and routing
are the same as REV O. The 2-layer board in `pcb/body_board/` is still the real one.

Made with `to4L.py` (in this folder):
- copper layer count 4, with full-board GND zones on In1 and In2 (FULL pad connection);
- the antenna and H1 keepouts extended to the inner layers;
- 27 extra GND vias, each next to a capacitor or chip GND pad that had no via within 1.6 mm,
  placed only where the via and its link track keep 0.2 mm clearance.
  All existing GND stitching and thermal vias now connect to both planes.

Checks (2026-12-23):
- DRC: 0 errors, 0 unconnected. Only the same 7 known warnings as REV O
  (5 dead-end VBAT stubs, ESP32 outline over the edge).
- `power_check.py`: 33/33 OK.

|                                  | REV O 2-layer | 4-layer |
|----------------------------------|---------------|---------|
| GND vias                         | 362           | 389     |
| Caps with a GND via within 1.6 mm | 17 / 36       | 23 / 36 |
| GND copper per layer             | F 63 %, B 63 % | F 64 %, In1 92 %, In2 92 %, B 67 % |

Not done yet (a real REV P would do these):
- move the decoupling caps next to their chips;
- an HX711 supply filter;
- an inner power plane instead of the second GND plane.

Gerbers: `sim/build/pcb/body_board_4L/body_board_4L_gerbers.zip`. Order it as 4 layers, 1.6 mm, 1 oz outer.
