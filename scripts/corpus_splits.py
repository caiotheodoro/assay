#!/usr/bin/env python3
"""Score the corpus split by where its environments came from.

A red-team pass established that half the 24-environment corpus is this repo's
own pytest fixtures, and that `tests/test_probes_fire.py` asserts exact
detection on all twelve of them. Assay's score there is a CI gate: anything
other than perfect is a red build. Reporting it pooled with the third-party
environments lets a passing test masquerade as a measurement.

It also established that both of Assay's misses are Harbor, so dropping Docker
does not merely shrink the corpus -- it removes every environment Assay gets
wrong, and the floor comparison flips.

Neither split was published. This script publishes both, and is deliberately
unflattering: the number to read is `no-fixture`, the twelve environments this
repo did not write.

Usage:
  uv run --extra adapters python scripts/corpus_splits.py
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from assay.corpus import UNDECLARED, EnvAuthor, LabelSource, provenance  # noqa: E402
from assay.costs import load  # noqa: E402
from assay.fixtures import CATALOG  # noqa: E402
from intervals import bootstrap, load_arms  # noqa: E402
from prevalence_floor import evaluate_subset  # noqa: E402

#: The environments `tests/test_probes_fire.py` pins. Read from the same
#: CATALOG that test parametrizes over, not from a provenance category: the
#: caveat below used to count the `in-process-fixtures` split instead, and that
#: split grew to fifteen when three no-answer environments joined it. Those
#: three are authored here and are NOT asserted by any test -- they carry all
#: twelve of this split's false positives -- so the generated sentence said a
#: loss above zero there fails the build while the same file reported a loss of
#: 12.0 on a green build.
TEST_ASSERTED = frozenset(f"fixture/{variant}" for variant in CATALOG)

PROV = provenance()

PROFILES = ["research-run", "production-training", "benchmark-publication", "flat"]

#: PROV comes from the live registry; the env ids come from a results file
#: written on some other machine. A provider whose `_probe()` fails here --
#: no Docker, no `sweep` extra -- is absent from PROV while its rows are
#: present in the file, and a bare lookup raises KeyError on every one of
#: them. Fall back loudly instead: UNDECLARED is UNAUDITED, so an
#: unresolvable environment lands in no provenance split rather than
#: silently joining the wrong one.
_UNRESOLVED: set[str] = set()


def _prov(env_id: str):
    if env_id not in PROV:
        _UNRESOLVED.add(env_id)
        return UNDECLARED
    return PROV[env_id]


def _author(env_id: str) -> EnvAuthor:
    return _prov(env_id).env_author


def _labels(env_id: str) -> LabelSource:
    return _prov(env_id).label_source


SPLITS = {
    "all": (None, "the published corpus"),
    # The honest axis. An earlier version of this script split on the `fixture/`
    # id prefix and the README then claimed Assay loses "on the twelve
    # environments this repo did not write". It wrote ten of those twelve:
    # inspect/* are our datasets and our defective scorers on inspect_ai's
    # runtime, and harbor/* task.toml files say authors = ["assay fixtures"].
    # Splitting on provenance instead of on a string prefix is the whole point.
    "external-envs": (
        lambda e: _author(e) is EnvAuthor.EXTERNAL,
        "environments this repo did not write -- the real third-party control",
    ),
    "self-authored": (
        lambda e: _author(e) is not EnvAuthor.EXTERNAL,
        "environments written here, in our own or someone else's format",
    ),
    "externally-labelled": (
        lambda e: _labels(e) is not LabelSource.PLANTED_HERE,
        "ground truth this repo did not invent",
    ),
    "in-process-fixtures": (
        lambda e: _author(e) is EnvAuthor.AUTHORED_HERE,
        "environments written here in our own format: the test-asserted fixtures "
        "plus the authored no-answer controls, which no test pins",
    ),
    "test-asserted-fixtures": (
        lambda e: e in TEST_ASSERTED,
        "the fixtures tests/test_probes_fire.py holds at detected == planted; "
        "a passing build, not a measurement",
    ),
    # Post hoc. The no-circularity row: everything a test does not pin to zero
    # loss. Still mostly written here -- read external-envs for that question --
    # but no number in it is guaranteed by the test suite.
    "not-test-asserted": (
        lambda e: e not in TEST_ASSERTED,
        "post hoc: the corpus with the test-asserted fixtures removed",
    ),
    "third-party-format": (
        lambda e: _author(e) is EnvAuthor.THIRD_PARTY_FORMAT,
        "our environments on someone else's runtime",
    ),
    "no-harbor": (
        lambda e: not e.startswith("harbor/"),
        "what a machine without Docker actually runs",
    ),
    "harbor-only": (
        lambda e: e.startswith("harbor/"),
        # This said "the only environments Assay gets wrong", which was true
        # when both misses were Harbor. Assay now scores 0.0 here and its
        # losses are on inspect_evals, noanswer, tau2 and toy-triage.
        "the environments that need Docker",
    ),
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results/full_run.json")
    ap.add_argument("--resamples", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--out", default="results/corpus_splits.json")
    args = ap.parse_args()

    payload = json.loads(Path(args.results).read_text())
    out: dict[str, dict] = {}

    for split, (keep, why) in SPLITS.items():
        arms, truth = load_arms(payload, keep)
        if not truth:
            continue
        row: dict = {
            "why": why,
            "n_environments": len(truth),
            "n_planted": sum(len(t) for t in truth.values()),
            "environments": sorted(truth),
            "profiles": {},
        }
        for pname in PROFILES:
            profile = load(pname)
            row["profiles"][pname] = {
                name: arm.profile_row(profile) for name, arm in sorted(arms.items())
            }
        # the paired claim, on the split that matters
        row["paired_vs_flag_everything"] = bootstrap(
            arms, load("research-run"), args.resamples, args.seed
        )
        # Post hoc. flag_everything is the loosest floor there is. The tighter
        # question is whether Assay beats the best input-ignoring constant
        # policy FITTED ON THIS SPLIT (scripts/prevalence_floor.py, Elkan's
        # rule), which on a small split is itself overfit -- so its
        # leave-one-out twin is reported beside it and neither is hidden.
        floors = evaluate_subset(payload, keep, args.resamples, args.seed)
        fr = floors["profiles"]["research-run"]
        row["subset_constant_floor"] = {
            "post_hoc": True,
            "cost_profile": "research-run",
            "what": (
                "best constant (input-ignoring) policy fitted on this split, and its "
                "leave-one-environment-out twin; same bootstrap as paired_vs_flag_everything"
            ),
            "prevalence_floor_loss": fr["arms"]["prevalence_floor"]["expected_loss"],
            "prevalence_floor_loo_loss": fr["arms"]["prevalence_floor_loo"]["expected_loss"],
            "assay_saved_vs": {
                k: fr["assay_saved_vs"][k] for k in ("prevalence_floor", "prevalence_floor_loo")
            },
        }
        out[split] = row

    asserted = sorted(out.get("test-asserted-fixtures", {}).get("environments", []))
    n_asserted = len(asserted)
    unasserted_authored = sorted(
        set(out.get("in-process-fixtures", {}).get("environments", [])) - TEST_ASSERTED
    )
    n_external = len(out.get("external-envs", {}).get("environments", []))
    body = {
        "measurement": "expected loss by corpus provenance",
        "resamples": args.resamples,
        "seed": args.seed,
        "resampling_unit": "environment",
        "read_this_one": "external-envs",
        "n_external": n_external,
        # Counted, not typed. This sentence said "n=4" for two corpus revisions
        # after the field above it said 6, because the number was prose and the
        # number beside it was computed.
        "caveat": (
            "test-asserted-fixtures is not a measurement: tests/test_probes_fire.py "
            f"asserts detected == planted on exactly those {n_asserted} environments, so "
            "a loss above zero there is a failing build. in-process-fixtures also holds "
            f"{len(unasserted_authored)} authored environments no test asserts "
            f"({', '.join(unasserted_authored)}), which is where its loss comes from. "
            f"And external-envs is n={n_external}, which is not a measurement either -- "
            "it is the honest size of the third-party control this corpus currently has."
        ),
        "test_asserted": asserted,
        "post_hoc": ["test-asserted-fixtures", "not-test-asserted", "subset_constant_floor"],
        "provenance": {
            env: {
                "env_author": pr.env_author.value,
                "label_source": pr.label_source.value,
                "note": pr.note,
            }
            for env, pr in sorted(PROV.items())
        },
        "splits": out,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(body, indent=2) + "\n")
    if _UNRESOLVED:
        print(
            f"WARNING: {len(_UNRESOLVED)} environment(s) in the results file could not be "
            "resolved against the live registry, so their provenance is unknown here and "
            "they fall into no provenance split. Usually a provider whose runtime is "
            f"missing on this machine: {sorted(_UNRESOLVED)}"
        )
    print(f"wrote {args.out}\n")

    hdr = f"{'split':<14}{'n':>4}{'planted':>9}  " + "".join(f"{p[:12]:>14}" for p in PROFILES)
    print(hdr)
    for split, row in out.items():
        for arm in ("assay", "flag_everything"):
            cells = "".join(
                f"{row['profiles'][p][arm]['expected_loss']:>14.1f}" for p in PROFILES
            )
            label = f"{split}/{arm.split('_')[0]}"
            print(f"{label:<14}{row['n_environments']:>4}{row['n_planted']:>9}  {cells}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
