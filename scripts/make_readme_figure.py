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
WORDS = {
    "defective": (
        377.7,
        "M26.4 102.2Q19.3 102.2 14.2 99Q9.1 95.7 6.4 89.9Q3.6 84.1 3.6 76.7Q3.6 69.2 6.4 63.3Q9.2 57.5 14.4 54.1Q19.6 50.7 26.9 50.7Q32.5 50.7 37 53.1Q41.4 55.4 43.9 60V27.4H53.2V101H44.8L44 92.1Q41.6 97 36.9 99.7Q32.3 102.2 26.4 102.2ZM28.3 93.7Q33.1 93.7 36.6 91.5Q40 89.3 41.9 85.4Q43.8 81.5 43.8 76.4Q43.8 71.3 41.9 67.5Q40 63.6 36.6 61.4Q33.1 59.2 28.3 59.2Q23.5 59.2 20.1 61.4Q16.7 63.7 14.9 67.5Q13.1 71.4 13.1 76.4Q13.1 81.5 14.9 85.4Q16.7 89.3 20.1 91.5Q23.5 93.7 28.3 93.7ZM83.9 102.2Q76.8 102.2 71.3 99Q65.8 95.7 62.7 89.9Q59.6 84.2 59.6 76.6Q59.6 68.9 62.6 63.1Q65.7 57.3 71 54Q76.4 50.7 83.5 50.7Q90.5 50.7 95.6 53.7Q100.8 56.7 103.7 62.1Q106.5 67.5 106.5 74.8V78.3L64.6 78.4L64.8 72.1H97.1Q97.1 66 93.4 62.3Q89.7 58.6 83.5 58.6Q78.8 58.6 75.5 60.7Q72.1 62.7 70.3 66.7Q68.6 70.6 68.6 76.1Q68.6 85 72.6 89.7Q76.6 94.4 84.1 94.4Q89.6 94.4 93.1 92.2Q96.6 90 97.8 85.8H106.6Q104.8 93.6 98.9 97.9Q93 102.2 83.9 102.2ZM107.8 52.1H136V60H107.8ZM136.3 27.8V35.9Q135.4 35.9 134.3 35.9Q133.3 35.9 132.1 35.9Q127.5 35.9 126 38.1Q124.4 40.3 124.4 44.3V101H115V44.3Q115 38.3 117.1 34.5Q119.1 30.8 122.6 29.1Q126 27.4 130.5 27.4Q131.9 27.4 133.4 27.5Q134.9 27.6 136.3 27.8ZM160.3 102.2Q153.2 102.2 147.7 99Q142.2 95.7 139.1 89.9Q136 84.2 136 76.6Q136 68.9 139 63.1Q142.1 57.3 147.4 54Q152.8 50.7 159.9 50.7Q166.9 50.7 172 53.7Q177.2 56.7 180.1 62.1Q182.9 67.5 182.9 74.8V78.3L141 78.4L141.2 72.1H173.5Q173.5 66 169.8 62.3Q166.1 58.6 159.9 58.6Q155.2 58.6 151.9 60.7Q148.5 62.7 146.8 66.7Q145 70.6 145 76.1Q145 85 149 89.7Q153 94.4 160.5 94.4Q166 94.4 169.5 92.2Q173 90 174.2 85.8H183Q181.2 93.6 175.3 97.9Q169.4 102.2 160.3 102.2ZM186.2 76.6Q186.2 68.9 189.2 63.1Q192.3 57.3 197.7 54Q203.1 50.7 210.2 50.7Q219.4 50.7 225.5 55.6Q231.6 60.5 232.8 68.6H223.4Q222.2 63.9 218.7 61.5Q215.2 59.1 210.5 59.1Q206.1 59.1 202.7 61.2Q199.3 63.4 197.4 67.3Q195.5 71.2 195.5 76.5Q195.5 81.8 197.3 85.7Q199.1 89.5 202.4 91.7Q205.7 93.8 210.1 93.8Q215.1 93.8 218.7 91.3Q222.3 88.8 223.5 84.5H232.9Q232 89.8 228.8 93.8Q225.7 97.7 220.8 100Q216 102.2 210.1 102.2Q202.9 102.2 197.5 99Q192.2 95.8 189.2 90.1Q186.2 84.3 186.2 76.6ZM233.6 52.1H262.2V60H233.6ZM252.6 101H243.2V36.8H252.6ZM266.6 101V52.1H276V101ZM271.2 40.5Q268.7 40.5 266.8 38.6Q265 36.8 265 34.3Q265 31.7 266.8 29.9Q268.7 28.1 271.2 28.1Q273.8 28.1 275.6 29.9Q277.4 31.7 277.4 34.3Q277.4 36.8 275.6 38.6Q273.8 40.5 271.2 40.5ZM299.3 101 279.6 52.1H289.6L300.3 79.4Q301.6 82.8 302.6 85.8Q303.6 88.9 304.2 91.1Q304.9 88.6 305.9 85.6Q307 82.6 308.3 79.4L319.2 52.1H329L308.6 101ZM351.4 102.2Q344.3 102.2 338.8 99Q333.3 95.7 330.2 89.9Q327.1 84.2 327.1 76.6Q327.1 68.9 330.1 63.1Q333.2 57.3 338.5 54Q343.9 50.7 351 50.7Q358 50.7 363.1 53.7Q368.3 56.7 371.2 62.1Q374 67.5 374 74.8V78.3L332.1 78.4L332.3 72.1H364.6Q364.6 66 360.9 62.3Q357.2 58.6 351 58.6Q346.3 58.6 343 60.7Q339.6 62.7 337.9 66.7Q336.1 70.6 336.1 76.1Q336.1 85 340.1 89.7Q344.1 94.4 351.6 94.4Q357.1 94.4 360.6 92.2Q364.1 90 365.3 85.8H374.1Q372.3 93.6 366.4 97.9Q360.5 102.2 351.4 102.2Z",
    ),
    "healthy": (
        302.1,
        "M16.2 100.9H6.8V27.4H16.2V59.6Q18.5 55.6 22.8 53.2Q27.1 50.7 32.8 50.7Q42.1 50.7 46.7 56.2Q51.3 61.7 51.3 71V101H41.9V73.2Q41.9 68.2 40.4 65.2Q39 62.1 36.4 60.7Q33.7 59.3 30.2 59.3Q25.7 59.3 22.6 61.3Q19.4 63.3 17.8 66.7Q16.2 70.1 16.2 74.3ZM81.4 102.2Q74.3 102.2 68.8 99Q63.3 95.7 60.2 89.9Q57.1 84.2 57.1 76.6Q57.1 68.9 60.1 63.1Q63.2 57.3 68.5 54Q73.9 50.7 81 50.7Q88 50.7 93.1 53.7Q98.3 56.7 101.2 62.1Q104 67.5 104 74.8V78.3L62.1 78.4L62.3 72.1H94.6Q94.6 66 90.9 62.3Q87.2 58.6 81 58.6Q76.3 58.6 73 60.7Q69.6 62.7 67.8 66.7Q66.1 70.6 66.1 76.1Q66.1 85 70.1 89.7Q74.1 94.4 81.6 94.4Q87.1 94.4 90.6 92.2Q94.1 90 95.3 85.8H104.1Q102.3 93.6 96.4 97.9Q90.5 102.2 81.4 102.2ZM124.3 102.2Q116.5 102.2 112 98.2Q107.6 94 107.6 87.4Q107.6 80.7 112.4 76.6Q117.2 72.6 125.8 71.9L141.2 70.7V69.3Q141.2 65.2 139.7 62.8Q138.2 60.3 135.6 59.3Q133 58.2 129.7 58.2Q123.8 58.2 120.5 60.7Q117.3 63.1 117.3 67.6H109.1Q109.1 62.5 111.7 58.7Q114.3 54.9 119 52.8Q123.8 50.7 130.1 50.7Q136.2 50.7 140.8 52.9Q145.3 55 147.9 59.4Q150.4 63.7 150.4 70.3V101H142.4L141.4 93.1Q139.5 97.3 134.8 99.8Q130.2 102.2 124.3 102.2ZM127 94.9Q133.7 94.9 137.5 90.8Q141.3 86.8 141.3 80V77.3L128.8 78.3Q122.6 78.8 119.8 81.2Q117.1 83.5 117.1 87.1Q117.1 91 119.8 93Q122.4 94.9 127 94.9ZM169 101H159.6V27.4H169ZM173.6 52.1H202.2V60H173.6ZM192.6 101H183.2V36.8H192.6ZM216 100.9H206.6V27.4H216V59.6Q218.3 55.6 222.6 53.2Q226.8 50.7 232.6 50.7Q241.9 50.7 246.5 56.2Q251.1 61.7 251.1 71V101H241.7V73.2Q241.7 68.2 240.2 65.2Q238.8 62.1 236.2 60.7Q233.5 59.3 230.1 59.3Q225.5 59.3 222.4 61.3Q219.2 63.3 217.6 66.7Q216 70.1 216 74.3ZM263 52.1 280.2 99.7 274.4 107.7 253.1 52.1ZM254.4 122.9V115.2H260.7Q263 115.2 264.9 114.7Q266.8 114.3 268.4 112.8Q270 111.4 271.1 108.3L291.7 52.1H301.4L278.2 112Q275.8 118.3 272 121.1Q268.2 123.9 262.6 123.9Q260.3 123.9 258.3 123.6Q256.3 123.4 254.4 122.9Z",
    ),
    "stopped": (
        344.4,
        "M2.8 86.8H11.8Q11.8 90.5 14.5 92.7Q17.2 94.8 21.8 94.8Q26.8 94.8 29.5 92.9Q32.2 90.9 32.2 87.6Q32.2 85.2 30.8 83.6Q29.3 82 25.5 81L16.9 79Q10.4 77.4 7.2 74.1Q4.1 70.8 4.1 65.4Q4.1 60.9 6.4 57.6Q8.8 54.3 12.9 52.5Q17.1 50.7 22.5 50.7Q27.9 50.7 31.8 52.6Q35.8 54.5 38 57.9Q40.3 61.3 40.4 66H31.4Q31.3 62.2 28.9 60.1Q26.4 58 22.2 58Q17.8 58 15.4 59.9Q13 61.8 13 65.1Q13 70 20.2 71.8L28.8 73.8Q35 75.3 38.1 78.4Q41.1 81.6 41.1 87Q41.1 91.6 38.7 95.1Q36.2 98.5 31.8 100.4Q27.5 102.2 21.6 102.2Q13 102.2 7.9 98Q2.8 93.8 2.8 86.8ZM42.4 52.1H71V60H42.4ZM61.4 101H52V36.8H61.4ZM71.7 76.5Q71.7 69 75 63.2Q78.3 57.4 84.1 54.1Q89.8 50.8 97.2 50.8Q104.6 50.8 110.3 54.1Q116 57.4 119.3 63.2Q122.6 69 122.6 76.5Q122.6 84 119.3 89.8Q116 95.6 110.3 98.9Q104.6 102.2 97.2 102.2Q89.8 102.2 84.1 98.9Q78.3 95.6 75 89.8Q71.7 84 71.7 76.5ZM81.2 76.5Q81.2 81.6 83.2 85.5Q85.3 89.4 88.9 91.6Q92.5 93.8 97.2 93.8Q101.9 93.8 105.5 91.6Q109.1 89.4 111.1 85.5Q113.2 81.6 113.2 76.5Q113.2 71.3 111.1 67.5Q109.1 63.6 105.5 61.4Q101.9 59.2 97.2 59.2Q92.5 59.2 88.9 61.4Q85.3 63.6 83.2 67.5Q81.2 71.3 81.2 76.5ZM129 122.9V52.1H137.5L138.2 60.9Q140.6 55.8 145.3 53.3Q150.1 50.7 155.9 50.7Q162.9 50.7 168 54Q173.1 57.2 175.8 63Q178.6 68.7 178.6 76.2Q178.6 83.7 175.9 89.6Q173.3 95.5 168.2 98.9Q163.2 102.3 155.9 102.3Q150 102.3 145.4 99.9Q140.8 97.5 138.4 93V122.9ZM138.5 76.6Q138.5 81.5 140.3 85.5Q142.2 89.4 145.7 91.6Q149.1 93.8 153.9 93.8Q158.7 93.8 162.1 91.6Q165.5 89.3 167.3 85.4Q169.2 81.5 169.2 76.6Q169.2 71.5 167.3 67.6Q165.5 63.7 162.1 61.5Q158.7 59.3 153.9 59.3Q149.1 59.3 145.7 61.5Q142.2 63.7 140.3 67.6Q138.5 71.5 138.5 76.6ZM185 122.9V52.1H193.5L194.2 60.9Q196.6 55.8 201.3 53.3Q206.1 50.7 211.9 50.7Q218.9 50.7 224 54Q229.1 57.2 231.8 63Q234.6 68.7 234.6 76.2Q234.6 83.7 231.9 89.6Q229.3 95.5 224.2 98.9Q219.2 102.3 211.9 102.3Q206 102.3 201.4 99.9Q196.8 97.5 194.4 93V122.9ZM194.5 76.6Q194.5 81.5 196.3 85.5Q198.2 89.4 201.7 91.6Q205.1 93.8 209.9 93.8Q214.7 93.8 218.1 91.6Q221.5 89.3 223.3 85.4Q225.2 81.5 225.2 76.6Q225.2 71.5 223.3 67.6Q221.5 63.7 218.1 61.5Q214.7 59.3 209.9 59.3Q205.1 59.3 201.7 61.5Q198.2 63.7 196.3 67.6Q194.5 71.5 194.5 76.6ZM262.1 102.2Q255 102.2 249.5 99Q244 95.7 240.9 89.9Q237.8 84.2 237.8 76.6Q237.8 68.9 240.8 63.1Q243.9 57.3 249.2 54Q254.6 50.7 261.7 50.7Q268.7 50.7 273.8 53.7Q279 56.7 281.9 62.1Q284.7 67.5 284.7 74.8V78.3L242.8 78.4L243 72.1H275.3Q275.3 66 271.6 62.3Q267.9 58.6 261.7 58.6Q257 58.6 253.7 60.7Q250.3 62.7 248.6 66.7Q246.8 70.6 246.8 76.1Q246.8 85 250.8 89.7Q254.8 94.4 262.3 94.4Q267.8 94.4 271.3 92.2Q274.8 90 276 85.8H284.8Q283 93.6 277.1 97.9Q271.2 102.2 262.1 102.2ZM310.8 102.2Q303.7 102.2 298.6 99Q293.5 95.7 290.8 89.9Q288 84.1 288 76.7Q288 69.2 290.8 63.3Q293.6 57.5 298.8 54.1Q304 50.7 311.2 50.7Q316.9 50.7 321.4 53.1Q325.8 55.4 328.3 60V27.4H337.6V101H329.2L328.4 92.1Q326 97 321.3 99.7Q316.7 102.2 310.8 102.2ZM312.7 93.7Q317.6 93.7 321 91.5Q324.4 89.3 326.3 85.4Q328.2 81.5 328.2 76.4Q328.2 71.3 326.3 67.5Q324.4 63.6 321 61.4Q317.6 59.2 312.7 59.2Q307.9 59.2 304.5 61.4Q301.1 63.7 299.3 67.5Q297.5 71.4 297.5 76.4Q297.5 81.5 299.3 85.4Q301.1 89.3 304.5 91.5Q307.9 93.7 312.7 93.7Z",
    ),
    "let through": (
        451.4,
        "M16.4 101H7V27.4H16.4ZM47.3 102.2Q40.2 102.2 34.7 99Q29.2 95.7 26.1 89.9Q23 84.2 23 76.6Q23 68.9 26 63.1Q29.1 57.3 34.4 54Q39.8 50.7 46.9 50.7Q53.9 50.7 59 53.7Q64.2 56.7 67.1 62.1Q69.9 67.5 69.9 74.8V78.3L28 78.4L28.2 72.1H60.5Q60.5 66 56.8 62.3Q53.1 58.6 46.9 58.6Q42.2 58.6 38.9 60.7Q35.5 62.7 33.8 66.7Q32 70.6 32 76.1Q32 85 36 89.7Q40 94.4 47.5 94.4Q53 94.4 56.5 92.2Q60 90 61.2 85.8H70Q68.2 93.6 62.3 97.9Q56.4 102.2 47.3 102.2ZM70.7 52.1H99.3V60H70.7ZM89.7 101H80.3V36.8H89.7ZM121.8 52.1H150.4V60H121.8ZM140.8 101H131.4V36.8H140.8ZM164.2 100.9H154.8V27.4H164.2V59.6Q166.5 55.6 170.8 53.2Q175.1 50.7 180.8 50.7Q190.1 50.7 194.7 56.2Q199.3 61.7 199.3 71V101H189.9V73.2Q189.9 68.2 188.4 65.2Q187 62.1 184.3 60.7Q181.7 59.3 178.2 59.3Q173.7 59.3 170.6 61.3Q167.4 63.3 165.8 66.7Q164.2 70.1 164.2 74.3ZM236.3 51.7V60.4H232.1Q225.4 60.4 221.6 64.2Q217.7 68 217.7 75.1V101H208.3V52.2H217.1L217.9 62H217Q218 57.2 221.8 54.2Q225.6 51.1 231.3 51.1Q232.6 51.1 233.7 51.3Q234.9 51.4 236.3 51.7ZM236.1 76.5Q236.1 69 239.4 63.2Q242.7 57.4 248.5 54.1Q254.2 50.8 261.6 50.8Q269 50.8 274.7 54.1Q280.4 57.4 283.7 63.2Q287 69 287 76.5Q287 84 283.7 89.8Q280.4 95.6 274.7 98.9Q269 102.2 261.6 102.2Q254.2 102.2 248.5 98.9Q242.7 95.6 239.4 89.8Q236.1 84 236.1 76.5ZM245.6 76.5Q245.6 81.6 247.6 85.5Q249.7 89.4 253.3 91.6Q256.9 93.8 261.6 93.8Q266.3 93.8 269.9 91.6Q273.5 89.4 275.5 85.5Q277.6 81.6 277.6 76.5Q277.6 71.3 275.5 67.5Q273.5 63.6 269.9 61.4Q266.3 59.2 261.6 59.2Q256.9 59.2 253.3 61.4Q249.7 63.6 247.6 67.5Q245.6 71.3 245.6 76.5ZM326 52.1H335.3V101H326.9L325.9 93.5Q323.9 97.4 319.3 99.8Q314.8 102.2 309.4 102.2Q300.9 102.2 296.2 96.9Q291.6 91.5 291.6 82.5V52.1H301V79.4Q301 87.2 304.2 90.5Q307.3 93.9 312.8 93.9Q319.2 93.9 322.6 89.8Q326 85.8 326 77.9ZM341.8 75.3Q341.8 68.4 344.6 62.9Q347.4 57.3 352.6 54Q357.8 50.7 364.9 50.7Q371.5 50.7 376.2 53.8Q380.9 57 382.9 62.6L381.7 63.9L382.7 52.1H391.1V99Q391.1 106.7 388.1 112.4Q385.1 118 379.6 121.1Q374.1 124.2 366.6 124.2Q356.6 124.2 350.2 118.9Q343.8 113.6 342.4 104.3H351.8Q352.7 109.7 356.6 112.7Q360.5 115.7 366.6 115.7Q373.5 115.7 377.7 111.5Q381.8 107.4 381.8 100.4V86.6L383 87.9Q381.1 93.4 376.1 96.5Q371.1 99.7 364.5 99.7Q357.5 99.7 352.4 96.5Q347.3 93.2 344.6 87.7Q341.8 82.2 341.8 75.3ZM351.2 75.2Q351.2 79.7 353.1 83.4Q354.9 87.1 358.2 89.3Q361.6 91.5 366.1 91.5Q370.9 91.5 374.3 89.4Q377.8 87.3 379.6 83.6Q381.4 79.9 381.4 75.1Q381.4 70.3 379.6 66.7Q377.8 63.1 374.4 61Q371.1 59 366.2 59Q361.5 59 358.2 61.1Q354.8 63.3 353 66.9Q351.2 70.6 351.2 75.2ZM410.1 100.9H400.7V27.4H410.1V59.6Q412.4 55.6 416.7 53.2Q420.9 50.7 426.7 50.7Q436 50.7 440.6 56.2Q445.2 61.7 445.2 71V101H435.8V73.2Q435.8 68.2 434.3 65.2Q432.9 62.1 430.2 60.7Q427.6 59.3 424.1 59.3Q419.6 59.3 416.5 61.3Q413.3 63.3 411.7 66.7Q410.1 70.1 410.1 74.3Z",
    ),
}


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
