# V2 Part D trigger templates — blanks, not decisions

These templates are deliberately unsigned and unscheduled. Blank fields must be
filled by the owner; an agent must not invent a budget, model, date, or approval.

## Frontier reader deferred (template)

| Stage | What was tried and why | Evidence | Decision / learning |
|---|---|---|---|
| v2 Part D | Not run: no owner-approved paid model budget | `docs/DESIGN-V2.md` frontier-reader rows | Trigger: run when budget `<USD amount>` is approved for model `<owner-chosen model>` on `<date>`; price source `<provider price URL>` read on `<access date>`; artifact will be `results/v2/frontier_reader.json` |

## k≥20 semantic-gate re-measure deferred (template)

| Stage | What was tried and why | Evidence | Decision / learning |
|---|---|---|---|
| v2 Part D | Not run: no owner-approved paid model budget | `docs/DESIGN-V2.md` gate-stability rows | Trigger: run when budget `<USD amount>` is approved for model `<owner-chosen model>` on `<date>`; artifact will be `results/v2/gate_stability.json` |
