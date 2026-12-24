"""Generate the animated 3D diagrams used in README.md.

Each scene is modelled in 3D, projected with a slowly swaying camera, and saved as a
self-contained SVG (SMIL animation, no JavaScript) so that it plays on GitHub.

    python assets/build_svgs.py
"""

import math
from pathlib import Path

OUT = Path(__file__).resolve().parent
W, H = 900, 410
INK, BASE, SLAB, PAPER = "#10192B", "#1C2A45", "#48608F", "#F3EFE4"
AMBER, GREEN, RED, SKY, MUTED = "#F5B83D", "#3FCF8E", "#F0604D", "#6FB7F2", "#A9B6CF"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
SANS = "Segoe UI,Helvetica Neue,Arial,sans-serif"


def shade(color, k):
    return "#" + "".join(f"{int(int(color[i:i + 2], 16) * k):02x}" for i in (1, 3, 5))


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def lerp(a, b, k):
    return a + (b - a) * k


def ease(k):
    return k * k * (3 - 2 * k)


def window(t, spans):
    return any(a <= t < b for a, b in spans)


def corners(x, y, z, w, h, d, heading=0.0):
    """Corners of a box standing on (x, y, z): 4 at the bottom, then 4 at the top."""
    c, s = math.cos(heading), math.sin(heading)
    ring = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]
    return [(x + u * c - v * s, y + e, z + u * s + v * c) for e in (0, h) for u, v in ring]


FACES = [((0, 1, 5, 4), .55), ((1, 2, 6, 5), .55), ((2, 3, 7, 6), .78), ((3, 0, 4, 7), .55), ((4, 5, 6, 7), 1.0)]


