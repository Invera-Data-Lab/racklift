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

    try:                                                     # hottest estimate of each limited part, from the heat map
        th = json.load(open(os.path.join(BOARD, "thermal.json"), encoding="utf-8"))
        for l in notes["limits"]:
            rs = [r for r in th["parts"] if limit_for(notes, r, parts.get(r, "")) is l]
            l["temps"] = {s["id"]: max((s["cool"]["none"]["part_temps"][r][-1], r) for r in rs) for s in th["scenarios"]} if rs else {}
        notes["scenarios"] = [{"id": s["id"], "label": s["label"]} for s in th["scenarios"]]
    except (OSError, KeyError) as e:
        print("no heat map temperatures:", e)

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
    notes["parts"] = parts; notes["rev"] = board.get("rev", "")
    notes["checked"] = {"quotes": len([1 for _, q in quotes if "fig" not in q]), "figures": len([1 for _, q in quotes if "label" in q and isinstance(q.get("fig"), bool)]),
                        "parts": len(parts), "problems": len(bad)}
    json.dump(notes, open(os.path.join(OUT, "index.json"), "w", encoding="utf-8"), ensure_ascii=False)
    for b in bad:
        print("PROBLEM", b)
    print(f"datasheets: {len(docs)} documents, {len(quotes)} quotes on {len(keys)} pages, {len(seen)} of {len(parts)} board parts explained, {len(bad)} problems")
    return 1 if bad else 0


def limit_for(notes, ref, value):
    """the temperature-limit entry of a board part: first entry whose prefix (and value, if given) matches"""
    for l in notes["limits"]:
        if any(re.match(p + (r"$" if p[-1].isdigit() else r""), ref) for p in l["match"]) and (not l.get("values") or any(v in value for v in l["values"])):
            return l
    return None


if __name__ == "__main__":
    sys.exit(main())
