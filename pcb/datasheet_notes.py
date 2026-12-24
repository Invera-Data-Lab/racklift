"""Datasheet page builder: checks every "why this part" note against the real PDFs and makes the highlighted pages.

What it is: reads docs/hardware/datasheet_notes.json (the documents, the reason for every part on the body board, the
temperature limits) and the PDFs in docs/datasheets/ (local only, git-ignored: they are the makers' documents), and
writes sim/build/datasheets/index.json + pages/<doc>-<page>.png for the dashboard's Datasheets page
(sim/view_datasheets.py).
How to use: `pixi run datasheets` | `--fetch` downloads missing PDFs | `--find <doc> "text"` prints the pages holding a text.
It fails (exit 1) when a quote is not on the page it names, a calculation does not give the stated value, a board part has
no reason, or a value in a note differs from the board (sim/build/pcb/body_board/summary.json).

A quote in the json is one of:
  {"doc", "page", "text": "words" | ["words", ...]}   exact words of the page (spaces and line breaks do not matter)
  {"doc", "page", "row": "SMBJ18A", "has": ["29.2"]}  the whole table line that holds "row"; it must also hold every "has"
  {"doc", "page", "fig": [x0,y0,x1,y1], "label"}      a drawing, as fractions of the page (checked by eye, not by text)
"swaps" (key = first ref of an item) says what may replace a part that is not in the shop: ease easy | close | exact, "ok"
ranges with their source (datasheet needs a quote "q"; calculated; standard; rule = general practice), need / try / avoid
texts. The board's own value must lie inside every range marked "value"; "ex" holds the formula behind a limit.
"electric" gives size, voltage, current and power of every part: the highest voltage of each net (so a capacitor's real
voltage and a resistor's real heat come from the board's own nets), capacitor ratings, case sizes, and hand-given rows for
chips, diodes and plugs ("ours" rating, "sees" on this board, "buy" at least). The build fails when a part sees more than
its rating. Temperatures come from "limits" and the heat map.
"charts" compare our part with the normal options: kind bar / range (bars with lo, hi or a formula "ex") or line (points
"pts" or a formula of x), "ours" marks our choice, refsx / refsy are limit lines. Every chart needs quotes "q" or a "web" source.
Pages without text (scans) are read with tesseract OCR and marked "ocr". Needs poppler (pdftotext, pdftoppm).
"""
import concurrent.futures as cf
import html, json, math, os, re, subprocess, sys, tempfile, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NOTES = os.path.join(ROOT, "docs", "hardware", "datasheet_notes.json")
PDFS = os.path.join(ROOT, "docs", "datasheets")
OUT = os.path.join(ROOT, "sim", "build", "datasheets")
BOARD = os.path.join(ROOT, "sim", "build", "pcb", "body_board")
DPI = 110
NOT_PARTS = re.compile(r"^(FID|H)\d+$")          # fiducials and mounting holes


def norm(s):
    s = html.unescape(s).lower()
    for a, b in (("μ", "u"), ("µ", "u"), ("–", "-"), ("—", "-"), ("−", "-"), ("ω", "ohm"), ("ω", "ohm"), ("’", "'"), ("℃", "°c"), ("～", "~")):
        s = s.replace(a, b)
    return re.sub(r"\s+", "", s)


def page_words(doc, page):
    """page words, kept in sim/build/datasheets/words/ until the PDF changes (OCR and big PDFs are slow)"""
    f = os.path.join(OUT, "words", f"{doc}-{page}.json"); t = os.path.getmtime(os.path.join(PDFS, doc + ".pdf"))
    try:
        c = json.load(open(f, encoding="utf-8"))
        if c["t"] == t:
            return c["w"], c["ocr"]
    except (OSError, ValueError, KeyError):
        pass
    w, ocr = read_words(doc, page)
    os.makedirs(os.path.dirname(f), exist_ok=True)
    json.dump({"t": t, "w": w, "ocr": ocr}, open(f, "w", encoding="utf-8"))
    return w, ocr