class Scene:
    def __init__(self, name, alt, dur=12, frames=72, yaw=-20, sway=11, pitch=33, spin=False):
        self.name, self.alt, self.dur, self.n = name, alt, dur, frames
        self.yaw, self.sway, self.pitch, self.spin = yaw, sway, pitch, spin
        self.stations, self.tracks, self.trains, self.boxes, self.signs, self.hud_rows = {}, [], [], [], [], []

    # ---- modelling -------------------------------------------------------
    def station(self, key, x, z=0, label=None, size=1.25, color=SLAB, y=0, lift=1.15, alarm=(), show=None, depth=None,
                below=False, lit=GREEN):
        """below=True puts the label on the ground in front, so it cannot hide another lane."""
        self.stations[key] = dict(x=x, z=z, y=y, size=size, depth=depth or size, color=color, alarm=alarm, show=show,
                                  lit=lit, front=.4 if below else 0)
        self.signs.append(dict(x=x, y=y, z=z + size / 2 + .45 if below else z - size * .35, lift=.14 if below else lift, label=label or key, key=key, show=show))

    def ends(self, x0, x1, z=0):
        self.station("START", x0, z, size=.85, color="#8491AB", lift=.95)
        self.station("END", x1, z, size=.85, color="#8491AB", lift=.95)

    def track(self, *keys, show=None):
        for a, b in zip(keys, keys[1:]):
            self.tracks.append((self.at(a), self.at(b), show))

    def at(self, p):
        if isinstance(p, str):
            s = self.stations[p]
            return s["x"], s["y"], s["z"]
        return p

    def train(self, *stops, color=AMBER):
        """stops: (time, station-or-point). Repeating a place makes the train wait."""
        self.trains.append(([(t, self.at(p)) for t, p in stops], color))

    def box(self, fn, color):
        """fn(t) -> (x, y, z, w, h, d, opacity)"""
        self.boxes.append((fn, color))

    def hud(self, *rows):
        """rows: (start time, text). The state read-out at the bottom."""
        self.hud_rows = rows

    # ---- camera ----------------------------------------------------------
    def view(self, p, t):
        yaw = self.yaw + (360 * t if self.spin else self.sway * math.sin(2 * math.pi * t))
        a, b = math.radians(yaw), math.radians(self.pitch)
        x, y, z = (p[i] - self.mid[i] for i in range(3))
        x, z = x * math.cos(a) - z * math.sin(a), x * math.sin(a) + z * math.cos(a)
        y, z = y * math.cos(b) - z * math.sin(b), y * math.sin(b) + z * math.cos(b)
        k = 26 / (26 - z)
        return x * k, -y * k

    def px(self, p, t):
        x, y = self.view(p, t)
        return self.ox + x * self.k, self.oy + y * self.k

    def fit(self, pts, box):
        lo, hi = ([f(p[i] for p in pts) for i in range(3)] for f in (min, max))
        self.mid = [(a + b) / 2 for a, b in zip(lo, hi)]
        seen = [self.view(p, i / 24) for p in pts for i in range(24)]
        x0, x1 = min(p[0] for p in seen), max(p[0] for p in seen)
        y0, y1 = min(p[1] for p in seen), max(p[1] for p in seen)
        bx0, by0, bx1, by1 = box
        self.k = min((bx1 - bx0) / (x1 - x0), (by1 - by0) / (y1 - y0))
        self.ox = (bx0 + bx1) / 2 - self.k * (x0 + x1) / 2
        self.oy = (by0 + by1) / 2 - self.k * (y0 + y1) / 2

    # ---- svg helpers -----------------------------------------------------
    def anim(self, attr, values, extra=""):
        values = list(values)
        if len(set(values)) == 1:
            return ""
        return f'<animate attributeName="{attr}" dur="{self.dur}s" repeatCount="indefinite" values="{";".join(values)}"{extra}/>'

    def ts(self, moving):
        n = self.n if moving else 24
        return [i / n for i in range(n)] + [1 - 1e-6]

    def fades(self, fn, moving=True):
        v = [f"{fn(t):.2g}" for t in self.ts(moving)]
        return f' opacity="{v[0]}"', self.anim("opacity", v)

    def poly(self, pts_fn, ts, style, inner="", tag="polygon"):
        v = [" ".join(f"{x:.1f},{y:.1f}" for x, y in pts_fn(t)) for t in ts]
        return f'<{tag} points="{v[0]}" {style}>{self.anim("points", v)}{inner}</{tag}>'

    def solid(self, corner_fn, color, moving=False, glow=None):
        """Draw the camera-facing sides of a box; hidden sides collapse to nothing."""
        ts, out = self.ts(moving), []
        for idx, k in FACES:
            hidden = [0]

            def pts(t, idx=idx, hidden=hidden):
                p = [self.px(c, t) for c in (lambda cs: [cs[i] for i in idx])(corner_fn(t))]
                area = sum(p[i][0] * p[(i + 1) % 4][1] - p[(i + 1) % 4][0] * p[i][1] for i in range(4))
                if area <= 0:
                    hidden[0] += 1
                    return [p[0], p[0], p[3], p[3]]
                return p

            inner, fill = "", shade(color, k)
            if glow and k == 1.0:
                cols = [glow(t) for t in self.ts(True)]
                fill, inner = cols[0], self.anim("fill", cols)
            el = self.poly(pts, ts, f'fill="{fill}"', inner)
            if hidden[0] < len(ts):
                out.append(el)
        return "".join(out)

    # ---- motion ----------------------------------------------------------
    @staticmethod
    def pose(stops, t):
        """Position, heading and opacity of a train at time t."""
        pos, head = stops[0][1], None
        for (t0, a), (t1, b) in zip(stops, stops[1:]):
            moves = abs(a[0] - b[0]) + abs(a[2] - b[2]) > 1e-6
            if moves and (t >= t0 or head is None):
                h = math.atan2(b[2] - a[2], b[0] - a[0])
                if head is not None:                        # a train looks the same reversed,
                    h -= round((h - head) / math.pi) * math.pi  # so take the shortest turn
                    h = lerp(head, h, min(1, (t - t0) / max(1e-6, (t1 - t0) * .35)))
                head = h
            if t0 <= t <= t1:
                k = ease((t - t0) / max(1e-6, t1 - t0))
                pos = tuple(lerp(u, v, k) for u, v in zip(a, b))
            elif t > t1:
                pos = b
        first, last = stops[0][0], stops[-1][0]
        fade = min((t - first) / .025, (last - t) / .025 + 1)
        return pos, head or 0.0, max(0.0, min(1.0, fade))

    def busy(self, s, t):
        for stops, color in self.trains:
            (x, _, z), _, o = self.pose(stops, t)
            if o > .4 and abs(x - s["x"]) < s["size"] * .5 and abs(z - s["z"]) < s["depth"] * .5:
                return True
        return False

    # ---- output ----------------------------------------------------------
    def render(self):
        # Wide platforms and moving boxes count towards the size of the base board.
        ext = [(s["x"] + i * s["size"] / 2, 0, s["z"] + j * s["depth"] / 2 + (s["front"] if j > 0 else 0))
               for s in self.stations.values() for i in (-1, 1) for j in (-1, 1)]
        for fn, _ in self.boxes:
            ext += [(b[0], 0, b[2]) for b in map(fn, self.ts(False))]
        x0, x1 = min(p[0] for p in ext) - .5, max(p[0] for p in ext) + .5
        z0, z1 = min(p[2] for p in ext) - .5, max(p[2] for p in ext) + .5
        board = ((x0 + x1) / 2, -.35, (z0 + z1) / 2, x1 - x0, .3, z1 - z0)
        tops = [(s["x"], s["y"] + s["lift"], s["z"]) for s in self.signs]
        self.fit(corners(*board) + tops, (30, 48, W - 30, H - 74))

        o = [self.solid(lambda t: corners(*board), BASE)]
        for gx in range(math.ceil(x0), math.floor(x1) + 1):
            o.append(self.poly(lambda t: [self.px((gx, -.05, z0), t), self.px((gx, -.05, z1), t)], self.ts(False),
                               'fill="none" stroke="#fff" stroke-opacity=".05"', tag="polyline"))

        for a, b, show in self.tracks:
            op, fade = self.fades(show) if show else ("", "")
            n = math.hypot(b[0] - a[0], b[2] - a[2]) or 1
            ox, oz = -(b[2] - a[2]) / n * .16, (b[0] - a[0]) / n * .16
            o.append(f"<g{op}>{fade}")
            for off, style in ((0, f'stroke="#34486F" stroke-width="{self.k * .46:.0f}" stroke-dasharray="4 7"'),
                               (1, f'stroke="{MUTED}" stroke-width="2"'), (-1, f'stroke="{MUTED}" stroke-width="2"')):
                o.append(self.poly(lambda t: [self.px((p[0] + ox * off, p[1], p[2] + oz * off), t) for p in (a, b)],
                                   self.ts(False), f'fill="none" {style}', tag="polyline"))
            o.append("</g>")

        for s in sorted(self.stations.values(), key=lambda s: (s["y"], s["z"])):
            def glow(t, s=s):
                if window(t, s["alarm"]):
                    return RED
                return s["lit"] if self.busy(s, t) else s["color"]
            op, fade = self.fades(s["show"]) if s["show"] else ("", "")
            shape = corners(s["x"], s["y"], s["z"], s["size"], .14, s["depth"])
            o.append(f"<g{op}>{fade}{self.solid(lambda t: shape, s['color'], glow=glow)}</g>")

        for sg in self.signs:       # posts go behind the trains
            op, fade = self.fades(sg["show"]) if sg["show"] else ("", "")
            o.append(f"<g{op}>{fade}" + self.poly(
                lambda t: [self.px((sg["x"], sg["y"] + e, sg["z"]), t) for e in (.14, sg["lift"])],
                self.ts(False), f'fill="none" stroke="{MUTED}" stroke-width="2.5"', tag="polyline") + "</g>")

        for stops, color in self.trains:
            op, fade = self.fades(lambda t: self.pose(stops, t)[2])
            o.append(f"<g{op}>{fade}")
            for w, h, d, lift, col in ((.95, .34, .42, .14, color), (.62, .16, .34, .48, PAPER)):
                def shape(t):
                    (x, y, z), head, _ = self.pose(stops, t)
                    return corners(x, y + lift, z, w, h, d, head)
                o.append(self.solid(shape, col, moving=True))
            o.append("</g>")

        for fn, color in self.boxes:
            op, fade = self.fades(lambda t: fn(t)[6])
            o.append(f"<g{op}>{fade}{self.solid(lambda t: corners(*fn(t)[:6]), color, moving=True)}</g>")

        for sg in self.signs:
            w = len(sg["label"]) * 10.4 + 20
            pos = [self.px((sg["x"], sg["y"] + sg["lift"], sg["z"]), t) for t in self.ts(False)]
            v = [f"{x:.1f} {y:.1f}" for x, y in pos]
            op, fade = self.fades(sg["show"]) if sg["show"] else ("", "")
            o.append(f'<g{op}>{fade}<g transform="translate({v[0]})"><animateTransform attributeName="transform" '
                     f'type="translate" dur="{self.dur}s" repeatCount="indefinite" values="{";".join(v)}"/>'
                     f'<rect x="{-w / 2:.0f}" y="-15" width="{w:.0f}" height="30" rx="5" fill="{PAPER}"/>'
                     f'<text y="6" text-anchor="middle" font-family="{MONO}" font-size="17" font-weight="600" '
                     f'fill="{INK}">{esc(sg["label"])}</text></g></g>')

        o.append(f'<rect y="{H - 50}" width="{W}" height="50" fill="#0A111F"/>')
        rows = list(self.hud_rows) + [(1, "")]
        for (t0, text), (t1, _) in zip(rows, rows[1:]):
            keys = [(0, int(t0 == 0))] + ([(t0, 1)] if t0 else []) + ([(t1, 0)] if t1 < 1 else [])
            times, vals = ";".join(f"{k:g}" for k, _ in keys), ";".join(str(v) for _, v in keys)
            blink = "" if len(keys) == 1 else (
                f'<animate attributeName="opacity" calcMode="discrete" dur="{self.dur}s" '
                f'repeatCount="indefinite" keyTimes="{times}" values="{vals}"/>')
            o.append(f'<text x="28" y="{H - 19}" font-family="{MONO}" font-size="17" fill="{AMBER}" xml:space="preserve" '
                     f'opacity="{keys[0][1]}">{blink}{esc(text)}</text>')
        self.save("".join(o))

    def save(self, body, h=H):
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" role="img" aria-label="{esc(self.alt)}">'
               f'<title>{esc(self.alt)}</title><rect width="{W}" height="{h}" rx="14" fill="{INK}"/>'
               f'<clipPath id="c"><rect width="{W}" height="{h}" rx="14"/></clipPath>'
               f'<g clip-path="url(#c)" stroke-linejoin="round">{body}</g></svg>')
        (OUT / f"{self.name}.svg").write_text(svg, encoding="utf-8", newline="\n")
        print(f"{self.name}.svg  {len(svg) // 1024} KB")


