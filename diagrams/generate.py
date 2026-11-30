"""Draw schematic diagrams (SVG) for every HDL chip in this repo.

Usage (from repo root):  python diagrams/generate.py
Output: diagrams/<project>/<Chip>.svg and diagrams/index.html
"""
from __future__ import annotations

import base64
import html
import pathlib
import re
from collections import defaultdict
from dataclasses import dataclass, field

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "diagrams"
PROJECTS = ["01-Boolean-Logic", "02-Boolean-Arithmetic", "03-Sequential-Logic"]

# ------------------------------------------------------------------ parsing


@dataclass
class Arg:
    pin: str
    pinsub: str  # e.g. "[0..7]" or ""
    sig: str
    sigsub: str


@dataclass
class Part:
    type: str
    args: list[Arg]
    count: int = 1  # >1 when collapsed group


@dataclass
class Chip:
    name: str
    ins: list[tuple[str, int]]
    outs: list[tuple[str, int]]
    parts: list[Part]
    project: str = ""


def strip_comments(s: str) -> str:
    s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    return re.sub(r"//[^\n]*", "", s)


def parse_pins(s: str) -> list[tuple[str, int]]:
    res = []
    for tok in s.split(","):
        tok = tok.strip()
        if not tok:
            continue
        m = re.match(r"(\w+)(?:\[(\d+)\])?", tok)
        res.append((m.group(1), int(m.group(2) or 1)))
    return res


ARG_RE = re.compile(r"(\w+)\s*(\[[^\]]*\])?\s*=\s*(\w+)\s*(\[[^\]]*\])?")


def parse_hdl(text: str) -> Chip:
    t = strip_comments(text)
    name = re.search(r"CHIP\s+(\w+)", t).group(1)
    ins = parse_pins(re.search(r"\bIN\b(.*?);", t, re.S).group(1))
    outs = parse_pins(re.search(r"\bOUT\b(.*?);", t, re.S).group(1))
    body = t.split("PARTS:", 1)[1]
    parts = []
    for m in re.finditer(r"(\w+)\s*\((.*?)\)\s*;", body, re.S):
        args = [Arg(a.group(1), a.group(2) or "", a.group(3), a.group(4) or "") for a in ARG_RE.finditer(m.group(2))]
        parts.append(Part(m.group(1), args))
    return Chip(name, ins, outs, parts)


def sub_width(sub: str) -> int:
    m = re.match(r"\[(\d+)(?:\.\.(\d+))?\]", sub)
    if not m:
        return 0
    return 1 if m.group(2) is None else int(m.group(2)) - int(m.group(1)) + 1


# ------------------------------------------------------------------ grouping


def pattern(p: Part) -> str:
    return p.type + "|" + ",".join(
        re.sub(r"\d+", "N", f"{a.pin}{a.pinsub}={a.sig}{a.sigsub}") for a in p.args
    )


def collapse(parts: list[Part], threshold=12) -> list[Part]:
    out: list[Part] = []
    i = 0
    while i < len(parts):
        j = i
        while j + 1 < len(parts) and pattern(parts[j + 1]) == pattern(parts[i]):
            j += 1
        n = j - i + 1
        if n >= threshold:
            args = [a for p in parts[i : j + 1] for a in p.args]
            out.append(Part(parts[i].type, args, n))
        else:
            out.extend(parts[i : j + 1])
        i = j + 1
    return out


# ------------------------------------------------------------------ graph


@dataclass
class Node:
    id: str
    kind: str  # in | out | part | dummy
    label: str
    ins: list[str] = field(default_factory=list)
    outs: list[str] = field(default_factory=list)
    width: int = 1  # bus width (io nodes)
    count: int = 1
    col: int = 0
    x: float = 0
    y: float = 0
    w: float = 0
    h: float = 0
    consts: dict = field(default_factory=dict)  # pin -> text


@dataclass
class Edge:
    src: str
    spin: str
    dst: str
    dpin: str
    label: str  # sink-side label
    width: int
    srclabel: str = ""
    back: bool = False