def read_words(doc, page):
    """[(text, x0, y0, x1, y1 as page fractions)], was it OCR"""
    pdf = os.path.join(PDFS, doc + ".pdf")
    x = subprocess.run(["pdftotext", "-bbox", "-f", str(page), "-l", str(page), pdf, "-"], capture_output=True, text=True).stdout
    m = re.search(r'<page width="([\d.]+)" height="([\d.]+)"', x)
    if not m:
        raise ValueError(f"{doc} has no page {page}")
    W, H = float(m.group(1)), float(m.group(2))
    ws = [(html.unescape(t), float(a) / W, float(b) / H, float(c) / W, float(d) / H) for a, b, c, d, t in
          re.findall(r'<word xMin="([-\d.]+)" yMin="([-\d.]+)" xMax="([-\d.]+)" yMax="([-\d.]+)">(.*?)</word>', x)]
    if len(ws) >= 5:
        return ws, False
    with tempfile.TemporaryDirectory() as t:
        subprocess.run(["pdftoppm", "-r", "200", "-f", str(page), "-l", str(page), "-png", "-singlefile", pdf, t + "/p"], capture_output=True)
        r = subprocess.run(["tesseract", t + "/p.png", "-", "--psm", "11", "tsv"], capture_output=True, text=True,
                           env={**os.environ, "OMP_THREAD_LIMIT": "1"}).stdout.splitlines()
    rows = [l.split("\t") for l in r[1:]]
    if not rows:
        return [], True
    W, H = int(rows[0][8]), int(rows[0][9])
    return [(c[11], int(c[6]) / W, int(c[7]) / H, (int(c[6]) + int(c[8])) / W, (int(c[7]) + int(c[9])) / H)
            for c in rows if len(c) > 11 and c[11].strip()], True


def lines(boxes):
    """join word boxes that sit on one line"""
    out = []
    for b in boxes:
        if out and abs(out[-1][1] - b[1]) < .006 and -.02 < b[0] - out[-1][2] < .05:
            o = out[-1]
            out[-1] = [o[0], min(o[1], b[1]), max(o[2], b[2]), max(o[3], b[3])]
        else:
            out.append(list(b))
    return [[round(v, 4) for v in b] for b in out]


def find(words, text):
    """boxes of the words that hold `text`, or None"""
    big, owner = "", []
    for i, w in enumerate(words):
        n = norm(w[0]); big += n; owner += [i] * len(n)
    n = norm(text); k = big.find(n)
    if k < 0 or not n:
        return None
    return [words[i][1:] for i in sorted(set(owner[k:k + len(n)]))]


def resolve(q, words):
    if "fig" in q:
        return {"boxes": [q["fig"]], "show": q["label"], "fig": True}
    if "row" in q:
        for w in words:                                      # the first line that holds the anchor and every "has"
            if norm(q["row"]) != norm(w[0]):
                continue
            mid = (w[2] + w[4]) / 2; lim = q.get("x", [0, 1])
            row = sorted((v for v in words if (v[2] < mid < v[4] or abs((v[2] + v[4]) / 2 - mid) < .005) and lim[0] <= v[1] <= lim[1]), key=lambda v: v[1])
            txt = " ".join(v[0] for v in row)
            if all(norm(h) in norm(txt) for h in q.get("has", [])):
                return {"boxes": [[round(v, 4) for v in (min(r[1] for r in row), min(r[2] for r in row), max(r[3] for r in row), max(r[4] for r in row))]],
                        "show": q.get("label") or txt}
        raise ValueError(f"no table line \"{q['row']}\" with {q.get('has')}")
    out = []
    for t in [q["text"]] if isinstance(q["text"], str) else q["text"]:
        b = find(words, t)
        if b is None:
            raise ValueError(f"\"{t}\" is not on the page")
        out += lines(b)
    return {"boxes": out, "show": q["text"] if isinstance(q["text"], str) else " … ".join(q["text"])}


def fetch(docs):
    os.makedirs(PDFS, exist_ok=True)
    for d in docs:
        f = os.path.join(PDFS, d["id"] + ".pdf")
        if os.path.isfile(f):
            continue
        try:
            b = urllib.request.urlopen(urllib.request.Request(d["url"], headers={"User-Agent": "Mozilla/5.0"}), timeout=40).read()
            if b[:4] != b"%PDF":
                raise ValueError("not a PDF")
            open(f, "wb").write(b); print("fetched", d["id"])
        except Exception as e:  # noqa: BLE001
            print(f"could not fetch {d['id']}: {e} - download it by hand from {d['url']}")