def fade_in(*spans, soft=.02):
    """Opacity that is 1 inside the given time spans."""
    return lambda t: max(max(0.0, min(1.0, (t - a) / soft, (b - t) / soft)) for a, b in spans)


# ---------------------------------------------------------------- scenes
def hero():
    s = Scene("hero", "LangGraph, learned one graph at a time, by Hardik Yerne", dur=24, frames=60, yaw=0, pitch=20, spin=True)
    h, n = 380, 30
    pts = []
    for i in range(n):
        y = 1 - 2 * (i + .5) / n
        r, a = math.sqrt(1 - y * y), i * math.pi * (3 - math.sqrt(5))
        pts.append((r * math.cos(a), y, r * math.sin(a)))
    links = sorted({tuple(sorted((i, j))) for i in range(n)
                    for j in sorted(range(n), key=lambda j: math.dist(pts[i], pts[j]))[1:4]})
    s.mid, s.k, s.ox, s.oy = (0, 0, 0), 150, 700, h / 2

    def depth(p, t):
        a, b = 2 * math.pi * t, math.radians(s.pitch)
        return p[1] * math.sin(b) + (p[0] * math.sin(a) + p[2] * math.cos(a)) * math.cos(b)

    ts, layers = s.ts(True), ([], [])
    for front, layer in enumerate(layers):
        def alpha(p, t, base):
            z = depth(p, t)
            return f"{base + .45 * abs(z) if front else base * .7:.2f}" if (z >= 0) == bool(front) else "0"
        for i, j in links:
            m = tuple((a + b) / 2 for a, b in zip(pts[i], pts[j]))
            v = [alpha(m, t, .4) for t in ts]
            layer.append(s.poly(lambda t: [s.px(pts[i], t), s.px(pts[j], t)], ts,
                                f'fill="none" stroke="{SKY}" stroke-width="1.8" opacity="{v[0]}"',
                                s.anim("opacity", v), "polyline"))
        for i, p in enumerate(pts):
            xy, v = [s.px(p, t) for t in ts], [alpha(p, t, .55) for t in ts]
            r = [f"{6 + 2.5 * depth(p, t):.1f}" for t in ts]
            color = (AMBER, GREEN, PAPER)[i % 3]
            layer.append(f'<circle cx="{xy[0][0]:.1f}" cy="{xy[0][1]:.1f}" r="{r[0]}" fill="{color}" opacity="{v[0]}">'
                         + s.anim("cx", (f"{q[0]:.1f}" for q in xy)) + s.anim("cy", (f"{q[1]:.1f}" for q in xy))
                         + s.anim("r", r) + s.anim("opacity", v) + "</circle>")
    core = s.solid(lambda t: corners(0, -.26, 0, .52, .52, .52), AMBER, moving=True)
    text = (f'<text x="48" y="165" font-family="{SANS}" font-size="76" font-weight="700" fill="{PAPER}" letter-spacing="-2">LangGraph</text>'
            f'<text x="52" y="212" font-family="{SANS}" font-size="24" fill="{MUTED}">Learn stateful AI agents,</text>'
            f'<text x="52" y="243" font-family="{SANS}" font-size="24" fill="{MUTED}">one graph at a time.</text>'
            f'<rect x="52" y="276" width="34" height="4" fill="{AMBER}"/>'
            f'<text x="52" y="312" font-family="{SANS}" font-size="22" font-weight="600" fill="{AMBER}">Hardik Yerne</text>')
    s.save("".join(layers[0]) + core + "".join(layers[1]) + text, h)


