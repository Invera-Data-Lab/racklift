#include "sim/hmi.hpp"

#include <algorithm>
#include <cmath>

namespace rl::sim::hmi {

namespace {
bool hovered(Rectangle r) { return CheckCollisionPointRec(GetMousePosition(), r); }
bool clicked(Rectangle r) { return hovered(r) && IsMouseButtonPressed(MOUSE_BUTTON_LEFT); }
Color shade(Color c, float k) {
    return Color{(unsigned char)std::clamp(c.r * k, 0.f, 255.f), (unsigned char)std::clamp(c.g * k, 0.f, 255.f),
                 (unsigned char)std::clamp(c.b * k, 0.f, 255.f), c.a};
}
}  // namespace

int Ui::tabs(Rectangle r, std::initializer_list<const char*> items, int selected) const {
    const float w = r.width / float(items.size());
    int i = 0, hit = -1;
    DrawLineEx({r.x, r.y + r.height}, {r.x + r.width, r.y + r.height}, 1, EDGE);
    for (const char* it : items) {
        const Rectangle c{r.x + i * w, r.y, w - 2, r.height};
        const bool sel = i == selected, hov = hovered(c);
        DrawRectangleRec(c, sel ? SECTION : hov ? Color{36, 41, 48, 255} : TILE);
        if (sel) DrawRectangleRec({c.x, c.y, c.width, 3}, SELECT_C);                  // active tab marker
        DrawRectangleLinesEx(c, 1, EDGE);
        if (sel) DrawLineEx({c.x + 1, c.y + c.height}, {c.x + c.width - 1, c.y + c.height}, 2, SECTION);   // open into the body
        const float ts = 12, tw = text_width(f.bold, it, ts) + 1.2f * float(TextLength(it));
        DrawTextEx(f.bold, it, {c.x + (c.width - tw) / 2, c.y + (c.height - ts) / 2 + 1}, ts, 1.2f, sel ? TEXT : MUTED);
        if (clicked(c)) hit = i;
        ++i;
    }
    return hit;
}

float Ui::text_width(const Font& font, const char* s, float size) const { return MeasureTextEx(font, s, size, 0.0f).x; }

void Ui::label(const char* s, float x, float y, float size, Color c) const { DrawTextEx(f.sans, s, {x, y}, size, 0.6f, c); }
void Ui::value(const char* s, float x, float y, float size, Color c) const { DrawTextEx(f.mono, s, {x, y}, size, 0.0f, c); }

void Ui::panel(Rectangle r) const {
    DrawRectangleRec(r, BG);
    DrawRectangleLinesEx(r, 1, EDGE);
}

float Ui::section(Rectangle r, const char* title) const {
    DrawRectangleRec(r, SECTION);
    DrawRectangleLinesEx(r, 1, EDGE);
    DrawRectangleRec({r.x, r.y, 3, 20}, DIM);                                       // section marker
    DrawTextEx(f.bold, title, {r.x + 10, r.y + 4}, 12, 1.2f, MUTED);
    DrawLineEx({r.x + 1, r.y + 21}, {r.x + r.width - 1, r.y + 21}, 1, EDGE);
    return r.y + 28;
}

void Ui::lamp(Vector2 c, float r, Color on, bool lit) const {
    if (lit) {
        DrawCircleV(c, r + 3, Fade(on, 0.25f));                                     // glow
        DrawCircleV(c, r, on);
        DrawCircleV({c.x - r * 0.3f, c.y - r * 0.3f}, r * 0.35f, Fade(WHITE, 0.45f));   // highlight
    } else {
        DrawCircleV(c, r, shade(on, 0.28f));
    }
    DrawCircleLinesV(c, r, Color{10, 12, 15, 255});
}

void Ui::readout(Rectangle r, const char* name, const char* val, const char* unit, Color vc) const {
    DrawRectangleRec(r, TILE);
    DrawRectangleLinesEx(r, 1, EDGE);
    DrawTextEx(f.sans, name, {r.x + 7, r.y + 4}, 11, 0.8f, MUTED);
    const float us = 11, vs = 21;
    const float uw = unit && *unit ? text_width(f.sans, unit, us) + 4 : 0;
    const float vw = text_width(f.mono, val, vs);
    DrawTextEx(f.mono, val, {r.x + r.width - 7 - uw - vw, r.y + r.height - vs - 5}, vs, 0.0f, vc);
    if (uw > 0) DrawTextEx(f.sans, unit, {r.x + r.width - 7 - uw + 4, r.y + r.height - us - 7}, us, 0.0f, MUTED);
}

void Ui::bar(Rectangle r, double v, double max, std::initializer_list<std::pair<double, const char*>> marks, Color fill) const {
    DrawRectangleRec(r, TILE);
    DrawRectangleLinesEx(r, 1, EDGE);
    const float w = float(std::clamp(v / max, 0.0, 1.0)) * (r.width - 2);
    DrawRectangleRec({r.x + 1, r.y + 1, w, r.height - 2}, fill);
    for (const auto& [mv, name] : marks) {                                         // reference marks (rated, stall, ...)
        const float x = r.x + 1 + float(std::clamp(mv / max, 0.0, 1.0)) * (r.width - 2);
        DrawLineEx({x, r.y - 3}, {x, r.y + r.height + 3}, 2, TEXT);
        DrawTextEx(f.sans, name, {x - text_width(f.sans, name, 10) / 2, r.y + r.height + 4}, 10, 0.4f, MUTED);
    }
}

bool Ui::button(Rectangle r, const char* text, Kind k, bool enabled) const {
    const bool hov = enabled && hovered(r), down = hov && IsMouseButtonDown(MOUSE_BUTTON_LEFT);
    Color base = k == Kind::Go ? shade(RUN_C, 0.75f) : k == Kind::Stop ? shade(ALARM_C, 0.8f) : k == Kind::Select ? shade(SELECT_C, 0.7f)
                                                                                                          : Color{44, 50, 59, 255};
    if (!enabled) base = Color{36, 40, 47, 255};
    else if (down) base = shade(base, 0.8f);
    else if (hov) base = shade(base, 1.18f);
    DrawRectangleRec(r, base);
    DrawRectangleRec({r.x, r.y, r.width, 1}, Fade(WHITE, enabled ? 0.10f : 0.03f));   // top bevel
    DrawRectangleLinesEx(r, 1, Color{12, 14, 18, 255});
    const float ts = 13;
    const float tw = text_width(f.bold, text, ts) + 1.0f * float(TextLength(text));
    DrawTextEx(f.bold, text, {r.x + (r.width - tw) / 2, r.y + (r.height - ts) / 2}, ts, 1.0f, enabled ? TEXT : DIM);
    return enabled && clicked(r);
}

int Ui::segmented(Rectangle r, std::initializer_list<const char*> items, int selected) const {
    const int n = int(items.size());
    const float w = r.width / n;
    int i = 0, hit = -1;
    DrawRectangleRec(r, TILE);
    for (const char* it : items) {
        const Rectangle c{r.x + i * w, r.y, w, r.height};
        const bool sel = i == selected, hov = hovered(c);
        if (sel) DrawRectangleRec({c.x + 2, c.y + 2, c.width - 4, c.height - 4}, shade(SELECT_C, 0.7f));
        else if (hov) DrawRectangleRec({c.x + 2, c.y + 2, c.width - 4, c.height - 4}, Color{44, 50, 59, 255});
        const float ts = 13, tw = text_width(f.bold, it, ts);
        DrawTextEx(f.bold, it, {c.x + (c.width - tw) / 2, c.y + (c.height - ts) / 2}, ts, 0.0f, sel ? TEXT : MUTED);
        if (i > 0) DrawLineEx({c.x, c.y + 4}, {c.x, c.y + c.height - 4}, 1, EDGE);
        if (clicked(c)) hit = i;
        ++i;
    }
    DrawRectangleLinesEx(r, 1, EDGE);
    return hit;
}

bool Ui::toggle(Rectangle r, const char* text, bool on) const {
    const bool hov = hovered(r);
    DrawRectangleRec(r, hov ? Color{40, 46, 54, 255} : TILE);
    DrawRectangleLinesEx(r, 1, EDGE);
    lamp({r.x + 12, r.y + r.height / 2}, 4.5f, on ? RUN_C : DIM, on);              // indicator LED
    DrawTextEx(f.sans, text, {r.x + 24, r.y + (r.height - 12) / 2}, 12, 0.6f, on ? TEXT : MUTED);
    return clicked(r);
}

bool Ui::alarm(Rectangle r, const std::string& message) const {
    const bool blink = std::fmod(GetTime(), 1.0) < 0.55;
    DrawRectangleRec(r, blink ? shade(ALARM_C, 0.85f) : shade(ALARM_C, 0.55f));
    DrawRectangleLinesEx(r, 1, Color{12, 14, 18, 255});
    DrawTextEx(f.bold, "ALARM", {r.x + 10, r.y + 6}, 13, 1.5f, WHITE);
    std::string m = message;                                                        // fit the text on two lines
    const float maxw = r.width - 100;
    std::string l1 = m, l2;
    while (text_width(f.sans, l1.c_str(), 12) > maxw && l1.size() > 4) l1.pop_back();
    if (l1.size() < m.size()) {
        const size_t sp = l1.rfind(' ');
        if (sp != std::string::npos && sp > l1.size() / 2) l1.resize(sp);
        l2 = m.substr(l1.size());
        while (!l2.empty() && l2.front() == ' ') l2.erase(0, 1);
        while (text_width(f.sans, l2.c_str(), 12) > maxw && l2.size() > 4) { l2.pop_back(); }
    }
    DrawTextEx(f.sans, l1.c_str(), {r.x + 10, r.y + 24}, 12, 0.0f, WHITE);
    if (!l2.empty()) DrawTextEx(f.sans, l2.c_str(), {r.x + 10, r.y + 38}, 12, 0.0f, WHITE);
    return button({r.x + r.width - 82, r.y + (r.height - 28) / 2, 72, 28}, "RESET");
}

}  // namespace rl::sim::hmi