def main():
    notes = json.load(open(NOTES, encoding="utf-8"))
    docs = {d["id"]: d for d in notes["docs"]}
    if "--find" in sys.argv:
        i = sys.argv.index("--find"); doc, text = sys.argv[i + 1:i + 3]
        n = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", f"{PDFS}/{doc}.pdf"], capture_output=True, text=True).stdout).group(1))
        with cf.ThreadPoolExecutor(6) as ex:
            print([p for p, (w, _) in zip(range(1, n + 1), ex.map(lambda p: page_words(doc, p), range(1, n + 1))) if find(w, text)])
        return 0
    if "--fetch" in sys.argv:
        fetch(notes["docs"])
    bad = []
    for d in notes["docs"]:
        f = os.path.join(PDFS, d["id"] + ".pdf")
        if not os.path.isfile(f):
            bad.append(f"{d['id']}.pdf is missing (pixi run datasheets --fetch)"); continue
        info = subprocess.run(["pdfinfo", f], capture_output=True, text=True, errors="replace").stdout
        d["pages"] = int(re.search(r"Pages:\s+(\d+)", info).group(1)); d["mb"] = round(os.path.getsize(f) / 1e6, 1)
    if bad:
        print("\n".join(bad)); return 1

    items = [i for g in notes["groups"] for i in g["items"]]
    quotes = [(f"{'/'.join(i['refs'][:2])}", q) for i in items for q in i.get("quotes", [])] + [(l["name"], q) for l in notes["limits"] for q in l["quotes"]]
    for i in items:                                          # what may replace each part
        w = notes["swaps"].get(i["refs"][0])
        if not w:
            bad.append(f"{i['refs'][0]}: no replacement note"); continue
        i["swap"] = w; first = "/".join(i["refs"][:2])
        quotes += [(first, q) for q in w.get("q", [])] + [(first, o["q"]) for o in w["ok"] if "q" in o]
        bad += [f"{first}: range '{o['what']}' says datasheet but has no quote" for o in w["ok"] if o["from"] == "datasheet" and "q" not in o]
    bad += [f"swaps: {k} is not the first ref of an item" for k in notes["swaps"] if k not in {i["refs"][0] for i in items}]
    quotes += [("rules", q) for r in notes["swap_rules"] for q in r["quotes"]]
    el = notes["electric"]
    quotes += [(f"rating {k}", c["q"]) for k, c in el["caps"].items()] + [(f"rating {k}", r["q"]) for k, rs in el["chips"].items() for r in rs if "q" in r]
    for c in notes["charts"]:
        quotes += [("chart " + c["id"], q) for q in c.get("q", [])]
        bad += [f"chart {c['id']}: {r} is not on the board" for r in c["refs"] if not any(r in i["refs"] for i in items)]
        if not c.get("q") and not c.get("web"):
            bad.append(f"chart {c['id']}: no source")
        for b in c.get("bars", []):
            if "ex" in b:
                b["hi"] = round(eval(b["ex"], {"__builtins__": {}}, {}), 4)
            if not c["x"][0] <= b.get("lo", c["x"][0]) <= b["hi"] <= c["x"][1]:
                bad.append(f"chart {c['id']}: {b['name']} is outside the axis")
        for l in c.get("lines", []):
            if "ex" in l:
                a, z = c["x"]
                l["pts"] = [[round(a + (z - a) * k / 60, 4), round(eval(l["ex"], {"__builtins__": {}}, {"x": a + (z - a) * k / 60}), 4)] for k in range(61)]
            if any(not c["y"][0] <= p[1] <= c["y"][1] for p in l["pts"]):
                bad.append(f"chart {c['id']}: {l['name']} leaves the axis")
    keys = sorted({(q["doc"], q["page"]) for _, q in quotes})
    for doc, _ in keys:
        if doc not in docs:
            sys.exit(f"unknown document {doc}")
    with cf.ThreadPoolExecutor(6) as ex:
        words = dict(zip(keys, ex.map(lambda k: page_words(*k), keys)))
    for who, q in quotes:
        try:
            w, ocr = words[q["doc"], q["page"]]
            q.update(resolve(q, w))
            if ocr:
                q["ocr"] = True
        except ValueError as e:
            bad.append(f"{who}: {q['doc']} p{q['page']}: {e}")

    env = {"pi": math.pi, "sqrt": math.sqrt, "par": lambda a, b: a * b / (a + b)}
    for i in items:
        for c in i.get("calc", []):
            v = eval(c["expr"], {"__builtins__": {}}, env)   # our own json, not user input
            if abs(v - c["is"]) > max(abs(c["is"]) * .02, 1e-12):
                bad.append(f"{i['title']}: {c['what']} = {v:.4g}, the note says {c['is']}")

    board = json.load(open(os.path.join(BOARD, "summary.json"), encoding="utf-8"))
    parts = {p["ref"]: p["value"] for p in board["parts"] if not NOT_PARTS.match(p["ref"])}
    seen = {}
    for i in items:
        for r in i["refs"]:
            if r not in parts:
                bad.append(f"{r} is in the notes but not on the board")
            elif "value" in i and norm(i["value"]) not in norm(parts[r]):
                bad.append(f"{r}: the note says {i['value']}, the board {parts[r]}")
            if r in seen:
                bad.append(f"{r} is explained twice")
            seen[r] = 1
    bad += [f"{r} ({v}) has no reason yet" for r, v in sorted(parts.items()) if r not in seen]

    for i in items:
        for o in i.get("swap", {}).get("ok", []):
            lo, hi = o["min"], o["max"]
            for side, ex in o.get("ex", {}).items():
                v = eval(ex, {"__builtins__": {}}, env)
                if abs(v - o[side]) > abs(o[side]) * .05:
                    bad.append(f"{i['refs'][0]}: {o['what']} {side} {o[side]} but {ex} = {v:.3g}")
            for r in (o.get("refs") or i["refs"]) if o.get("value") else []:
                v = part_value(parts.get(r, ""))
                k = UNIT.get(o["unit"])
                if v is None or k is None or not (lo is None or v >= lo * k * .999) or not (hi is None or v <= hi * k * 1.001):
                    bad.append(f"{r}: board value {parts.get(r)} is outside {lo} to {hi} {o['unit']}")

    try:                                                     # hottest estimate of each limited part, from the heat map
        th = json.load(open(os.path.join(BOARD, "thermal.json"), encoding="utf-8"))
        for l in notes["limits"]:
            rs = [r for r in th["parts"] if limit_for(notes, r, parts.get(r, "")) is l]
            l["temps"] = {s["id"]: max((s["cool"]["none"]["part_temps"][r][-1], r) for r in rs) for s in th["scenarios"]} if rs else {}
        notes["scenarios"] = [{"id": s["id"], "label": s["label"]} for s in th["scenarios"]]
    except (OSError, KeyError) as e:
        print("no heat map temperatures:", e)

    ratings(notes, items, board, parts, bad)
    for i in items:                                          # the lines that prove the ratings, for the page
        if "swap" in i:
            i["swap"]["rq"] = [x["q"] for k in i["ratings"] for x in k["rows"] if "q" in x]
    pages = os.path.join(OUT, "pages"); os.makedirs(pages, exist_ok=True)
    want = {f"{d}-{p}.png" for d, p in keys}
    for f in os.listdir(pages):                              # this script's own old pages
        if f not in want:
            os.remove(os.path.join(pages, f))

    def render(k):
        out = f"{pages}/{k[0]}-{k[1]}"; pdf = f"{PDFS}/{k[0]}.pdf"
        if not os.path.isfile(out + ".png") or os.path.getmtime(out + ".png") < os.path.getmtime(pdf):
            subprocess.run(["pdftoppm", "-r", str(DPI), "-f", str(k[1]), "-l", str(k[1]), "-png", "-singlefile", pdf, out], capture_output=True)
        return os.path.isfile(out + ".png")
    with cf.ThreadPoolExecutor(6) as ex:
        bad += [f"{k[0]} p{k[1]}: could not draw the page" for k, ok in zip(keys, ex.map(render, keys)) if not ok]
    notes["cases"] = {p["ref"]: p["footprint"] for p in board["parts"] if p["ref"] in parts}
    del notes["swaps"], notes["electric"]
    notes["parts"] = parts; notes["rev"] = board.get("rev", "")
    notes["checked"] = {"quotes": len([1 for _, q in quotes if "fig" not in q]), "figures": len([1 for _, q in quotes if "label" in q and isinstance(q.get("fig"), bool)]),
                        "parts": len(parts), "problems": len(bad)}
    json.dump(notes, open(os.path.join(OUT, "index.json"), "w", encoding="utf-8"), ensure_ascii=False)
    for b in bad:
        print("PROBLEM", b)
    print(f"datasheets: {len(docs)} documents, {len(quotes)} quotes on {len(keys)} pages, {len(seen)} of {len(parts)} board parts explained, {len(bad)} problems")
    return 1 if bad else 0


