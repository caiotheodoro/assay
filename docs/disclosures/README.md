# Disclosures — both filed, both fixed upstream

Two upstream bug reports, **both filed 2026-08-31**:

| Report | Recipient | Finding | Filed |
|---|---|---|---|
| [`inspect_evals-paws-scorer.md`](inspect_evals-paws-scorer.md) | `UKGovernmentBEIS/inspect_evals` | scorer defect found by the wild sweep | [#2331](https://github.com/UKGovernmentBEIS/inspect_evals/issues/2331) |
| [`openenv-textarena-seed.md`](openenv-textarena-seed.md) | `huggingface/OpenEnv` | seed handling, pinned by a test here | [#1102](https://github.com/huggingface/OpenEnv/issues/1102) |

Both reports cite this repository (`https://github.com/caiotheodoro/assay`) so a
maintainer can check the tests behind each claim.

## Current status

Both were submitted and both issues were closed by upstream fixes. The main
README records the repair pull requests: `inspect_evals` merged
[#2334](https://github.com/UKGovernmentBEIS/inspect_evals/pull/2334) on
2026-09-16 and OpenEnv merged
[#1127](https://github.com/huggingface/OpenEnv/pull/1127) on 2026-10-27.

An earlier revision of this page still said "still not sent" after the reports
had been filed. That was a stale operational status claim, not a disclosure
decision. The historical drafts remain in this directory because they record
exactly what upstream was asked to evaluate.

Both findings are correctness bugs in public benchmarks — a scorer that accepts
wrong answers, and seed handling that does not vary the episode. Neither is a
security issue, and both are already described in `docs/RED-TEAM.md` and the
wild-sweep results.
