# RackLift5 v3 - shopping list: swivel pods + rail crossings

Every part that is bought, cut or machined gets a number, the same way printed parts carry P-numbers.

| Prefix | Meaning |
|---|---|
| `E` | motors, servos and electronics (sensors, boards, drivers) |
| `H` | hardware bought as-is (bearings, screws, nuts, washers, T-nuts, kits) |
| `M` | workshop parts cut or machined from stock (lathe / cutting shop) |
| `P` | 3D-printed parts (engraved ID + batch, see `CLAUDE.md`) |

The quantities below are for the whole build:
- **Swivel pods:** 2 (one per hub). The robot has 2 hubs, and each has one pod.
- **Rail crossings:** 24 (12 bays × 2 rails). Each crossing has one turning rail piece on its own pivot.

All screws are metric ISO/DIN. Plain zinc-plated 8.8 steel is fine, or A2 stainless if you want no rust.

Where to buy:
- screws, nuts and washers: Pettah fastener / hardware shops
- bearings, motors and servos: tronic.lk (or bearing shops)
- `M` parts: any lathe or metal-cutting shop

Take this page, the dimensioned shop blueprints in [`docs/drawings/`](./drawings/) (`M01.svg`–`M04.svg`, `M-COL.svg` — also viewable under **Metal / Lathe / Cut** in the dashboard `/print-parts/`), and a sample part to the shop.

---

## 1. Swivel pod (×2)

### Motors, servos, kits

| ID | Part | Material / spec | Size | Per pod | Total | Where |
|---|---|---|---|---|---|---|
| E01 | 4632-370 worm gear motor, 12 V, 100 RPM | steel gearbox, 6 mm D-shaft (5.5 mm flat), M3 axial hole in shaft | gearbox 32 × 22.5 × 46, can Ø24.4 × 30.8 | 1 | 2 | tronic.lk |
| E02 | TD-8125MG servo, 180°, 25T spline | metal gear | body 40 × 20.5, ears 54.5 span, ear holes Ø4.2 on 49.5 × 10 | 1 | 2 | tronic.lk |
| H01 | OpenBuilds MT0134 gantry plate | aluminium | 65.5 × 65.5 × 3 | 1 | 2 | 3D-printer / CNC shop |
| H02 | Delrin V-wheel kit (wheel + bearings + 6 mm spacer + M5 screw + nyloc) | Delrin, 2 × 625ZZ inside | wheel Ø24 × 10.95, spacer 6 mm | 4 | 8 | 3D-printer / CNC shop |
| H03 | 25T aluminium servo horn, round | CNC aluminium | Ø20 × 3.5, 4 × M3 tapped on 14 mm PCD (bolt-circle diameter) | 1 | 2 | tronic.lk (often with the servo) |
| H04 | 608ZZ ball bearing (608-2RS = sealed) | steel | 8 × 22 × 7 | 2 | 4 | tronic.lk / bearing shop |
| H27 | NdFeB N35/N52 disc magnet (swivel target) | neodymium (glued in `P01` hub magnet lug at `(-11.0, +11.0)`) | Ø3 × 1.8 | 1 | 2 | tronic.lk / magnet shop |

### Swivel axle + spacers (workshop)

| ID | Part | Material | Size / work | Per pod | Total |
|---|---|---|---|---|---|
| M01 | Common swivel axle | 8 mm bright mild steel or silver steel. **Not** a hardened linear rod, because it can't be tapped. | Ø8 h9, **69 mm** long, faces square; both ends drilled Ø3.3 × 12 deep and tapped **M4 × 10** | 1 | 2 |
| M02 | Axle spacer, bottom | steel tube 12 OD × 8.2 ID (or turned from 12 mm bar) | **12.0 mm** long, faces square | 1 | 2 |
| M03 | Axle spacer, top-bearing | same tube | **4.5 mm**: trim on assembly so the top stack is snug | 1 | 2 |
| M04 | Axle spacer, boss | same tube | **1.5 mm** | 1 | 2 |

### Screws, nuts, washers