def core():
    s = Scene("01-state-nodes-edges", "A train carrying the state runs from START through calculate_bmi to END", dur=9)
    s.ends(0, 7)
    s.station("calculate_bmi", 3.5, size=1.7)
    s.track("START", "calculate_bmi", "END")
    s.train((.03, "START"), (.12, "START"), (.36, "calculate_bmi"), (.56, "calculate_bmi"), (.82, "END"), (.95, "END"))
    s.hud((0, 'state = {"weight_kg": 70, "height_m": 1.75}'), (.46, 'state = {"weight_kg": 70, "height_m": 1.75, "bmi": 22.86}'))
    s.render()


def sequential():
    s = Scene("02-sequential", "Prompt chaining: the outline node runs, then the draft node uses its result", dur=11)
    s.ends(0, 9)
    s.station("make_outline", 3)
    s.station("write_blog", 6)
    s.track("START", "make_outline", "write_blog", "END")
    s.train((.03, "START"), (.1, "START"), (.26, "make_outline"), (.4, "make_outline"), (.56, "write_blog"),
            (.7, "write_blog"), (.86, "END"), (.95, "END"))
    s.hud((0, 'state = {"title"}'), (.33, 'state = {"title", "outline"}'), (.63, 'state = {"title", "outline", "blog"}'))
    s.render()