V_GRADES, T_GRADES = (6.3, 10, 16, 25, 50), (70, 80, 85, 100, 105, 125, 150)


def ratings(notes, items, board, parts, bad):
    """item["ratings"]: one entry per kind of part (same value and case): size, voltage / current / power rows, temperature"""
    el = notes["electric"]; nets = el["nets"]
    P = {p["ref"]: p for p in board["parts"]}
    try:
        th = {s["id"]: s["cool"]["none"]["part_temps"] for s in json.load(open(os.path.join(BOARD, "thermal.json"), encoding="utf-8"))["scenarios"]}
    except (OSError, KeyError):
        th = {}
    volt = lambda n: nets.get(n, nets["*"])
    up = lambda grades, x: next((g for g in grades if g >= x), grades[-1])
    for i in items:
        kinds = {}
        for r in i["refs"]:
            if r in parts:
                same = json.dumps(el["chips"].get(r))
                kinds.setdefault((parts[r], P[r]["footprint"], same) if r not in el["power"] else (parts[r], P[r]["footprint"], str(el["power"][r])), []).append(r)
        i["ratings"] = []
        v_ok = next((o for o in i["swap"]["ok"] if o["what"] == "Voltage rating"), None) if "swap" in i else None
        for (value, case, _), refs in kinds.items():
            rows = [dict(x) for x in el["chips"].get(refs[0], [])]
            if refs[0][0] == "C":
                c = el["caps"].get(value.split()[0])
                if not c:
                    bad.append(f"{refs[0]}: no voltage rating for {value}"); continue
                sees = max(abs(volt(a) - volt(b)) for a, b in (list(P[r]["nets"].values())[:2] for r in refs))
                rows.append({"what": "Voltage", "ours": c["v"], "sees": round(sees, 1), "buy": max(up(V_GRADES, sees * 1.45), el["cap_buy"].get(refs[0], 0), v_ok["min"] if v_ok and len(kinds) == 1 else 0), "unit": "V", "q": c["q"]})
            elif refs[0][0] == "R":
                w = 0.5 if "0.5W" in value else 0.125
                ohm = part_value(value)
                p = el["power"].get(refs[0]) or [max(max(map(volt, P[r]["nets"].values())) ** 2 / ohm for r in refs), "worst case"]
                rows.append({"what": "Power", "ours": w, "sees": p[0], "buy": 0.25 if w == .5 else 0.125 if p[0] > .03 else 0.0625, "unit": "W", "note": p[1]})
                v = max(max(map(volt, P[r]["nets"].values())) for r in refs)
                rows.append({"what": "Voltage", "ours": 200 if "1206" in case else 150, "sees": round(v, 1), "unit": "V", "note": "any resistor is enough"})
            if not rows:
                bad.append(f"{refs[0]}: no voltage / current rows")
            for x in rows:
                if x.get("ours") is not None and x.get("sees") is not None and x["sees"] > x["ours"]:
                    bad.append(f"{refs[0]}: {x['what']} {x['sees']} {x['unit']} is over its rating {x['ours']}")
                if x.get("ours") is not None and x.get("buy") is not None and x["buy"] > x["ours"]:
                    bad.append(f"{refs[0]}: asks to buy {x['buy']} {x['unit']}, ours is only {x['ours']}")
            size = el["sizes"].get(case)
            if not size:
                bad.append(f"{refs[0]}: no size for {case}")
            t = {}
            l = limit_for(notes, refs[0], value)
            if l:
                t = {"ours": l["limit"]}
                if th:
                    n, m = (max(th[s][r][-1] for r in refs) for s in ("normal", "6v4a"))
                    t.update({"normal": round(n), "heavy": round(m), "buy": up(T_GRADES, max(n + 20, m))})
                if refs[0][0] == "C" and th:                     # ceramics are sold as X5R (85 C) or X7R (125 C)
                    if "220uF" in value:
                        t.update({"buy": 105, "type": "105 °C type"})
                    elif "pF" in value:
                        t["type"] = "C0G (NP0)"
                    else:
                        t["type"] = "X5R or X7R" if t["buy"] <= 85 else "X7R"
            i["ratings"].append({"refs": refs, "value": value, "size": size, "rows": rows, "temp": t})


UNIT = {"uF": 1e-6, "nF": 1e-9, "pF": 1e-12, "k": 1e3, "ohm": 1, "uH": 1e-6}


def part_value(text):
    """'22uF 25V' -> 2.2e-5, '0.11R 0.5W' -> 0.11, '24k' -> 24000"""
    m = re.match(r"([\d.]+)(u|n|p|k|R)", text)
    return float(m.group(1)) * {"u": 1e-6, "n": 1e-9, "p": 1e-12, "k": 1e3, "R": 1}[m.group(2)] if m else None


def limit_for(notes, ref, value):
    """the temperature-limit entry of a board part: first entry whose prefix (and value, if given) matches"""
    for l in notes["limits"]:
        if any(re.match(p + (r"$" if p[-1].isdigit() else r""), ref) for p in l["match"]) and (not l.get("values") or any(v in value for v in l["values"])):
            return l
    return None


if __name__ == "__main__":
    sys.exit(main())