| ID | Part | Standard | Per pod | Total | Used for |
|---|---|---|---|---|---|
| H10 | M4 × 10 socket cap | DIN 912 | 2 | 4 | axle ends (bottom + top) |
| H11 | M4 large washer, 12 mm OD | DIN 9021 | 1 | 2 | under the bottom axle screw (bears on the 608 inner race only) |
| H12 | M4 washer | DIN 125 | 5 | 10 | top axle screw (1) + over EPDM rubber washers on tube front (4) |
| H13 | M4 × 35 socket cap | DIN 912 | 4 | 8 | front of `40 × 25 × 2 mm` hollow alu column + `P07` anti-crush plug → captive `H25` M4 hex nut in `P04` |
| H25 | M4 hex nut (`7.0 mm AF × 3.2`) | DIN 934 | 4 | 8 | slides into `P04` side-entry captive hex nut slots |
| H26 | M4 EPDM / neoprene rubber washer (`9 × 4.2 × 1.2`) | EPDM rubber | 4 | 8 | between `H12` steel washer and aluminium column front face (absorbs hot/cold expansion & PETG creep) |
| H14 | M5 × 12 button head | ISO 7380 | 4 | 8 | carriage pod deck → MT0134 plate |
| H15 | M5 nyloc nut | DIN 985 | 4 | 8 | under the MT0134 plate |
| H16 | M3 × 6 button head | ISO 7380 | 4 | 8 | 4632-370 gearbox → pod front wall (low head clears the pinion) |
| H17 | M3 × 12 socket cap | DIN 912 | 6 | 12 | 20T gear → aluminium horn (4) + `623ZZ` pinion outboard bearing → motor shaft tip (1) + `P08` corner pocket → `MT0134` slot (1) |
| H18 | M3 × 14 pan head thread-forming ("PT", for plastic) | - | 4 | 8 | servo ears → body mount |
| H19 | M3 × 12 pan head thread-forming ("PT") | - | 5 | 10 | motor cap → pod (4), pinion cover → arm post (1) |
| H20 | M3 × 10 pan head thread-forming ("PT") | - | 6 | 12 | pinion cover → ear beside the front wall (2) + P11 40T gear → P01 posts (4) |
| H21 | M3 × 10 socket cap | DIN 912 | 3 | 6 | motor-can clamp: cap half ↔ P01 half |
| H22 | M3 hex nut (or nyloc DIN 985) | DIN 934 | 4 | 8 | motor-can clamp (3; use M3 × 12 if substituting 4 mm nyloc) + `P08` captive bottom nut pocket (1) |
| H24 | 623ZZ miniature ball bearing (`3 × 10 × 4`) | steel | 1 | 2 | `P06` outboard straddle support seated in `P03` front boss (replaces `H23`) |
| - | M3 × 8 servo spline screw | - | 1 | 2 | supplied with the servo |

### Printed (PETG, see the README "Printed part IDs" table)

Print settings: 0.2 mm layers, 4 walls, 40 % gyroid. Gears: 0.12 mm layers, 100 % infill.

| ID | Part | Overall size mm (x y z) | Volume | Per pod | Total | Print notes |
|---|---|---|---|---|---|---|
| P01 | Carriage pod (deck, tower, 40T, front wall, arm + post, can clamp front) | 104.9 × 64.7 × 86.4 | 58.7 cm³ | 1 | 2 | deck down, tree supports (arm hub, clamp lower edge) |
| P02 | Motor cap | 49.2 × 26.5 × 86.4 | 13.2 cm³ | 1 | 2 | back face down |
| P03 | Pinion cover | 48.5 × 19.6 × 31.5 | 7.3 cm³ | 1 | 2 | front plate down |
| P04 | Body mount (axle column, full-length cheeks, solid web) | 88.8 × 38.0 × 55.0 | 77.0 cm³ | 1 | 2 | top plate down |
| P05 | 20T swivel gear | 27.1 × 27.1 × 8.0 | 3.4 cm³ | 1 | 2 | flat, 100 % |
| P06 | 14T climb pinion | 23.6 × 9.8 × 24.0 | 2.1 cm³ | 1 | 2 | flat, 100 % |
| P07 | Column anti-crush plug (inside `40 × 25 × 2 mm` hollow alu column) | 35.8 × 20.8 × 80.0 | - | 1 | 2 | flat, slides inside column top & bottom (`M4 × 35` H13 bores) |
| P08 | Crossing `49E` differential Hall bracket (`MT0134` corner pocket + gusseted drop arm, `opt1_crossing_sensor_bracket.stl`) | 27.5 × 30.0 × 36.5 | - | 1 | 2 | wraps `MT0134` `(-X,+Y)` edge; holds `2 × 49E` chips **`8.0 mm` apart** (`(-46,+42)` & `(-38,+42)`), locked via `H17` + `H22` |
| P09 | Top swivel `A3144` sensor bridge (`P04` underside) + `P01` hub magnet lug | 4.8 × 28.4 × 3.5 | - | 1 | 2 | holds `2 × A3144` at `(-11.0, ±11.0)` (`0°` / `90°`, clear of `H25` nuts & boss) + `H27` `Ø3` magnet lug on `P01` rim |
| - | Shaft retainer (unmarked) | 10.0 × 2.5 × 10.0 | 0.2 cm³ | 1 | 2 | flat |

---

## 2. Rail crossing pivot (×24)

### Workshop parts