def parallel():
    s = Scene("03-parallel", "Two nodes run at the same time and summary waits for both", dur=11, yaw=-10, sway=9, pitch=48)
    s.ends(0, 10)
    s.station("calculate_sr", 3.6, -1.7)
    s.station("calculate_bpb", 3.6, 1.7, below=True)
    s.station("summary", 7)
    for m in ("calculate_sr", "calculate_bpb"):
        s.track("START", m, "summary")
    s.track("summary", "END")
    s.train((.03, "START"), (.12, "START"), (.32, "calculate_sr"), (.4, "calculate_sr"), (.6, "summary"), (.7, "summary"), (.86, "END"), (.95, "END"))
    s.train((.03, "START"), (.12, "START"), (.32, "calculate_bpb"), (.44, "calculate_bpb"), (.6, "summary"), (.61, "summary"), color=SKY)
    s.hud((0, 'state = {"runs": 100, "balls_faced": 50, ...}'), (.36, 'both nodes write: "strike_rate": 200.0 and "bpb": 5.0'),
          (.62, 'summary runs once, after both branches finish'))
    s.render()


def conditional():
    s = Scene("04-conditional", "A router sends each run to one of three branches", dur=18, frames=108, yaw=-10, sway=9, pitch=48)
    s.ends(0, 12.4)
    s.station("discriminant", 3.2)
    s.station("real_roots", 8.2, -2.4)
    s.station("repeated_roots", 8.2, 0)
    s.station("no_real_roots", 8.2, 2.2, below=True)
    s.track("START", "discriminant")
    for i, m in enumerate(("real_roots", "repeated_roots", "no_real_roots")):
        s.track("discriminant", m, "END")
        a = i / 3
        s.train((a + .01, "START"), (a + .03, "START"), (a + .1, "discriminant"), (a + .15, "discriminant"), (a + .22, m),
                (a + .25, m), (a + .3, "END"), (a + .31, "END"), color=(AMBER, SKY, RED)[i])
    s.hud((0, "x² - 5x + 6 = 0"), (.12, 'discriminant = 1  →  router returns "real_roots"'),
          (.333, "x² - 4x + 4 = 0"), (.453, 'discriminant = 0  →  router returns "repeated_roots"'),
          (.667, "x² + x + 1 = 0"), (.787, 'discriminant = -3  →  router returns "no_real_roots"'))
    s.render()


