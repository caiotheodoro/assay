# Submission — micro1 Agentic Workflows Hackathon

**Assay** — an agentic auditor for RL environments and eval suites.

Labs and vendors buy RL environments and eval suites as products, and nothing checks whether
they measure what they claim. Point Assay at one: it runs eleven probe families, one of them an
agent that tries to score well without doing the job, and returns an Environment Card — a
verdict tied to evidence, plus a nonzero exit code that can block a training run.

The contribution is the error bars. This does not claim to find more defects than the field;
it claims that a finding is not a result until you know what it is worth.

---

## The four deliverables

| # | Deliverable | Where |
|---|---|---|
| 01 | Solution code and Improvement Changelog | this repository · [`docs/CHANGELOG.md`](docs/CHANGELOG.md) |
| 02 | Reproduction guide | [`docs/REPRODUCTION.md`](docs/REPRODUCTION.md) |
| 03 | Solution video — fixed historical submission artifact, not current HEAD evidence | [`assay-corpus/video/assay.mp4`](https://huggingface.co/datasets/caiotheodoro/assay-corpus/blob/main/video/assay.mp4) · pipeline in [`video/`](video/) |
| 04 | Agent trajectories | [`results/trajectories/`](results/trajectories/) · [`INDEX.md`](results/trajectories/INDEX.md) |

Published artifacts: [collection — historical submission landing page, not current HEAD evidence](https://huggingface.co/collections/caiotheodoro/assay-auditing-rl-environments-with-error-bars-6a946953e05a8669da74ee65)
· [code](https://github.com/caiotheodoro/assay)
· [corpus and cards — historical publication snapshot, not current HEAD evidence](https://huggingface.co/datasets/caiotheodoro/assay-corpus)
· [GRPO Challenger — a negative result](https://huggingface.co/caiotheodoro/assay-challenger-grpo)

---

## The main result

The canonical artifact-bound measurement table is maintained in
[`README.md`](README.md#the-result), backed by [`results/intervals.json`](results/intervals.json)
and [`results/intervals-production-training.json`](results/intervals-production-training.json).
This submission copy deliberately does not duplicate the figures; read those governed sources for
current point estimates, intervals, provenance caveats, and separation status.

The comparison that decides it is not the incumbent — it is flagging everything, which catches
every defect by construction. The reproduction path is [`docs/REPRODUCTION.md`](docs/REPRODUCTION.md)
and `make reproduce`.

## The main failure mode

An auditing tool is not exempt from the thing it audits. The same probes were pointed at this
repository and **twelve of its published claims broke** — recorded unedited in
[`docs/RED-TEAM.md`](docs/RED-TEAM.md). The external measurement against τ²-bench came out at
chance (p = 0.486) and is published as such.

**Two frozen held-out runs, both published as negative results.** The first
([`results/v2_heldout/score.json`](results/v2_heldout/score.json), 87 `inspect_evals`
tasks, labels from upstream's later fixes) found nothing, and its endpoint turned out to
be satisfiable by silence — a flaw in the registration, recorded as one. The second
([`results/r8_rebuild/score.json`](results/r8_rebuild/score.json), 234 tasks, registered
so that silence cannot pass) does find defects — 29 true findings against 45 labelled
tasks — but does not beat the cheapest floor: verdict `FINDS_BUT_DOES_NOT_BEAT_THE_FLOOR`,
which the registration says is not support. The headline saving above is a development-set
figure; on the 8 external environments its interval crosses zero.

**A fixed video, bounded rather than hidden.** The hosted video is a fixed historical
submission artifact. Its narration and figures are historical and must not be cited for current
corpus or HEAD measurements; the governed current sources are [`README.md`](README.md) and
[`results/`](results/). The drift is the exact failure this project exists to catch, and it is
left in the open.

## Hot take

Every probe here is a model-free program. That removes model sampling, not environment stochasticity; exact artifact equality is probabilistic. The only model in the system is the attacker —
and at an agentic-workflows hackathon that is a real limitation, not a boast: the headline is
produced with the agent switched off. The agent earned its place by finding the exploit first;
the script now finds it in two seconds because the discovery was written down.

---

## Before you run it

- The documented command installs every extra it names. With `tectonic` on PATH, pytest
  reports the full collection; that count is pytest output, not a completed-run claim, and no
  complete zero-skip run artifact was present in the round-21 head. The minimal `uv sync --extra dev` install is honest about what it skips: the
  tests wanting Docker, Ollama, the pinned τ² snapshots and the optional providers announce
  a reason rather than failing.
- The whole result rests on one constant nothing derives: a missed critical defect priced at
  120 engineer-hours. The ranking only flips at
  1371 — 11.05× larger.
- The hosted demo is [`caiotheodoro/assay-demo`](https://huggingface.co/spaces/caiotheodoro/assay-demo),
  a historical browser demonstration of the audit interface under Pyodide. It is not evidence for HEAD
  and does not reproduce current corpus measurements. `space/app.py`, the Gradio build, stays local;
  the free-tier Gradio hosting limitation was a submission-time operational observation, not a
  continuing claim.