def build(chip: Chip, sigs: dict[str, tuple[list, list]]):
    nodes: dict[str, Node] = {}
    for n, w in chip.ins:
        nodes[f"in:{n}"] = Node(f"in:{n}", "in", n, outs=["o"], width=w)
    in_w = dict(chip.ins)
    out_w = dict(chip.outs)
    parts = collapse(chip.parts)
    drivers: dict[str, tuple[str, str, int]] = {}  # wire -> (node, pin, width)
    sinks: list[tuple[str, str, str, str, int]] = []  # (wire, node, pin, label, width)
    out_edges: list[Edge] = []
    for idx, p in enumerate(parts):
        pins_in, pins_out = sigs[p.type]
        pin_w = dict(pins_in + pins_out)
        nid = f"p{idx}"
        nd = Node(nid, "part", p.type, ins=[n for n, _ in pins_in], outs=[n for n, _ in pins_out], count=p.count)
        nodes[nid] = nd
        const_bits: dict[str, dict[int, str]] = defaultdict(dict)
        for a in p.args:
            w = sub_width(a.pinsub) or sub_width(a.sigsub) or pin_w.get(a.pin, 1)
            if a.sig in ("true", "false"):
                rng = re.match(r"\[(\d+)(?:\.\.(\d+))?\]", a.pinsub)
                if rng and p.count == 1:
                    lo, hi = int(rng.group(1)), int(rng.group(2) or rng.group(1))
                    for k in range(lo, hi + 1):
                        const_bits[a.pin][k] = "1" if a.sig == "true" else "0"
                else:
                    nd.consts[a.pin] = a.sig
                continue
            if a.pin in nd.ins:
                if a.sig in in_w:
                    lbl = a.sig + a.sigsub if (a.sigsub and p.count == 1) else (a.sig if p.count == 1 and a.sig != a.pin else "")
                    sinks.append((f"IN:{a.sig}", nid, a.pin, lbl if a.sigsub else "", in_w[a.sig] if not a.sigsub else w))
                else:
                    sinks.append((f"W:{a.sig}", nid, a.pin, a.sig + a.sigsub if a.sigsub and p.count == 1 else "", w))
            else:
                if a.sig in out_w:
                    lbl = a.sig + a.sigsub if a.sigsub and p.count == 1 else ""
                    plbl = a.pin + a.pinsub if a.pinsub and p.count == 1 else ""
                    out_edges.append(Edge(nid, a.pin, f"out:{a.sig}", "i", lbl, out_w[a.sig] if not a.sigsub else w, plbl))
                else:
                    key = f"W:{a.sig}"
                    plbl = a.pin + a.pinsub if a.pinsub and p.count == 1 else ""
                    drivers.setdefault(key, (nid, a.pin, w, plbl))
        for pin, bits in const_bits.items():
            width = pin_w.get(pin, 1)
            val = "".join(bits.get(k, "0") for k in reversed(range(width)))
            nd.consts[pin] = val if width > 1 else ("true" if val == "1" else "false")
    for n, w in chip.outs:
        nodes[f"out:{n}"] = Node(f"out:{n}", "out", n, ins=["i"], width=w)
    for n, w in chip.ins:
        drivers[f"IN:{n}"] = (f"in:{n}", "o", w, "")
    edges: list[Edge] = []
    seen = set()
    for wire, nid, pin, lbl, w in sinks:
        if wire not in drivers:
            continue
        s, spin, sw, splbl = drivers[wire]
        if s == nid and nodes[nid].count > 1:
            continue  # internal chain inside a collapsed group
        key = (s, spin, nid, pin)
        if key in seen:
            continue
        seen.add(key)
        wname = wire.split(":", 1)[1]
        srclabel = splbl or (wname if wire.startswith("W:") and nodes[s].count == 1 else "")
        edges.append(Edge(s, spin, nid, pin, lbl, max(w, 1), srclabel))
    for e in out_edges:
        key = (e.src, e.spin, e.dst, e.dpin)
        if key not in seen:
            seen.add(key)
            edges.append(e)
    return nodes, edges


