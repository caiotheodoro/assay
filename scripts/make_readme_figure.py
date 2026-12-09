#!/usr/bin/env python3
"""Draw the README's mark, hero and results figure. Standard library only.

    python scripts/make_readme_figure.py

Writes six SVGs into `docs/assets/`, a light and a dark file of each:

  mark-*.svg      four hallmark punches; no data
  hero-*.svg      one tile per environment in `results/gate_policy.json`:
                  punched if `assay audit --fail-on defect` stops it
  fig-arms-*.svg  every arm in `results/intervals.json`: expected loss and
                  its bootstrap interval, on a log axis

Nothing in the hero or the figure is typed here. The tile counts, the arm
names, the points, the interval ends and the axis decades are all read or
computed from those two files, so a rerun after either file changes redraws
the pictures and nothing has to be remembered. The gate measurement is post
hoc and in-sample, and this script does not make it less so.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets"
GATE = ROOT / "results" / "gate_policy.json"
INTERVALS = ROOT / "results" / "intervals.json"

# A tone ladder and one accent, ochre, with a value of each per ground.
# docs/assets/brand.md says what each is for. `rule` and `line` are the two
# stroke weights; light strokes on a dark ground read heavier, so they are thinner.
PALETTE = {
    "light": {"ink": "#111111", "mass": "#d9d8cb", "muted": "#666660", "accent": "#b07a12", "rule": 1.5, "line": 3.0},
    "dark": {"ink": "#fffff5", "mass": "#2f3742", "muted": "#9a9a90", "accent": "#d9a441", "rule": 1.35, "line": 2.7},
}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"

# The four words in the hero, as outlines of Satoshi Medium at 100 units
# (lowercase, tracking -0.04em). The font is not in this repository and is not
# needed to run this: `word: (advance width, path data)`. In the same units, from
# the top of the line box: where the ascenders start, the baseline, the x-height.
ASCENDER, BASELINE, X_HEIGHT = 0.274, 1.01, 0.489
WORDS = json.loads((ROOT / "scripts" / "readme_figure_paths.json").read_text())


def n(value: float) -> str:
    """A coordinate, without a trailing `.0`."""
    return f"{value:.2f}".rstrip("0").rstrip(".")


# -- the one primitive: a struck tile ------------------------------------------


def disc(cx: float, cy: float, r: float) -> str:
    """Path data for a circle: the punch."""
    return f"M{n(cx - r)} {n(cy)}A{n(r)} {n(r)} 0 1 0 {n(cx + r)} {n(cy)}A{n(r)} {n(r)} 0 1 0 {n(cx - r)} {n(cy)}Z"


def tile(x: float, y: float, size: float, cut: str | None = None) -> str:
    """Path data for a clipped-corner tile, with an optional punched cutout.

    Drawn with `fill-rule="evenodd"`, so the cutout is a hole and the ground
    shows through it.
    """
    c = size * 0.16
    d = (
        f"M{n(x + c)} {n(y)}H{n(x + size - c)}L{n(x + size)} {n(y + c)}V{n(y + size - c)}"
        f"L{n(x + size - c)} {n(y + size)}H{n(x + c)}L{n(x)} {n(y + size - c)}V{n(y + c)}Z"
    )
    cx, cy = x + size / 2, y + size / 2
    if cut == "circle":
        d += disc(cx, cy, size * 0.25)
    elif cut == "diamond":
        r = size * 0.3
        d += f"M{n(cx)} {n(cy - r)}L{n(cx + r)} {n(cy)}L{n(cx)} {n(cy + r)}L{n(cx - r)} {n(cy)}Z"
    elif cut == "shield":
        w, h = size * 0.23, size * 0.27
        d += (
            f"M{n(cx - w)} {n(cy - h)}H{n(cx + w)}V{n(cy + h * 0.15)}"
            f"L{n(cx)} {n(cy + h)}L{n(cx - w)} {n(cy + h * 0.15)}Z"
        )
    return d


def word(text: str, x: float, y: float, size: float, fill: str, anchor: str = "start") -> str:
    """An outlined word whose line box starts at `y`; returns the element."""
    width, d = WORDS[text]
    scale = size / 100
    if anchor == "end":
        x -= width * scale
    return f'<path fill="{fill}" transform="translate({n(x)} {n(y)}) scale({n(scale)})" d="{d}"/>'


def svg(width: float, height: float, title: str, body: list[str]) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n(width)} {n(height)}" role="img">'
        f"<title>{title}</title>\n" + "\n".join(body) + "\n</svg>\n"
    )


# -- mark ------------------------------------------------------------------------


def mark(theme: str) -> str:
    p = PALETTE[theme]
    size, gap = 29.0, 6.0
    step = size + gap
    struck = tile(0, 0, size, "circle") + tile(step, 0, size, "diamond") + tile(0, step, size, "shield")
    body = [
        f'<path fill="{p["ink"]}" fill-rule="evenodd" d="{struck}"/>',
        f'<path fill="{p["accent"]}" d="{tile(step, step, size)}"/>',
    ]
    return svg(2 * size + gap, 2 * size + gap, "Assay", body)


# -- hero ------------------------------------------------------------------------


def gate_rows(gate: dict, policy: str = "defect") -> tuple[list[bool], list[bool]]:
    """`stopped?` per environment, defective ones and healthy ones apart.

    Defective is the artifact's own label: at least one planted defect class.
    Stopped is a nonzero exit code under `policy`. Stopped tiles sort first so
    the ones let through sit together at the end of each group.
    """
    defective, healthy = [], []
    for row in gate["per_env"].values():
        (defective if row["planted"] else healthy).append(row["exit_code"][policy] != 0)
    block = gate["all"]["policies"][policy]
    assert (sum(defective), len(defective)) == (block["blocked_defective"]["k"], block["blocked_defective"]["n"])
    assert (sum(healthy), len(healthy)) == (block["blocked_healthy"]["k"], block["blocked_healthy"]["n"])
    return sorted(defective, reverse=True), sorted(healthy, reverse=True)


def hero(theme: str, gate: dict) -> str:
    """A table of tiles: a column of row labels, then twelve columns of tiles.

    Every tile is the same quiet tone, so the picture is carried by the punches:
    ink where a defective environment is stopped, the accent where a healthy
    one is. The legend sits on the tile columns and all four words are one size.
    """
    p = PALETTE[theme]
    defective, healthy = gate_rows(gate)
    width, side, top = 880.0, 32.0, 30.0
    per_row, size, gap, group_gap = 12, 46.0, 13.0, 26.0
    step = size + gap
    grid = width - side - (per_row * size + (per_row - 1) * gap)
    label = 26.0

    tiles, punches = "", {"ink": "", "accent": ""}

    def place(x: float, y: float, s: float, stopped: bool, tone: str) -> None:
        nonlocal tiles
        tiles += tile(x, y, s)
        if stopped:
            punches[tone] += disc(x + s / 2, y + s / 2, s * 0.25)

    # Legend: each key starts on a tile column and is as tall as its word, from
    # ascender to descender. The two words share one baseline.
    words = []
    line = top - ASCENDER * label
    baseline = line + BASELINE * label
    x = grid
    for text, stopped in (("stopped", True), ("let through", False)):
        place(x, baseline - (X_HEIGHT + 1) * label / 2, label, stopped, "ink")
        words.append(word(text, x + label + 10, line, label, p["muted"]))
        end = x + label + 10 + WORDS[text][0] * label / 100
        x = grid + math.ceil((end + 20 - grid) / step) * step

    # Rows: the label is centred on the first row of its own tiles.
    y = round(baseline + 30)
    for text, flags, tone in (("defective", defective, "ink"), ("healthy", healthy, "accent")):
        middle = y + size / 2 + X_HEIGHT * label / 2
        words.append(word(text, side, middle - BASELINE * label, label, p["ink"]))
        for i, stopped in enumerate(flags):
            place(grid + (i % per_row) * step, y + (i // per_row) * step, size, stopped, tone)
        y += math.ceil(len(flags) / per_row) * step - gap + group_gap

    body = [f'<path fill="{p["mass"]}" d="{tiles}"/>']
    body += [f'<path fill="{p[tone]}" d="{d}"/>' for tone, d in punches.items() if d]
    body += words
    title = (
        "One tile per environment in the shipped corpus, defective and healthy apart. "
        "A punched tile is one the gate stops; a blank tile is one it lets through."
    )
    return svg(width, y - group_gap + top, title, body)


# -- figure ----------------------------------------------------------------------


def figure(theme: str, intervals: dict) -> str:
    p = PALETTE[theme]
    arms = intervals["arms"]
    level = next(k for k in next(iter(arms.values()))["expected_loss"] if k.startswith("ci"))
    rows = sorted(
        ((name, arm["expected_loss"]["point"], arm["expected_loss"][level]) for name, arm in arms.items()),
        key=lambda r: -r[1],
    )
    lo = min(ci[0] for _, _, ci in rows)
    hi = max(ci[1] for _, _, ci in rows)
    d0, d1 = math.log10(lo) - 0.12, math.log10(hi) + 0.06
    width, left, right, pitch, text = 880.0, 262.0, 782.0, 36.0, 23

    def x_of(value: float) -> float:
        return left + (math.log10(value) - d0) / (d1 - d0) * (right - left)

    base = 12 + len(rows) * pitch
    body = [f'<g font-family="{FONT}" font-size="{text}">']
    for decade in range(math.ceil(d0), math.floor(d1) + 1):
        x = x_of(10**decade)
        body.append(f'<path d="M{n(x)} 4V{n(base)}" stroke="{p["mass"]}" stroke-width="{n(p["rule"])}"/>')
        body.append(f'<text x="{n(x)}" y="{n(base + 28)}" text-anchor="middle" fill="{p["muted"]}">{10**decade}</text>')
    # Assay's own arms: accent marks, ink words. Every other arm is muted.
    for i, (name, point, ci) in enumerate(rows):
        y = 12 + pitch / 2 + i * pitch
        ours = name.startswith("assay")
        colour, ink = (p["accent"], p["ink"]) if ours else (p["muted"], p["muted"])
        x0, x1 = x_of(ci[0]), x_of(ci[1])
        body.append(f'<text x="0" y="{n(y + 8)}" fill="{ink}">{name}</text>')
        body.append(
            f'<path d="M{n(x0)} {n(y)}H{n(x1)}M{n(x0)} {n(y - 8)}v16M{n(x1)} {n(y - 8)}v16" '
            f'stroke="{colour}" stroke-width="{n(p["line"])}" fill="none"/>'
        )
        body.append(f'<circle cx="{n(x_of(point))}" cy="{n(y)}" r="6" fill="{colour}"/>')
        body.append(f'<text x="{n(width)}" y="{n(y + 8)}" text-anchor="end" fill="{ink}">{point}</text>')
    note = f"expected loss under {intervals['cost_profile']}, log scale; line is the {level[2:]}% interval"
    body.append(f'<text x="0" y="{n(base + 64)}" fill="{p["muted"]}">{note}</text>')
    body.append("</g>")
    title = f"Expected loss of each arm under the {intervals['cost_profile']} profile, with its {level[2:]}% interval"
    return svg(width, base + 74, title, body)


def main() -> None:
    gate = json.loads(GATE.read_text())
    intervals = json.loads(INTERVALS.read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    for theme in PALETTE:
        (OUT / f"mark-{theme}.svg").write_text(mark(theme))
        (OUT / f"hero-{theme}.svg").write_text(hero(theme, gate))
        (OUT / f"fig-arms-{theme}.svg").write_text(figure(theme, intervals))
    print(f"wrote {OUT.relative_to(ROOT)}/{{mark,hero,fig-arms}}-{{light,dark}}.svg")


if __name__ == "__main__":
    main()