def loop():
    s = Scene("05-loop", "The evaluator sends a weak draft to the optimizer until it is approved", dur=15, frames=90, yaw=-10, sway=9, pitch=48)
    s.ends(0, 10.4)
    s.station("generate_post", 3)
    s.station("evaluate_post", 7)
    s.station("optimizer_post", 5, 3, below=True)
    s.track("START", "generate_post", "evaluate_post", "END")
    s.track("evaluate_post", "optimizer_post")
    s.train((.02, "START"), (.07, "START"), (.17, "generate_post"), (.25, "generate_post"), (.36, "evaluate_post"),
            (.44, "evaluate_post"), (.54, "optimizer_post"), (.62, "optimizer_post"), (.72, "evaluate_post"),
            (.8, "evaluate_post"), (.91, "END"), (.97, "END"))
    s.hud((0, 'iteration = 0'), (.2, 'iteration = 1'), (.4, 'iteration = 1   evaluation = "needs_improvement"'),
          (.58, 'iteration = 2   new draft written'), (.76, 'iteration = 2   evaluation = "approved"  →  END'))
    s.render()


def reducers():
    s = Scene("06-reducers", "Without a reducer a new value replaces the old one; with operator.add values pile up", dur=11, pitch=24)
    s.station("a", 0, label="score: int", size=2, lift=2.6)
    s.station("b", 5, label="Annotated[list[int], add]", size=2, lift=2.6)
    drops = (.08, .36, .64)
    for i, (t0, col) in enumerate(zip(drops, (AMBER, GREEN, SKY))):
        def crate(x, level, end, t0=t0):
            def fn(t):
                k = max(0, min(1, (t - t0) / .1))
                return x, lerp(2.6, .14 + level * .56, k * k), .1, .75, .54, .75, fade_in((t0, end))(t)
            return fn
        s.box(crate(0, 0, drops[i + 1] + .1 if i < 2 else .97), col)
        s.box(crate(5, i, .97), col)
    s.hud((0, "three nodes each write a score"), (.18, "node 1 writes 7    replace: 7    add: [7]"),
          (.46, "node 2 writes 8    replace: 8    add: [7, 8]"), (.74, "node 3 writes 6    replace: 6    add: [7, 8, 6]"))
    s.render()


def agent():
    s = Scene("07-agent-tools", "The model calls a tool, reads the result, then answers", dur=13, frames=84, yaw=-10, sway=9, pitch=48)
    s.ends(0, 8)
    s.station("model", 4, 0, size=1.4)
    s.station("tools", 4, 2.9, size=1.4, below=True)
    s.track("START", "model", "END")
    s.track("model", "tools")
    s.train((.02, "START"), (.08, "START"), (.2, "model"), (.32, "model"), (.44, "tools"), (.56, "tools"), (.68, "model"),
            (.79, "model"), (.91, "END"), (.97, "END"))
    s.hud((0, 'user: "What is 6 times 7?"'), (.26, "model asks for a tool: multiply(a=6, b=7)"), (.5, "tool result: 42"),
          (.73, 'model: "6 times 7 is 42."  no tool call  →  END'))
    s.render()


def ghost(s, x, z, start, end=.98, y=1.0):
    s.box(lambda t: (x, y + .07 * math.sin(4 * math.pi * t), z, .8, .2, .5, .85 * fade_in((start, end))(t)), SKY)


def persistence():
    s = Scene("08-persistence", "step_2 crashes; the graph resumes from the saved checkpoint without repeating step_1", dur=14, frames=84)
    s.ends(0, 10)
    s.station("step_1", 2.9)
    s.station("step_2", 7, alarm=((.42, .56),))
    s.track("START", "step_1", "step_2", "END")
    mid = (4.95, 0, 0)
    s.train((.02, "START"), (.07, "START"), (.17, "step_1"), (.24, "step_1"), (.38, "step_2"), (.47, "step_2"))
    s.train((.6, (4.95, .9, 0)), (.66, mid), (.67, mid), (.76, "step_2"), (.82, "step_2"), (.92, "END"), (.97, "END"))
    ghost(s, 4.95, 0, .26)
    s.hud((0, 'invoke({"input": "start"}, config)'), (.26, "step_1 finished  →  checkpoint saved"),
          (.42, "step_2 raised RuntimeError: server is down"), (.58, "invoke(None, config)  →  resume from the checkpoint"),
          (.78, "step_2 finished. step_1 did not run again."))
    s.render()