# ------------------------------------------------------------------ layout

SEQUENTIAL = {"DFF", "Bit", "Register", "RAM8", "RAM64", "RAM512", "RAM4K", "RAM16K", "PC"}
PIN_GAP = 30
HEAD = 34
COL_GAP = 24
NODE_GAP = 26
TRACK = 12
CH_PAD = 26
CHAR = 7.6


def layout(nodes: dict[str, Node], edges: list[Edge]):
    succ = defaultdict(list)
    for e in edges:
        succ[e.src].append(e)
    # back edges via DFS
    state: dict[str, int] = {}

    def dfs(u):
        state[u] = 1
        for e in succ[u]:
            if state.get(e.dst) == 1:
                e.back = True
            elif e.dst not in state:
                dfs(e.dst)
        state[u] = 2

    def reaches(a, b):
        seen, st = set(), [a]
        while st:
            u = st.pop()
            if u == b:
                return True
            if u in seen:
                continue
            seen.add(u)
            st.extend(e.dst for e in succ[u])
        return False

    for e in edges:
        if nodes[e.src].kind == "part" and nodes[e.src].label in SEQUENTIAL and reaches(e.dst, e.src):
            e.back = True
    succ_f = defaultdict(list)
    for e in edges:
        if not e.back:
            succ_f[e.src].append(e)
    succ = succ_f
    roots = [n for n in nodes if nodes[n].kind == "in"] + [n for n in nodes if nodes[n].kind == "part"]
    for r in roots:
        if r not in state:
            dfs(r)
    # longest path layering
    order = list(nodes)
    col = {n: (0 if nodes[n].kind == "in" else 1) for n in nodes}
    changed = True
    while changed:
        changed = False
        for e in edges:
            if e.back:
                continue
            if col[e.dst] < col[e.src] + 1:
                col[e.dst] = col[e.src] + 1
                changed = True
    maxc = max([col[n] for n in nodes if nodes[n].kind != "out"] + [0]) + 1
    for n in nodes:
        if nodes[n].kind == "out":
            col[n] = maxc
        nodes[n].col = col[n]
    # dummies for long forward edges, shared per source pin
    segs: list[tuple[str, str, str, str, Edge]] = []  # (from node, from pin, to node, to pin, edge)
    dummies: dict[tuple, str] = {}
    for e in edges:
        if e.back:
            continue
        prev, ppin = e.src, e.spin
        for c in range(col[e.src] + 1, col[e.dst]):
            key = (e.src, e.spin, c)
            if key not in dummies:
                did = f"d{len(dummies)}"
                dummies[key] = did
                nodes[did] = Node(did, "dummy", "", ins=["i"], outs=["o"], col=c, width=e.width)
                segs.append((prev, ppin, did, "i", None))
            nodes[dummies[key]].width = max(nodes[dummies[key]].width, e.width)
            prev, ppin = dummies[key], "o"
        segs.append((prev, ppin, e.dst, e.dpin, e))
    # sizes
    for n in nodes.values():
        if n.kind == "part":
            lab = n.label + (f" ×{n.count}" if n.count > 1 else "")
            pinw = max([len(p) for p in n.ins] + [0]) * CHAR + max([len(p) for p in n.outs] + [0]) * CHAR + 30
            n.w = max(110, len(lab) * 9.5 + 30, pinw)
            n.h = HEAD + max(len(n.ins), len(n.outs), 1) * PIN_GAP
        elif n.kind in ("in", "out"):
            n.w = max(60, (len(n.label) + (4 if n.width > 1 else 0)) * 9 + 26)
            n.h = 30
        else:
            n.w, n.h = 0, 0
    # ordering per column (barycenter)
    cols: dict[int, list[str]] = defaultdict(list)
    for nid in order + [d for d in nodes if d not in order]:
        cols[nodes[nid].col].append(nid)
    preds = defaultdict(list)
    succs = defaultdict(list)
    for a, _, b, _, _ in segs:
        preds[b].append(a)
        succs[a].append(b)

    def reorder(direction):
        rng = range(1, maxc + 1) if direction > 0 else range(maxc - 1, -1, -1)
        for c in rng:
            ref = preds if direction > 0 else succs
            other = cols[c - direction] if 0 <= c - direction <= maxc else []
            pos = {n: i for i, n in enumerate(other)}
            cur = cols[c]
            def bc(n, i):
                ps = [pos[p] for p in ref[n] if p in pos]
                return sum(ps) / len(ps) if ps else i
            cols[c] = [n for _, n in sorted(((bc(n, i), i), n) for i, n in enumerate(cur))]

    for _ in range(3):
        reorder(1)
        reorder(-1)
    # tracks per channel (channel c = between col c and c+1)
    chan_srcs: dict[int, list] = defaultdict(list)
    for a, ap, b, bp, _ in segs:
        k = (a, ap)
        if k not in chan_srcs[nodes[a].col]:
            chan_srcs[nodes[a].col].append(k)
    back = [e for e in edges if e.back]
    back_out = defaultdict(list)
    back_in = defaultdict(list)
    for e in back:
        back_out[nodes[e.src].col].append(e)
        back_in[nodes[e.dst].col - 1].append(e)
    chan_w = {c: CH_PAD * 2 + (len(chan_srcs[c]) + len(back_out[c]) + len(back_in[c])) * TRACK for c in range(maxc + 1)}
    # x positions
    x = 40.0
    colx = {}
    colw = {}
    for c in range(maxc + 1):
        w = max([nodes[n].w for n in cols[c]] + [0])
        colx[c], colw[c] = x, w
        x += w + chan_w[c] + COL_GAP
    total_w = x - chan_w[maxc] - COL_GAP + 40
    # y positions
    heights = {c: sum(nodes[n].h for n in cols[c]) + NODE_GAP * max(len([n for n in cols[c] if nodes[n].kind != "dummy"]) - 1, 0) + 12 * len([n for n in cols[c] if nodes[n].kind == "dummy"]) for c in cols}
    H = max(heights.values()) if heights else 100
    top = 90
    for c in range(maxc + 1):
        y = top + (H - heights[c]) / 2
        for n in cols[c]:
            nd = nodes[n]
            nd.y = y
            if nd.kind == "in":
                nd.x = colx[c] + colw[c] - nd.w
            elif nd.kind == "out":
                nd.x = colx[c]
            else:
                nd.x = colx[c] + (colw[c] - nd.w) / 2 if nd.kind == "part" else colx[c] + colw[c] / 2
            y += nd.h + (12 if nd.kind == "dummy" else NODE_GAP)
    # pin coordinates
    def pin_xy(nid, pin, side):
        nd = nodes[nid]
        if nd.kind == "dummy":
            return (colx[nd.col], nd.y) if side == "in" else (colx[nd.col] + colw[nd.col], nd.y)
        if nd.kind == "in":
            return nd.x + nd.w, nd.y + nd.h / 2
        if nd.kind == "out":
            return nd.x, nd.y + nd.h / 2
        lst = nd.ins if side == "in" else nd.outs
        i = lst.index(pin)
        span = nd.h - HEAD
        yy = nd.y + HEAD + span * (i + 0.5) / len(lst)
        return (nd.x if side == "in" else nd.x + nd.w), yy

    return dict(nodes=nodes, edges=edges, segs=segs, cols=cols, colx=colx, colw=colw, chan_srcs=chan_srcs,
                back=back, back_out=back_out, back_in=back_in, pin_xy=pin_xy, W=total_w, H=H + top + 60, maxc=maxc)


