# Disclosures — filed and fixed upstream

Two upstream bug reports were **filed on 2026-08-31**. Both were later fixed upstream and their issues were closed:

| Report | Recipient | Finding | Filed as | Upstream fix |
|---|---|---|---|---|
| [`inspect_evals-paws-scorer.md`](inspect_evals-paws-scorer.md) | `UKGovernmentBEIS/inspect_evals` | scorer defect found by the wild sweep | [#2331](https://github.com/UKGovernmentBEIS/inspect_evals/issues/2331) | [#2334](https://github.com/UKGovernmentBEIS/inspect_evals/pull/2334), merged 2026-09-16 |
| [`openenv-textarena-seed.md`](openenv-textarena-seed.md) | `huggingface/OpenEnv` | seed handling, pinned by a test here | [#1102](https://github.com/huggingface/OpenEnv/issues/1102) | [#1127](https://github.com/huggingface/OpenEnv/pull/1127), merged 2026-10-27 |

The two linked Markdown files preserve the reports as filed. Their version and `main`-currency
sentences describe the revisions checked when they were written; they are historical disclosure
text, not a claim that the defects remain unfixed now.

Both reports cite this repository (`https://github.com/caiotheodoro/assay`) and describe
correctness bugs in public benchmarks — a scorer that accepted wrong answers, and seed handling that
did not control the episode. Neither is a security issue, and both mechanisms were already
described in `docs/RED-TEAM.md` and the wild-sweep results before filing.