def hitl():
    s = Scene("09-human-in-the-loop", "The graph stops at human_review until a person answers", dur=12)
    s.ends(0, 9.6)
    s.station("write_post", 3)
    s.station("human_review", 6.4, alarm=((.42, .68),), size=1.5)
    s.track("START", "write_post", "human_review", "END")
    s.train((.02, "START"), (.07, "START"), (.18, "write_post"), (.27, "write_post"), (.4, "human_review"),
            (.74, "human_review"), (.88, "END"), (.96, "END"))
    s.box(lambda t: (7.7, 0, 1, .12, 1.0, .12, 1), "#8491AB")
    s.box(lambda t: (7.7, 1.0, 1, .4, .4, .4, 1 if t < .68 else 0), RED)
    s.box(lambda t: (7.7, 1.0, 1, .4, .4, .4, 0 if t < .68 else 1), GREEN)
    s.hud((0, 'topic = "learning LangGraph"'), (.22, "post written"), (.42, 'interrupt({"question": "Publish this post?"})  waiting...'),
          (.68, 'Command(resume="yes")'), (.8, 'status = "published"'))
    s.render()


def time_travel():
    s = Scene("10-time-travel", "Going back to an old checkpoint and running again with a different topic", dur=16, frames=96, yaw=-10, sway=9, pitch=48)
    s.ends(0, 10.4)
    s.station("generate_joke", 4)
    s.station("explain", 7.4)
    show = fade_in((.52, .99))
    s.station("generate_joke ", 4, 2.6, show=show, below=True)
    s.station("explain ", 7.4, 2.6, show=show, below=True)
    s.track("START", "generate_joke", "explain", "END")
    save = (1.9, 0, 0)
    s.track(save, "generate_joke ", "explain ", show=show)
    ghost(s, 1.9, -1.2, .09, y=.4)
    ghost(s, 5.7, -1.2, .24, y=.4)
    ghost(s, 8.95, -1.2, .37, y=.4)
    s.train((.01, "START"), (.05, "START"), (.16, "generate_joke"), (.21, "generate_joke"), (.3, "explain"), (.35, "explain"), (.43, "END"), (.47, "END"))
    s.train((.53, (1.9, .6, -1.2)), (.59, save), (.6, save), (.71, "generate_joke "), (.77, "generate_joke "), (.87, "explain "), (.96, "explain "), color=GREEN)
    s.hud((0, 'topic = "pizza"'), (.1, 'topic = "pizza"   a checkpoint is saved after every step'),
          (.5, 'update_state(old_checkpoint, {"topic": "samosa"})'), (.64, 'topic = "samosa"   new branch, old history is kept'))
    s.render()


def memory():
    s = Scene("11-memory-store", "Two separate threads share one long-term store", dur=13, frames=84, yaw=-10, sway=9, pitch=48)
    s.station("thread 1", 0, -1.7, size=1.1)
    s.station("chat_node", 4, -1.7)
    s.station("store", 7.6, 0, size=1.6, color="#6A5A3A", lift=1.5)
    s.station("thread 2", 0, 1.7, size=1.1, below=True)
    s.station("chat_node ", 4, 1.7, below=True)
    s.track("thread 1", "chat_node")
    s.track("thread 2", "chat_node ")
    s.train((.03, "thread 1"), (.08, "thread 1"), (.22, "chat_node"), (.46, "chat_node"))
    s.train((.5, "thread 2"), (.55, "thread 2"), (.68, "chat_node "), (.96, "chat_node "), color=SKY)

    def fact(t):
        k, j = ease(max(0, min(1, (t - .28) / .12))), ease(max(0, min(1, (t - .74) / .1)))
        x, z = lerp(lerp(4, 7.6, k), 4, j), lerp(lerp(-1.7, 0, k), 1.7, j)
        arc = math.sin(math.pi * k) * .7 + math.sin(math.pi * j) * .7
        return x, .14 + arc + (.6 if j == 1 or k == 0 else 0), z, .45, .4, .45, fade_in((.26, .97))(t)
    s.box(lambda t: (7.6, .14, 0, .45, .4, .45, fade_in((.4, .97))(t)), GREEN)
    s.box(fact, GREEN)
    s.hud((0, 'thread 1: "I am vegetarian"'), (.28, 'store.put(("users", "rahul"), "diet", {"value": "vegetarian"})'),
          (.5, 'thread 2: "Suggest a dinner"   (new, empty chat)'), (.74, 'store.get(("users", "rahul"), "diet")  →  vegetarian'))
    s.render()


