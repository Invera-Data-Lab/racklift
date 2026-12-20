// sim::hmi - immediate-mode widgets for an industrial operator panel (raylib), in the spirit of ISA-101
// "high-performance HMI": neutral greys, colour only for state (green run, amber warning, red alarm, blue selection),
// readouts as label + value + unit, grouped sections.
//
//   hmi::Ui ui{fonts};
//   ui.section(r, "DRIVE");                         ui.readout(r, "X", "358.1", "mm");
//   ui.lamp(center, hmi::RUN_C, lit);               ui.bar(r, force, max, {rated, stall});
//   if (ui.button(r, "START AUTO", hmi::Kind::Go)) ...
//   int i = ui.segmented(r, {"1", "2", "3", "4"}, selected);   // -1 if nothing clicked
//   if (ui.toggle(r, "GRID + RULERS", on)) on = !on;
//   if (ui.alarm(r, message)) reset();               // returns true when RESET is pressed
#pragma once
#include <initializer_list>
#include <string>
#include <vector>

#include <raylib.h>

namespace rl::sim::hmi {

struct Fonts { Font sans{}, bold{}, mono{}; };

// palette (ISA-101 style: grey everywhere, colour means something)
inline constexpr Color BG{24, 28, 34, 245}, SECTION{31, 36, 43, 255}, TILE{20, 24, 29, 255}, EDGE{55, 62, 72, 255};
inline constexpr Color TEXT{218, 222, 228, 255}, MUTED{132, 141, 153, 255}, DIM{86, 94, 106, 255};
inline constexpr Color RUN_C{52, 168, 83, 255}, WARN_C{232, 163, 23, 255}, ALARM_C{217, 48, 37, 255}, SELECT_C{66, 133, 244, 255};

enum class Kind { Normal, Go, Stop, Select };

struct Ui {
    Fonts f;

    void panel(Rectangle r) const;
    float section(Rectangle r, const char* title) const;              // draws the header strip; returns the body top y
    void label(const char* s, float x, float y, float size = 12, Color c = MUTED) const;
    void value(const char* s, float x, float y, float size = 15, Color c = TEXT) const;
    void lamp(Vector2 c, float r, Color on, bool lit) const;
    void readout(Rectangle r, const char* name, const char* val, const char* unit, Color vc = TEXT) const;
    void bar(Rectangle r, double v, double max, std::initializer_list<std::pair<double, const char*>> marks, Color fill) const;
    bool button(Rectangle r, const char* text, Kind k = Kind::Normal, bool enabled = true) const;
    int segmented(Rectangle r, std::initializer_list<const char*> items, int selected) const;
    bool toggle(Rectangle r, const char* text, bool on) const;
    bool alarm(Rectangle r, const std::string& message) const;
    int tabs(Rectangle r, std::initializer_list<const char*> items, int selected) const;   // returns the clicked tab or -1
    float text_width(const Font& font, const char* s, float size) const;
};

}  // namespace rl::sim::hmi
