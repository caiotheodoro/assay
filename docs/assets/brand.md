# Brand

The README's mark, hero and results figure. One script writes all six SVGs in this folder and
none is edited by hand. This note sits here, not in `docs/`, because every document at that
level is a reviewer-facing claim that `tests/test_published_claims.py` gates.

## Palette

| role | light file | dark file | used for |
|---|---|---|---|
| ink | `#111111` | `#fffff5` | the mark's struck tiles, punches, row labels, Assay's names in the figure |
| mass | `#d9d8cb` | `#2f3742` | every hero tile, the figure's gridlines |
| muted | `#666660` | `#9a9a90` | legend words, axis, every arm that is not Assay's |
| accent, ochre | `#b07a12` | `#d9a441` | the mark's unstruck tile, a healthy environment stopped, the two Assay arms |

The files carry no ground. They are drawn for `#ffffff` and `#0d1117`, where the two accents
measure 3.72:1 and 8.41:1. One accent only. No gradients, shadows or filters. The dark file is
not the light one inverted: a tile is mass in both, and only punches, words and lines are ink.

## The mark

An assay office strikes a row of small punches into metal it has tested. The primitive is one
punch: a square tile with its corners clipped by 16% of its side, and a shape cut out of it so
the ground shows through. The mark is four tiles of 29 units on a 64 unit square, 6 units apart.
Three are struck, with a circle, a diamond and a shield. The fourth is the accent and carries no
punch: the claim that could not be tested, shown as loudly as the three that were. No letters.

## The hero and the figure

The hero is the same tile, one per environment in `results/gate_policy.json`, set as a table.
A punched tile is an environment `assay audit --fail-on defect` stops and a blank tile is one
it lets through. The punch is ink on a planted defect and ochre on a healthy environment. The
four words are Satoshi Medium, lowercase, one size, stored as outlines in the script. The font
is not in this repository. The figure is a plain chart of every arm in `results/intervals.json`,
set in a system font stack. Every number on it is read from that file.

## Regenerate

`python scripts/make_readme_figure.py`, standard library only. Run it after either result file
changes and commit the six SVGs.