| ID | Part | Material | Size / work | Per crossing | Total |
|---|---|---|---|---|---|
| M10 | Rotor disc | 6 mm aluminium plate (laser / waterjet) | Ø42 × 6. Centre: Ø8.2 through + **hex pocket 13 mm AF × 5.6 deep** (M8 bolt head). 2 × Ø5.5 holes at ±14 mm on a diameter, counterbored Ø10 × 3 for M5 button heads | 1 | 24 |
| M11 | Pivot housing | aluminium bar Ø45 (lathe) | spigot **Ø27 g6** × 9.5 · flange Ø45 × 5 · body Ø27 × 10 · bores **Ø22 H7** × 8 (spigot end) and × 8.5 (body end) with a Ø18 shoulder 8 mm long between · 4 × Ø4.5 on a 36 mm circle at 45° | 1 | 24 |
| M12 | Crossing bracket (existing part, new holes) | 3–10 mm aluminium plate | bore **Ø27.1 H7** at the pivot; 4 × M4 tapped on a 36 mm circle at 45° (tap drill Ø3.3) | 1 | 24 |
| M13 | Front spacer | steel tube 12 × 8.2 | **3.5 mm** | 1 | 24 |
| M14 | Inner-race spacer (sets the preload) | steel tube 12 × 8.2, faces ground | **7.95 mm** = 0.05 shorter than the housing shoulder. Measure the shoulder and make it 0.05 shorter. | 1 | 24 |
| M15 | Preload collar | steel tube 12 × 8.2 | **2.0 mm** | 1 | 24 |
| M16 | Stop-pin sleeve | steel tube 10 × 5.2 | **20 mm** | 1 | 24 |

### Bought

| ID | Part | Standard / size | Per crossing | Total | Used for |
|---|---|---|---|---|---|
| H04 | 608ZZ ball bearing | 8 × 22 × 7 | 2 | 48 | preloaded pair in M11 |
| H30 | M8 × 40 hex bolt, 8.8 | DIN 933 | 1 | 24 | pivot (head in the M10 hex pocket) |
| H31 | M8 nyloc nut | DIN 985 | 1 | 24 | preload |
| H32 | M8 washer | DIN 125 | 1 | 24 | under the nyloc |
| H33 | M8 disc spring (Belleville) | DIN 6796 | 1 | 24 | keeps the preload. May need ordering online; without it, tighten to "no play, still turns freely". |
| H34 | M5 × 10 button head | ISO 7380 | 2 | 48 | rotor disc → rail piece |
| H35 | M5 drop-in T-nut for 2020 slot (6 mm opening; sits inside the slot behind the lips, about 10 × 10 × 4.4) | - | 3 | 72 | rotor screws (2) + stop pin (1), in the turning piece's back slot |
| H36 | M4 × 12 socket cap | DIN 912 | 4 | 96 | housing → bracket |
| H37 | M5 × 25 socket cap | DIN 912 | 1 | 24 | stop pin |
| H38 | M5 washer | DIN 125 | 1 | 24 | stop pin |
| H39 | M5 × 12 socket cap + M5 washer | DIN 912 / 125 | 2 + 2 | 48 + 48 | bracket → rack post flange |
| H40 | NdFeB N35/N52 disc magnet (`Ø5 × 1.2 mm`) | epoxy / CA glue | 2 | 48 | crossing stops on `M12` bracket at `(-42, +42)` (vertical) & `(-42, -42)` (horizontal), **same pole facing out** |

---

## 3. Body, tray, picker + leg hoods (×1 robot, `cad/build_option1_body.py`, `cad/build_option1_full.py`)

### Bought

| ID | Part | Spec | Qty | Used for |
|---|---|---|---|---|
| H50 | M4 × 30 socket cap | DIN 912 | 4 | R40 collar -> column front (through the column + P07-BODY plug, nut inside) |
| H13 | M4 × 35 socket cap (same as the pod column bolts) | DIN 912 | +4 | R40 collar wings, lower row (z 146) -> R41 / R42 |
| H52 | M4 × 40 socket cap | DIN 912 | 4 | R40 collar wings, upper row (z 210, through the rear strap) |
| H53 | M5 × 20 socket cap | DIN 912 | 2 | R41 boom -> E05 fixed end |
| H54 | M4 × 16 socket cap | DIN 912 | 2 | R45 wishbone -> E05 live end |
| H55 | M4 × 14 socket cap | DIN 912 | 4 | R45 wishbone -> R44 tray (captive nuts in the tray) |
| H25 | M4 hex nut | DIN 934 | +16 | collar (4) + wings (8) + tray (4) |
| H26 | M4 EPDM washer | 9 × 1.2 | +4 | collar column bolts |
| H12 | M4 washer | DIN 125 | +4 | collar column bolts |
| H56 | M3 × 14 socket cap | DIN 912 | 4 | leg hoods P10-UP / P10-LO -> P04 cheeks (2 per hood; 3.3 mm hole drilled through each P04 cheek) |
| H22 | M3 hex nut | DIN 934 | +4 | hood bolts (outside the hood ear) |

### Printed (PETG)

| ID | Part | Notes |
|---|---|---|
| R40 | Body column collar | 11 mm access holes over the lower pod's column bolts (z 152) |
| R41 | Tray boom | |
| R42 | Battery / controller box | |
| R43 | Battery box lid | |
| R44 | Printed tray 180 × 175 | basket rides centred between the fingers (y -210..-80) |
| R45 | Live wishbone | |
| P07 | Column anti-crush plugs: H2 (z 82..162), BODY (z 162.5..226), H1 (z 258..338) | 3 per column, holes for every bolt through the column |
| P10-UP / P10-LO | Leg hoods (protective shrouds) | 11 mm access holes over their pod's column bolts; held by H56 |