# ------------------------------------------------------------------ render

COLORS = {
    "01-Boolean-Logic": "#0A84C6",
    "02-Boolean-Arithmetic": "#C77700",
    "03-Sequential-Logic": "#6B4FD8",
}


def esc(s):
    return html.escape(str(s))


def render(chip: Chip, L) -> str:
    nodes, segs, colx, colw = L["nodes"], L["segs"], L["colx"], L["colw"]
    pin_xy = L["pin_xy"]
    accent = COLORS.get(chip.project, "#0A84C6")
    W, H = L["W"], L["H"]
    back = L["back"]
    bottom = H - 30
    H2 = H + len(back) * 18 + (20 if back else 0)
    wires, labels, boxes = [], [], []

    def track_x(c, idx):
        return colx[c] + colw[c] + CH_PAD + idx * TRACK

    drawn_src_labels = set()
    for a, ap, b, bp, e in segs:
        ca = nodes[a].col
        idx = L["chan_srcs"][ca].index((a, ap))
        x1, y1 = pin_xy(a, ap, "out")
        x2, y2 = pin_xy(b, bp, "in")
        tx = track_x(ca, idx)
        width = e.width if e is not None else nodes[b].width
        sw = 3.2 if width > 1 else 1.6
        d = f"M{x1:.1f} {y1:.1f} H{tx:.1f} V{y2:.1f} H{x2:.1f}"
        wires.append(f'<path d="{d}" class="w" stroke-width="{sw}"/>')
        if e is not None and e.label:
            labels.append(f'<text x="{x2 - 6:.1f}" y="{y2 - 5:.1f}" class="sl" text-anchor="end">{esc(e.label)}</text>')
        if nodes[a].kind != "dummy" and (a, ap) not in drawn_src_labels:
            lbl = ""
            for s in segs:
                if s[0] == a and s[1] == ap and s[4] is not None and s[4].srclabel:
                    lbl = s[4].srclabel
            if not lbl:
                # first edge of a dummy chain
                for ed in L["edges"]:
                    if ed.src == a and ed.spin == ap and ed.srclabel:
                        lbl = ed.srclabel
            if lbl:
                labels.append(f'<text x="{x1 + 5:.1f}" y="{y1 - 5:.1f}" class="wl">{esc(lbl)}</text>')
                drawn_src_labels.add((a, ap))
    # junction dots: tracks with >1 sink
    fan = defaultdict(list)
    for a, ap, b, bp, e in segs:
        fan[(a, ap)].append(pin_xy(b, bp, "in")[1])
    for (a, ap), ys in fan.items():
        if len(ys) > 1:
            ca = nodes[a].col
            tx = track_x(ca, L["chan_srcs"][ca].index((a, ap)))
            y1 = pin_xy(a, ap, "out")[1]
            for yy in ys:
                if min(ys + [y1]) < yy < max(ys + [y1]) or abs(yy - y1) < 0.5:
                    wires.append(f'<circle cx="{tx:.1f}" cy="{yy:.1f}" r="3.2" class="dot"/>')
            wires.append(f'<circle cx="{tx:.1f}" cy="{y1:.1f}" r="3.2" class="dot"/>')
    # feedback edges
    for i, e in enumerate(back):
        x1, y1 = pin_xy(e.src, e.spin, "out")
        x2, y2 = pin_xy(e.dst, e.dpin, "in")
        cs, cd = nodes[e.src].col, nodes[e.dst].col - 1
        tx1 = track_x(cs, len(L["chan_srcs"][cs]) + L["back_out"][cs].index(e))
        tx2 = track_x(cd, len(L["chan_srcs"][cd]) + len(L["back_out"][cd]) + L["back_in"][cd].index(e))
        by = bottom + 10 + i * 18
        sw = 3.2 if e.width > 1 else 1.6
        wires.append(f'<path d="M{x1:.1f} {y1:.1f} H{tx1:.1f} V{by:.1f} H{tx2:.1f} V{y2:.1f} H{x2:.1f}" class="w fb" stroke-width="{sw}"/>')
        if e.srclabel:
            labels.append(f'<text x="{(tx1 + tx2) / 2:.1f}" y="{by - 5:.1f}" class="wl fbl" text-anchor="middle">{esc(e.srclabel)} (umpan balik)</text>')
        if e.label:
            labels.append(f'<text x="{x2 - 6:.1f}" y="{y2 - 5:.1f}" class="sl" text-anchor="end">{esc(e.label)}</text>')
    # nodes
    for n in nodes.values():
        if n.kind == "dummy":
            sw = 3.2 if n.width > 1 else 1.6
            wires.append(f'<path d="M{colx[n.col]:.1f} {n.y:.1f} H{colx[n.col] + colw[n.col]:.1f}" class="w" stroke-width="{sw}"/>')
            continue
        if n.kind in ("in", "out"):
            txt = n.label + (f"[{n.width}]" if n.width > 1 else "")
            if n.kind == "in":
                pts = f"{n.x},{n.y} {n.x + n.w - 12},{n.y} {n.x + n.w},{n.y + n.h / 2} {n.x + n.w - 12},{n.y + n.h} {n.x},{n.y + n.h}"
            else:
                pts = f"{n.x},{n.y + n.h / 2} {n.x + 12},{n.y} {n.x + n.w},{n.y} {n.x + n.w},{n.y + n.h} {n.x + 12},{n.y + n.h}"
            boxes.append(f'<polygon points="{pts}" class="io {n.kind}"/>')
            cx = n.x + n.w / 2 + (-4 if n.kind == "in" else 4)
            boxes.append(f'<text x="{cx:.1f}" y="{n.y + 20:.1f}" class="iot" text-anchor="middle">{esc(txt)}</text>')
            continue
        lab = n.label + (f" ×{n.count}" if n.count > 1 else "")
        builtin = n.label in ("Nand", "DFF")
        boxes.append(f'<rect x="{n.x:.1f}" y="{n.y:.1f}" width="{n.w:.1f}" height="{n.h:.1f}" rx="8" class="part{" builtin" if builtin else ""}"/>')
        if n.count > 1:
            boxes.append(f'<rect x="{n.x + 5:.1f}" y="{n.y - 5:.1f}" width="{n.w:.1f}" height="{n.h:.1f}" rx="8" class="stack"/>')
            boxes.append(f'<rect x="{n.x:.1f}" y="{n.y:.1f}" width="{n.w:.1f}" height="{n.h:.1f}" rx="8" class="part"/>')
        boxes.append(f'<rect x="{n.x:.1f}" y="{n.y:.1f}" width="{n.w:.1f}" height="{HEAD - 6}" rx="8" class="head{" builtin" if builtin else ""}"/>')
        boxes.append(f'<rect x="{n.x:.1f}" y="{n.y + HEAD - 14:.1f}" width="{n.w:.1f}" height="8" class="head{" builtin" if builtin else ""}"/>')
        boxes.append(f'<text x="{n.x + n.w / 2:.1f}" y="{n.y + 20:.1f}" class="pt" text-anchor="middle">{esc(lab)}</text>')
        for p in n.ins:
            px, py = pin_xy(n.id, p, "in")
            boxes.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3" class="pin"/>')
            boxes.append(f'<text x="{px + 7:.1f}" y="{py + 4:.1f}" class="pn">{esc(p)}</text>')
            if p in n.consts:
                v = n.consts[p]
                tw = len(v) * 7.2 + 12
                boxes.append(f'<rect x="{px - tw - 8:.1f}" y="{py - 10:.1f}" width="{tw:.1f}" height="20" rx="4" class="const"/>')
                boxes.append(f'<line x1="{px - 8:.1f}" y1="{py:.1f}" x2="{px:.1f}" y2="{py:.1f}" class="w" stroke-width="1.6"/>')
                boxes.append(f'<text x="{px - 8 - tw / 2:.1f}" y="{py + 4:.1f}" class="ct" text-anchor="middle">{esc(v)}</text>')
        for p in n.outs:
            px, py = pin_xy(n.id, p, "out")
            boxes.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3" class="pin"/>')
            boxes.append(f'<text x="{px - 7:.1f}" y="{py + 4:.1f}" class="pn" text-anchor="end">{esc(p)}</text>')
    nparts = sum(1 for p in chip.parts)
    title = f'<text x="40" y="44" class="title">{esc(chip.name)}</text>'
    sub = f'<text x="40" y="66" class="subt">{esc(chip.project)} · {nparts} part · IN {esc(", ".join(f"{n}[{w}]" if w > 1 else n for n, w in chip.ins))} · OUT {esc(", ".join(f"{n}[{w}]" if w > 1 else n for n, w in chip.outs))}</text>'
    css = f"""
    .bg{{fill:#FBFCFE}}
    .frame{{fill:none;stroke:{accent};stroke-width:2;stroke-dasharray:6 5;opacity:.45}}
    .title{{font:700 26px 'Segoe UI',Inter,system-ui,sans-serif;fill:#101828}}
    .subt{{font:500 13px 'Cascadia Code',Consolas,monospace;fill:#667085}}
    .w{{fill:none;stroke:#344054;stroke-linejoin:round;stroke-linecap:round}}
    .fb{{stroke:{accent};stroke-dasharray:7 4}}
    .dot{{fill:#344054}}
    .part{{fill:#FFFFFF;stroke:{accent};stroke-width:2}}
    .stack{{fill:#F2F4F7;stroke:{accent};stroke-width:1.5;opacity:.8}}
    .head{{fill:{accent};stroke:none}}
    .builtin.part{{stroke:#101828}}
    .head.builtin{{fill:#101828}}
    .pt{{font:700 14px 'Cascadia Code',Consolas,monospace;fill:#FFFFFF}}
    .pn{{font:500 12px 'Cascadia Code',Consolas,monospace;fill:#475467}}
    .pin{{fill:#FFFFFF;stroke:#344054;stroke-width:1.5}}
    .io{{stroke-width:2}}
    .io.in{{fill:#ECFDF3;stroke:#12B76A}}
    .io.out{{fill:#FEF3F2;stroke:#F04438}}
    .iot{{font:700 13px 'Cascadia Code',Consolas,monospace;fill:#101828}}
    .wl{{font:600 11px 'Cascadia Code',Consolas,monospace;fill:{accent}}}
    .fbl{{font-size:12px}}
    .sl{{font:600 11px 'Cascadia Code',Consolas,monospace;fill:#B54708}}
    .const{{fill:#FFFAEB;stroke:#F79009;stroke-width:1.2}}
    .ct{{font:700 11px 'Cascadia Code',Consolas,monospace;fill:#B54708}}
    """
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.0f} {H2:.0f}" width="{W:.0f}" height="{H2:.0f}">'
        f"<style>{css}</style>"
        f'<rect class="bg" width="100%" height="100%"/>'
        f'<rect class="frame" x="16" y="78" width="{W - 32:.0f}" height="{H2 - 94:.0f}" rx="14"/>'
        + title + sub + "".join(wires) + "".join(boxes) + "".join(labels) + "</svg>"
    )