def streaming():
    s = Scene("12-streaming", "Tokens leave chat_node one by one while the node is still running", dur=11, yaw=-10, sway=9, pitch=48)
    s.ends(0, 8)
    s.station("chat_node", 4, 0, size=1.5)
    s.station("your app", 4, 3, size=1.7, color="#6A5A3A", below=True)
    s.track("START", "chat_node", "END")
    s.train((.02, "START"), (.07, "START"), (.2, "chat_node"), (.78, "chat_node"), (.9, "END"), (.97, "END"))
    for i in range(5):
        a = .26 + i * .1

        def token(t, a=a, i=i):
            k = max(0, min(1, (t - a) / .12))
            return 4 + (i - 2) * .32 * k, .5 - .36 * k + math.sin(math.pi * k) * .6, lerp(.4, 3.4, k), .24, .24, .24, fade_in((a, .97))(t)
        s.box(token, GREEN)
    words = ["Graphs", " make", " agents", " easy to", " follow."]
    s.hud((0, ""), *[(.36 + i * .1, "".join(words[:i + 1])) for i in range(5)])
    s.render()


def subgraph():
    s = Scene("13-subgraph", "A whole graph runs as one node inside a parent graph", dur=13, frames=84)
    s.ends(0, 10.4)
    s.station("research", 5.2, 0, label="research (a compiled graph)", size=5.2, depth=2.6, lift=2.4, lit="#2B7A68")
    s.station("search", 3.9, .2, y=.14, size=1.1, color="#7D93BF", lift=1.05)
    s.station("summarize", 6.5, .2, y=.14, size=1.1, color="#7D93BF", lift=1.05)
    s.track("START", (2.6, 0, 0))
    s.track((7.8, 0, 0), "END")
    s.train((.02, "START"), (.08, "START"), (.27, "search"), (.4, "search"), (.55, "summarize"), (.68, "summarize"), (.87, "END"), (.96, "END"))
    s.hud((0, "parent graph: START"), (.2, "parent node research is running  →  inner node: search"),
          (.48, "parent node research is running  →  inner node: summarize"), (.76, "the result goes back to the parent state"))
    s.render()


def send():
    s = Scene("14-send-map-reduce", "Send starts one worker for each subject at run time", dur=13, frames=84, yaw=-10, sway=9, pitch=48)
    s.ends(0, 12.4)
    s.station("plan", 2.7)
    show = fade_in((.24, .97))
    for i in range(3):
        s.station(f"worker {i + 1}", 6.2, (i - 1) * 2.3, label="write_joke", show=show, size=1.15, below=i == 2)
    s.station("combine", 9.8)
    s.track("START", "plan")
    s.track("combine", "END")
    for i in range(3):
        w = f"worker {i + 1}"
        s.track("plan", w, "combine", show=show)
        tail = ((.79, "combine"), (.9, "END"), (.97, "END")) if i == 1 else ((.71, "combine"),)
        s.train(*(((.02, "START"), (.06, "START"), (.17, "plan")) if i == 1 else ((.28, "plan"),)),
                (.3, "plan"), (.46, w), (.56, w), (.7, "combine"), *tail, color=(SKY, AMBER, GREEN)[i])
    s.hud((0, 'subjects = ["cats", "trains", "pizza"]'), (.24, '[Send("write_joke", {"subject": s}) for s in subjects]'),
          (.48, "three copies of write_joke run in parallel"), (.7, "a reducer joins the three results"))
    s.render()


if __name__ == "__main__":
    for scene in (hero, core, sequential, parallel, conditional, loop, reducers, agent, persistence, hitl,
                  time_travel, memory, streaming, subgraph, send):
        scene()