---

## 4. Electronics: REV O6 body board, sensors, cooling & safety (×1 robot, [`docs/hardware/electronics.md`](./hardware/electronics.md))

One body board (REV O6) does all the electronics; each leg has a passive leg hub that only fans out one 14-wire cable. Prices
are the shops' listed prices in December 2026: check stock before buying. The small parts soldered on the body board are in
section 4b.

| ID | Part | Spec | Qty | Used for | Where (listed price) |
|---|---|---|---|---|---|
| E03 | 49E linear analog Hall sensor IC (TO-92S, 4.0 × 3.0 × 1.5) | ratiometric linear Hall (`ic_a` + `ic_b`, `8.0 mm` apart in the `P08` head; `V_A − V_B = 0` centres the crossing). Power from 5 V, not 3.3 V (datasheet: 4.5-6 V); a 10 k / 20 k divider brings the output into the 3.3 V ADC range | 4 | 2 per swivel pod, crossing alignment | already bought ([tronic.lk IC0012 SS49E (Original)](https://tronic.lk/product/ss49e-linear-hall-effect-sensor-original), Rs 30) |
| E04 | A3144 digital Hall switch IC (TO-92S, 4.0 × 3.0 × 1.5) | unipolar digital switch, needs 4.5 V or more (power it from 5 V). The bare IC, not a module: it fits the `P09` PCB. Output uses the REV O6 MCP23017 internal pull-up. For bench tests only, the [Alphatronic 4-pin module UR08](https://alphatronic.lk/product/a3144-hall-effect-sensor-module-4-pin/) (Rs 280, 30 × 14 mm, with LED) is easier to plug in | 4 | 2 per swivel pod: `0°` & `90°` end-stops on `P09` under `P04` | [tronic.lk IC0198](https://tronic.lk/product/a3144-hall-effect-sensor) (Rs 30) |
| E05 | TAL220 bar load cell, 5 kg | 80 × 12.7 × 12.7, M5 (fixed end) / M4 (live end) holes. Wires: red E+, black E−, green A+, white A− | 1 | tray weighing: boom -> load cell -> live wishbone -> tray | already bought ([Alphatronic](https://alphatronic.lk/product/bar-type-load-cell-1kg-5kg-10kg-20kg/), Rs 450) |
| E10 | ESP32-C3 SuperMini | USB-C, ESP-NOW | 1 | laptop USB radio dongle | Alphatronic (Rs 840) |
| E16 | NEMA 17 stepper motor (`17HS4401`) | `41.8 × 41.8 × 40.3 mm` (`63.0 mm` w/ shaft, `49.0 mm` w/ JST-PH), `Ø5 mm` D-shaft, `4 × M3` on `31 mm` | 1 | forklift T8 lead-screw drive (in `R46B`) | already bought |
| H61 | JST-XH 4-pin plug + socket pair, plug pre-wired with 100 mm leads | 2.5 mm pitch, PCB-mount socket | 11 | body board J4, J5, J12 (3) · leg hubs J2, J3, J4 (2 × 3) · P08 heads (2 × 1) | [tronic.lk TA0935](https://tronic.lk/product/short-4-way-pcb-mount-wire-clip-with-socket-xh-4px-100m) (Rs 20 each; out of stock on 2026-12-21) |
| H72 | JST-XH 14-pin socket + plug for the leg umbilical: socket B14B-XH-A(LF)(SN), plug housing XHP-14 + crimped leads | 2.5 mm pitch, 3 A per pin | 4 sockets + 4 plugs | body board J8 / J9 <-> leg hub J1 (one 14-wire cable per leg; pins in docs/hardware/electronics.md) | LCSC / local (14-pin pre-wired leads or XHP-14 crimps) |
| H73 | **Body board REV O6**: 5 bare PCBs + top solder-paste stencil | 2-layer, 99 × 96 mm, 1.6 mm, `sim/build/pcb/jlc_order_REV_O6/` | 1 order | the whole body electronics: ESP32-WROOM-32E, 2× DRV8871, TMC2209, HX711, PCA9685, MCP23017 and the 6 / 5 / 3.3 V supplies. Its parts: section 4b | already bought (JLCPCB, ordered and paid 2026-12-24, USD 18.18) |
| H74 | **Home-etched on H70**: Leg hub PCB (1-layer REV D, `B.Cu`, 0 wire links) | 54 × 35 mm single-sided FR-4, `pixi run pcb-leg-hub` `toner_B.Cu.pdf`; hand-soldered THT connectors + 1000 µF | 0 | one passive hub per leg (`pcb/leg_hub`, etched at home on H70) | home-etched on H70 copper-clad |
| H63 | 8 A CC / CV adjustable buck module, 300 W | 7-32 V in, 0.8-28 V out, 0.2-8 A current limit (CC trimmer), 65 × 47 × 22 mm, 20 mA no-load | 1 | 4S battery charger at the dock: CV 16.4 V (4.1 V a cell), CC 2.0 A, fed from a 24 V adapter | already bought ([tronic.lk MD0557](https://tronic.lk/product/8a-300w-dc-to-dc-step-down-buck-adjustable-constant-vol), Rs 850) |
| H64 | 20 A CC / CV adjustable buck module, 300 W | 6-40 V in (10-40 V suggested), 1.2-36 V out, 15 A suggested / 20 A max, current limit (CC trimmer) | 1 (tool) | bench supply for bring-up: robot on 15.0 V with current limit 0.3 A for first REV O6 power-up | already bought ([tronic.lk MD0683](https://tronic.lk/product/20a-300w-dc-to-dc-step-down-buck-adjustable-constant-vo), Rs 1,350) |
| H65 | Electrolytic capacitor 1000 µF, 16 V | radial, THT | 2 | on each `leg_hub` PCB across 6 V servo rail: absorbs servo start-up spikes | [tronic.lk CA0124](https://tronic.lk/product/1000uf-16v-electrolytic-capacitor-tht) (Rs 15) |
| H67 | Ceramic capacitor 100 nF (104), 50 V | through-hole | 6 | on the sensor PCBs: 2 per P08 board + 1 per P09 board (6 total) | tronic.lk / Pettah |
| H68 | M2 × 6 pan head screw, **brass or nylon** (non-magnetic: it sits between the 49E Hall ICs, over the crossing magnet) | thread-forming into PETG (1.6 mm pilot) | 2 (1 per P08 sensor PCB) | P08 sensor PCB -> P08 tip | Pettah (brass), tronic.lk (nylon M2 kits) |
| H69 | Double-sided foam tape (3M VHB-type), 1 mm, or 5-min epoxy | | 1 roll | P09 sensor PCB -> P04 underside (where the printed P09 bridge sat) | hardware / stationery shops |
| H70 | Single-sided copper-clad board (FR-4, 1.6 mm, 35 µm) | toner transfer + ferric chloride | 2 × 100 × 150 mm | 2× 1-layer `leg_hub` REV D + 2× `p08_board` + 2× `p09_board` | tronic.lk / Pettah |
| H71 | Screw terminal block, 3.5 mm pitch (KF350 / PT 1,5-3.5 type), horizontal entry | PCB mount, wire up to 1.5 mm² (16 AWG) | 3 × 2-pin | body board J1 VBAT IN, leg hub J6 motor (×2) | tronic.lk / Pettah |
| H75 | 5015 24 V radial blower fan + 0.5 A inline fuse | 50 × 50 × 15 mm centrifugal blower (~0.08 A on 4S 14.8 V), M4 diagonal lugs | 1 | Zone A PCB cooling plenum (`-X` bracket blowing across heatsinks) | local 3D-printer shop / Pettah |
| H76 | Extruded aluminium heatsinks + 1 mm silicone thermal pad | 3× `25 × 25 × 10 mm` (TMC2209, DRV8871 H1/H2) + 1× `40 × 40 × 11 mm` (XL4015/D2/L2) + electrically insulating 1 mm pad | 1 set | bonded under REV O6 bottom copper thermal vias inside 16 mm plenum | local electronics / Pettah |
| H77 | PTC resettable fuse, 1.1 A hold / 2.2 A trip, 16 V | radial/inline polymer PTC | 2 | one in each servo 6 V wire as hardware jam backup | local electronics / Pettah |
| H78 | Emergency-stop switch (≥ 10 A DC) + 10 A blade fuse + XT60 plug pair | latching red mushroom/toggle E-Stop in battery lead + polarised XT60 | 1 set | off-board battery safety disconnect & reverse-plug prevention | local electronics / Pettah |
| H79 | Pre-charge push button + 10 Ω 5 W wirewound resistor | momentary switch in series with 10 Ω 5 W across main switch | 1 set | soft-charges bulk caps so TMC2209 VBAT rises < 1 V/µs | local electronics / Pettah |
| E17 | PCA9685 16-channel PWM module (blue breakout) | its PCA9685PW chip (TSSOP-28) is moved onto the body board as `U_PCA` | 1 | servo signals | already bought (lk-tronics) |
| H80 | Pin header, 3-pin, 2.54 mm | straight, male | 2 | leg hub J5: servo plug | tronic.lk / Pettah |
| H81 | Solder paste, Sn63Pb37 (leaded), small syringe | melts at 183 °C; keep it in the fridge | 1 (tool) | for the stencil: all SMD parts of the body board at once | tronic.lk / Pettah / LCSC |
| H82 | Flux paste (no-clean) + desoldering braid |  | 1 set (tool) | fixing solder bridges on the fine-pitch chips | tronic.lk / Pettah |
| H83 | 18650 Li-ion cells, flat top, same type and age | 2.5 Ah or more, 10 A or more each | 8 | battery pack 4S2P in the R42 / B03 pod | local battery shop |
| H84 | 4S Li-ion BMS, balanced, 40 A | 16.8 V charge, with 5-pin balance lead | 1 | protects and balances the pack | tronic.lk / Pettah |
| H85 | Main power switch | 10 A DC or more | 1 | battery on / off, after the 10 A fuse | tronic.lk / Pettah |
| H86 | Micro switch with lever, KW4-3Z-3 type |  | 2 | fork limit switches HOME and REACH, to J12 | tronic.lk / Pettah |
| H87 | Push button, panel type, normally open |  | 1 | ENABLE start / stop button, J12 pins 4 and 1 | tronic.lk / Pettah |
| H88 | Stranded copper wire | AWG 22 for the servo, motor and umbilical power wires; AWG 26 for the sensors | 1 set | leg umbilicals (14 wires each), sensor and motor leads | Pettah |
| H89 | 24 V DC adapter, 2 A or more |  | 1 | feeds the H63 charger at the dock | tronic.lk / Pettah |
| H90 | USB-C data cable | must carry data, not only charging | 1 | flashing and wired diagnostics | any phone shop |

Battery: the pack is 4S (13.2 V empty, 16.8 V full). Its charger is H63.

Before buying H83 to H90, check what you already have: these were missing from the list until 2026-12-24.

---

## 4b. Body board parts to solder (LCSC cart)

Every SMD part of the REV O6 body board. "Buy" is the quantity in the LCSC cart: small parts are only sold in packs, and a few
spares help. Values that also work, sizes and ratings: the dashboard's **Datasheets** page, "If a part is missing". Cart file:
`sim/build/pcb/jlc_order_REV_O6/FINAL_LCSC_order_REV_O6.csv`. The PCA9685 is E17; the plugs are H61, H71 and H72.

| ID | Part | Type and size | On 1 board | Qty | Goes to | Where |
|---|---|---|---|---|---|---|
| H101 | ESP32-WROOM-32E module (N4) | ESP32-WROOM-32E-N4, 18 × 25.5 mm module | 1 | 1 | U_ESP | [LCSC C701341](https://www.lcsc.com/product-detail/C701341.html) |
| H102 | Stepper driver TMC2209-LA | TMC2209-LA-T, QFN-28 | 1 | 1 | U_TMC | [LCSC C2150710](https://www.lcsc.com/product-detail/C2150710.html) |
| H103 | I/O expander MCP23017 | MCP23017T-E/SS, SSOP-28 | 1 | 1 | U_MCP | [LCSC C558584](https://www.lcsc.com/product-detail/C558584.html) |
| H104 | Motor driver DRV8871 | DRV8871DDAR, HSOP-8 | 2 | 2 | U_M1, U_M2 | [LCSC C75864](https://www.lcsc.com/product-detail/C75864.html) |
| H105 | 6 V converter XL4015E1 | XL4015E1, TO-263-5 | 1 | 1 | U_6V | [LCSC C51661](https://www.lcsc.com/product-detail/C51661.html) |
| H106 | Power inductor 22 µH 4.7 A | CDRH127/LDNP-220MC, 12 × 12 mm | 2 | 2 | L2, L1 | [LCSC C167262](https://www.lcsc.com/product-detail/C167262.html) |
| H107 | USB to serial chip CH340C | CH340C, SO-16 | 1 | 1 | U_USB | [LCSC C84681](https://www.lcsc.com/product-detail/C84681.html) |
| H108 | Load-cell amplifier HX711 | HX711, SO-16 | 1 | 1 | U_HX | [LCSC C6705483](https://www.lcsc.com/product-detail/C6705483.html) |
| H109 | 5 V converter TPS54302 | TPS54302DDCR, SOT-23-6 | 1 | 5 | U_5V | [LCSC C311983](https://www.lcsc.com/product-detail/C311983.html) |
| H110 | USB-C socket, 16-pin | TYPE-C-31-M-12, HRO TYPE-C-31-M-12 | 1 | 5 | J_USB | [LCSC C165948](https://www.lcsc.com/product-detail/C165948.html) |
| H111 | P-channel MOSFET AO4407A | AO4407A, SOIC-8 | 1 | 5 | Q_REV | [LCSC C2841482](https://www.lcsc.com/product-detail/C2841482.html) |
| H112 | 3.3 V regulator AP2112K-3.3 | AP2112K-3.3TRG1, SOT-23-5 | 1 | 5 | U_LDO | [LCSC C23380830](https://www.lcsc.com/product-detail/C23380830.html) |
| H113 | Push button B3U-1000P | HX-B3U-1000P-1.6N, 3 × 2.5 mm, 2 pads | 2 | 5 | SW_EN, SW_IO0 | [LCSC C49234121](https://www.lcsc.com/product-detail/C49234121.html) |
| H114 | Schottky diode SS54B, 5 A 40 V | SS54B, SMB | 3 | 10 | D_USB, D_5V, D2 | [LCSC C32513](https://www.lcsc.com/product-detail/C32513.html) |
| H115 | Zener diode BZT52C10, 10 V | BZT52C10-7-F, SOD-123 | 1 | 10 | D_ZREV | [LCSC C155227](https://www.lcsc.com/product-detail/C155227.html) |
| H116 | USB spark protection USBLC6-2SC6 | USBLC6-2SC6, SOT-23-6 | 1 | 10 | U_ESD | [LCSC C2827654](https://www.lcsc.com/product-detail/C2827654.html) |
| H117 | Surge clamp SMBJ18A | SMBJ18A, SMB | 1 | 10 | D_TVS | [LCSC C353379](https://www.lcsc.com/product-detail/C353379.html) |
| H118 | Clamp diodes BAT54S | BAT54S,215, SOT-23 | 4 | 20 | D_E1, D_E2, D_E3, D_E4 | [LCSC C47546](https://www.lcsc.com/product-detail/C47546.html) |
| H119 | NPN transistor MMBT3904 | MMBT3904-E, SOT-23 | 2 | 50 | Q1, Q2 | [LCSC C41371422](https://www.lcsc.com/product-detail/C41371422.html) |
| H120 | Green LED | TZ-P2-0805GTCS2-0.8T, 0805 | 2 | 100 | D_PWR, D_STAT | [LCSC C688883](https://www.lcsc.com/product-detail/C688883.html) |
| H121 | Ceramic capacitor 22 µF 25 V X5R | TCC1206X5R226M250HT, 1206 | 7 | 10 | C_LDO2, C_6IN1, C_6IN2, C_6OUT2, C_5OUT1, C_5OUT2, C_6IN4 | [LCSC C380359](https://www.lcsc.com/product-detail/C380359.html) |
| H122 | Electrolytic capacitor 220 µF 35 V | RVT1V221M0810, 8 × 10 mm SMD | 4 | 10 | C_VBAT, C_6OUT1, C_MOT, C1 | [LCSC C3340](https://www.lcsc.com/product-detail/C3340.html) |
| H123 | Ceramic capacitor 4.7 µF 25 V X5R | CC0805KKX5R8BB475, 0805 | 1 | 10 | C_5VO | [LCSC C132173](https://www.lcsc.com/product-detail/C132173.html) |
| H124 | Ceramic capacitor 10 µF 25 V X5R | CL21A106KAYNNNE, 0805 | 4 | 20 | C_ESP1, C_LDO1, C_5IN1, CF1 | [LCSC C15850](https://www.lcsc.com/product-detail/C15850.html) |
| H125 | Ceramic capacitor 22 nF 50 V X7R | C0805C223J5RACAUTO, 0805 | 2 | 10 | C_CP, C_6FF | [LCSC C129651](https://www.lcsc.com/product-detail/C129651.html) |
| H126 | Ceramic capacitor 1 µF 50 V X7R | CL21B105KBFNNNE, 0805 | 2 | 10 | C_EN, C_6VC | [LCSC C28323](https://www.lcsc.com/product-detail/C28323.html) |
| H127 | Ceramic capacitor 100 nF 50 V X7R | CL21B104KBCNNNC, 0805 | 25 | 40 | C_ESP2, C_USB, C_LDO3, C_6IN3, C_6OUT3, C_5IN2 and 19 more | [LCSC C1711](https://www.lcsc.com/product-detail/C1711.html) |
| H128 | Ceramic capacitor 75 pF 50 V C0G | TCC0805COG750J500BT, 0805 | 1 | 10 | C_5FF | [LCSC C5375865](https://www.lcsc.com/product-detail/C5375865.html) |
| H129 | Sense resistor 0.11 Ω 0.5 W | RL1206FR-7W0R11L, 1206 | 2 | 20 | R_SA, R_SB | [LCSC C859923](https://www.lcsc.com/product-detail/C859923.html) |
| H130 | Resistor 20 kΩ 1 % | 0805W8F2002T5E, 0805 | 10 | 100 | R_5VL1, R4, R6, R8, R10, R12 and 4 more | [LCSC C4328](https://www.lcsc.com/product-detail/C4328.html) |
| H131 | Resistor 39 kΩ 1 % | 0805W8F3902T5E, 0805 | 2 | 100 | R_6VH, R_5VL2 | [LCSC C25826](https://www.lcsc.com/product-detail/C25826.html) |
| H132 | Resistor 5.1 kΩ 1 % | 0805W8F5101T5E, 0805 | 2 | 100 | R_CC1, R_CC2 | [LCSC C27834](https://www.lcsc.com/product-detail/C27834.html) |
| H133 | Resistor 24 kΩ 1 % | GR0805F24KT5G00, 0805 | 2 | 100 | R_IL1, R_IL2 | [LCSC C49653174](https://www.lcsc.com/product-detail/C49653174.html) |
| H134 | Resistor 10 kΩ 1 % | SCR0805F10K, 0805 | 17 | 100 | R_Q1, R_Q2, R_EN, R_IO0, R_IO5, R_6VL and 11 more | [LCSC C3016734](https://www.lcsc.com/product-detail/C3016734.html) |
| H135 | Resistor 100 kΩ 1 % | SCR0805F100K, 0805 | 3 | 100 | R_GREV, R_5VH, R3 | [LCSC C3016807](https://www.lcsc.com/product-detail/C3016807.html) |
| H136 | Resistor 1 kΩ 1 % | FRC0805F1001TS, 0805 | 1 | 100 | R1 | [LCSC C2907232](https://www.lcsc.com/product-detail/C2907232.html) |
| H137 | Resistor 2.2 kΩ 1 % | FRC0805F2201TS, 0805 | 7 | 100 | R_E1, R_E2, R_E3, R_E4, R13, R14, R_PD15 | [LCSC C2907234](https://www.lcsc.com/product-detail/C2907234.html) |
| H138 | Resistor 100 Ω 1 % | SCR0805F100R, 0805 | 2 | 100 | R_LN, R_LP | [LCSC C3016626](https://www.lcsc.com/product-detail/C3016626.html) |
| H139 | Resistor 220 Ω 1 % | SCR0805F220R, 0805 | 5 | 100 | R_LED, R_STAT, R_BZ, R_P1, R_P2 | [LCSC C3016631](https://www.lcsc.com/product-detail/C3016631.html) |
| H140 | Resistor 10 Ω 1 % | SCR0805F10R, 0805 | 1 | 100 | RF1 | [LCSC C3016584](https://www.lcsc.com/product-detail/C3016584.html) |

---

## 5. Totals to buy (pods + crossings + body + electronics)

> **Objects Compartment (2-Stage Forklift):** See [`docs/OBJECTS_COMPARTMENT_FORKLIFT_BOM.md`](./OBJECTS_COMPARTMENT_FORKLIFT_BOM.md) for the exact `N20` leadscrew, `8 mm` Tronic.lk (`MT0092`) smooth shafts, `F683ZZ` / `684ZZ` bearings, `GT2` belt, printed STLs, and skipped rails/brackets list.

| Item | Qty |
|---|---|
| 608ZZ bearings (H04) | 4 + 48 = **52** |
| 623ZZ bearings (H24) | **2** |
| 8 mm bright steel rod (M01) | 2 × 69 mm (one 300 mm length is plenty) |
| 12 × 8.2 steel tube (M02–M04, M13–M15) | 2 × (12 + 4.5 + 1.5) + 24 × (3.5 + 7.95 + 2) ≈ 340 mm + cutting waste: buy **500 mm** |
| 10 × 5.2 steel tube (M16) | 24 × 20 mm: buy **600 mm** |
| M3 screws | H16 8 · H17 12 · H18 8 · H19 10 · H20 12 · H21 6 · H56 4 |
| M3 nuts (H22) | 12 (`DIN 934`) |
| Hall sensors & magnets | E03 `4 × 49E` linear Hall · E04 `4 × A3144` digital Hall · H27 `2 × Ø3 × 1.8 mm` · H40 `48 × Ø5 × 1.2 mm` |
| M4 screws | H10 4 · H13 12 (`M4×35`) · H36 96 · H50 4 · H52 4 · H54 2 · H55 4 |
| M4 nuts (H25) | 24 (`DIN 934`) |
| M4 washers | H11 2 · H12 14 · H26 12 (`EPDM rubber`) |
| M5 screws (body) | H53 2 |
| Load cell | E05 TAL220 5 kg (its amplifier is on the body board) |
| Aluminium column box bar | 1 × `40 × 25 × 2.0 mm × 276 mm` (z 74..350: the lower pod is mirrored, so the column starts above it) + 3× `P07` PETG anti-crush plugs |
| M5 screws | H14 8 · H34 48 · H37 24 · H39 48 |
| M5 nyloc (H15) | 8 |
| M5 washers | H38 24 · H39 48 |
| M5 T-nuts (H35) | 72 |
| M8 × 40 bolts (H30) / nyloc (H31) / washers (H32) / disc springs (H33) | 24 each |
| Body electronics | H73 5 bare REV O6 PCBs + stencil (ordered) · H101-H140 parts from LCSC (section 4b) · E17 PCA9685 (owned) · E10 ESP32-C3 dongle · H81 solder paste · H82 flux |
| Battery & charging | H83 8× 18650 · H84 4S BMS · H85 main switch · H63 charger (owned) + H89 24 V adapter |
| Switches & wiring | H86 2× fork limit switch · H87 ENABLE button · H88 wire · H61 11× 4-pin XH · H80 2× 3-pin header · H90 USB-C cable |
| Home-etched PCBs | H70 2× `100 × 150 mm` single-sided FR-4 (2× `leg_hub` REV D, 2× `p08_board`, 2× `p09_board`) · H65 2× `1000 µF` · H67 6× `100 nF` · H71 3× 2-pin 3.5 mm screw terminals · H72 14-pin JST-XH umbilicals |
| Cooling & safety | H75 5015 24 V blower + 0.5 A fuse · H76 4× heatsinks + 1 mm pad · H77 2× PTC fuses · H78 E-Stop + 10 A fuse + XT60 · H79 pre-charge button + 10 Ω 5 W |

Buy roughly 10 % extra of every screw, nut and washer: small screws get lost.