# ------------------------------------------------------------------ main


def main():
    chips: list[Chip] = []
    for proj in PROJECTS:
        for f in sorted((ROOT / proj).glob("*.hdl")):
            c = parse_hdl(f.read_text(encoding="utf-8"))
            c.project = proj
            chips.append(c)
    sigs = {c.name: (c.ins, c.outs) for c in chips}
    sigs["Nand"] = ([("a", 1), ("b", 1)], [("out", 1)])
    sigs["DFF"] = ([("in", 1)], [("out", 1)])
    index = defaultdict(list)
    for c in chips:
        nodes, edges = build(c, sigs)
        L = layout(nodes, edges)
        svg = render(c, L)
        d = OUT / c.project
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{c.name}.svg").write_text(svg, encoding="utf-8")
        index[c.project].append(c)
        print(f"{c.project}/{c.name}.svg  ({len(c.parts)} parts)")
    write_index(index)


ORDER = {
    "01-Boolean-Logic": ["Not", "And", "Or", "Xor", "Mux", "DMux", "Not16", "And16", "Or16", "Mux16", "Or8Way", "Mux4Way16", "Mux8Way16", "DMux4Way", "DMux8Way"],
    "02-Boolean-Arithmetic": ["HalfAdder", "FullAdder", "Add16", "Inc16", "ALU"],
    "03-Sequential-Logic": ["Bit", "Register", "RAM8", "RAM64", "RAM512", "RAM4K", "RAM16K", "PC"],
}
TITLES = {
    "01-Boolean-Logic": "Project 01 · Boolean Logic",
    "02-Boolean-Arithmetic": "Project 02 · Boolean Arithmetic",
    "03-Sequential-Logic": "Project 03 · Sequential Logic",
}


def write_index(index):
    sections = []
    for proj in PROJECTS:
        chips = sorted(index[proj], key=lambda c: ORDER[proj].index(c.name) if c.name in ORDER[proj] else 99)
        def uri(c):
            data = (OUT / proj / f"{c.name}.svg").read_bytes()
            return "data:image/svg+xml;base64," + base64.b64encode(data).decode()
        cards = "".join(
            f'<button class="card" type="button"><div class="name">{c.name}</div>'
            f'<img src="{uri(c)}" alt="Diagram chip {c.name}"></button>'
            for c in chips
        )
        sections.append(f'<section><h2 style="--c:{COLORS[proj]}">{TITLES[proj]}<span>{len(chips)} chip</span></h2><div class="grid">{cards}</div></section>')
    page = f"""<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Diagram Chip Nand2Tetris</title>
<style>
:root{{--bg:#F5F7FA;--fg:#101828;--muted:#667085;--card:#fff;--line:#E4E7EC}}
@media (prefers-color-scheme:dark){{:root{{--bg:#0B0F19;--fg:#EEF2FA;--muted:#98A2B3;--card:#141B2B;--line:#26304A}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 'Segoe UI',Inter,system-ui,sans-serif}}
header{{padding:40px 24px 8px;max-width:1400px;margin:auto}}h1{{margin:0;font-size:34px}}header p{{color:var(--muted);margin:6px 0 0}}
section{{max-width:1400px;margin:auto;padding:16px 24px 24px}}
h2{{font-size:22px;border-left:6px solid var(--c);padding-left:12px;display:flex;gap:12px;align-items:baseline}}h2 span{{font-size:14px;color:var(--muted);font-weight:500}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:16px}}
.card{{display:block;width:100%;text-align:left;font:inherit;cursor:zoom-in;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px;text-decoration:none;color:inherit;transition:transform .15s}}
.card:hover{{transform:translateY(-2px)}}.card .name{{font-weight:700;margin:0 4px 8px}}
.card img{{width:100%;height:260px;object-fit:contain;background:#FBFCFE;border-radius:8px}}
#lb{{position:fixed;inset:0;background:rgba(10,14,25,.88);display:none;overflow:auto;padding:24px;cursor:zoom-out}}
#lb.on{{display:block}}#lb img{{display:block;margin:auto;max-width:none;background:#FBFCFE;border-radius:10px}}
@media (max-width:480px){{.grid{{grid-template-columns:1fr}}}}
</style></head><body>
<header><h1>Diagram Chip Nand2Tetris</h1><p>Digambar otomatis dari file HDL di repo ini. Klik diagram untuk melihat ukuran penuh (Esc untuk menutup).</p></header>
{''.join(sections)}
<div id="lb" role="dialog" aria-label="Diagram ukuran penuh"><img alt=""></div>
<script>
const lb=document.getElementById('lb'),big=lb.querySelector('img');
document.querySelectorAll('.card').forEach(c=>c.addEventListener('click',()=>{{const i=c.querySelector('img');big.src=i.src;big.alt=i.alt;lb.classList.add('on')}}));
lb.addEventListener('click',()=>lb.classList.remove('on'));
document.addEventListener('keydown',e=>{{if(e.key==='Escape')lb.classList.remove('on')}});
</script>
</body></html>"""
    (OUT / "index.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
