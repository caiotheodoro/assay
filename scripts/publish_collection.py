#!/usr/bin/env python3
"""Group the published Assay artifacts into one Hugging Face collection.

A collection is the only view that shows the dataset and the model together,
which matters here because the model is a **negative result** and reads as a
failed upload on its own. Next to the corpus it is the ablation row it was
published to make checkable.

Every number in the description is re-derived from `results/` rather than
typed. That rule exists because this repo has already shipped a card quoting a
figure the artifacts had moved past, and a collection is one more place for the
same drift to land.

Dry run by default, like `publish_hf.py`: nothing reaches the Hub without
`--push`. Idempotent -- re-running updates the description and re-adds nothing.

  uv run --extra adapters python scripts/publish_collection.py          # dry run
  uv run --extra adapters python scripts/publish_collection.py --push
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"

ACCOUNT = "caiotheodoro"
DATASET_REPO = f"{ACCOUNT}/assay-corpus"
MODEL_REPO = f"{ACCOUNT}/assay-challenger-grpo"
GITHUB = "https://github.com/caiotheodoro/assay"
TAG = "v0.1.0"

TITLE = "Assay: auditing RL environments, with error bars"

#: Every card in this project carries both. A collection is a published surface
#: like any other, so it carries them too.
MANDATORY_DISCLAIMERS = ("synthetic", "not production-validated")


def _load(name: str) -> dict:
    return json.loads((RESULTS / name).read_text())


#: The Hub rejects a longer one outright ("Too big: expected string to have
#: <150 characters"). Found by the API rather than by this script, which is why
#: it is a gate below: a limit discovered at the point of publishing is a limit
#: nothing checked.
DESCRIPTION_LIMIT = 150


def description() -> str:
    """One stable line, under the Hub cap, with no copied measurement.

    The collection is mutable landing-page metadata, not a versioned evidence
    object, so measurements stay in the linked repository rather than being
    restated here.
    """
    return f"Synthetic, not production-validated. Code and current measurements: {GITHUB}"


#: Same story as the description cap, one API call later: the Hub rejects a
#: longer note ("Too big: expected string to have <500 characters"). Both
#: limits are now gated, because finding a limit by having a publish fail
#: halfway is how the first Space push left the model unattempted.
NOTE_LIMIT = 500

ITEMS = [
    (
        DATASET_REPO,
        "dataset",
        "Corpus dataset and Environment Cards. Current measurements are in "
        "the linked repository; this note intentionally carries none.\n\n"
        "Third-party content is verdict-only; nothing is redistributed.",
    ),
    (
        MODEL_REPO,
        "model",
        "A negative result, published so the ablation row is checkable.\n\n"
        "The trained adversarial Challenger never beat the scripted floor it "
        "was meant to improve on; the model card carries the training evidence. "
        "Alone it reads as a failed upload. Beside the corpus it is the row "
        "that makes the scripted floor's win measurable.",
    ),
]


def gates(desc: str) -> list[tuple[str, bool, str]]:
    """Checked before anything is created, in publish_hf.py's spirit."""
    from huggingface_hub import HfApi

    api = HfApi()
    out: list[tuple[str, bool, str]] = []

    out.append((f"description under {DESCRIPTION_LIMIT} chars", len(desc) <= DESCRIPTION_LIMIT, f"{len(desc)} chars"))

    long_notes = [f"{repo} {len(note)}" for repo, _, note in ITEMS if len(note) > NOTE_LIMIT]
    out.append(
        (
            f"every note under {NOTE_LIMIT} chars",
            not long_notes,
            ", ".join(long_notes) or ", ".join(f"{kind} {len(note)}" for _, kind, note in ITEMS),
        )
    )

    # Every other collection on this account cites its repository. A reader
    # who finds the collection first should not have to guess where the code is.
    out.append(("description cites the repository", GITHUB in desc, GITHUB))

    missing = [d for d in MANDATORY_DISCLAIMERS if d.lower() not in desc.lower()]
    out.append(
        (
            "description carries the disclaimers",
            not missing,
            ", ".join(missing) or f"all {len(MANDATORY_DISCLAIMERS)} present",
        )
    )

    # A collection of links is worth exactly as much as the links resolving.
    for repo, kind, _ in ITEMS:
        try:
            api.repo_info(repo, repo_type=kind)
            ok, detail = True, f"{kind} exists"
        except Exception as exc:  # noqa: BLE001 - any failure blocks the publish
            ok, detail = False, f"{type(exc).__name__}: {str(exc)[:60]}"
        out.append((f"{kind} resolves", ok, detail))

    # The Space is deliberately absent. Asserted, so that adding it later is a
    # decision someone makes rather than a line that quietly starts passing.
    out.append(
        (
            "no undeployed artifact listed",
            all(kind != "space" for _, kind, _ in ITEMS),
            "the Space is not deployed and is not linked",
        )
    )

    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--push", action="store_true", help="create or update the collection. Without it, nothing is sent.")
    args = ap.parse_args()

    desc = description()
    print(f"{TITLE}\n{'-' * 78}\n{desc}\n({len(desc)} chars)\n{'-' * 78}")
    for repo, kind, note in ITEMS:
        print(f"\n  {kind:8} {repo}\n           {note[:100]}...")

    print(f"\n{'=' * 78}\nGATES\n{'=' * 78}")
    checks = gates(desc)
    for name, ok, detail in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}]  {name:34s}  {detail}")
    if [c for c in checks if not c[1]]:
        print("\ngate(s) failed. Nothing created.")
        return 1

    if not args.push:
        print("\nDry run. Nothing sent. Re-run with --push.")
        return 0

    from huggingface_hub import (
        add_collection_item,
        create_collection,
        get_collection,
        update_collection_metadata,
    )

    collection = create_collection(TITLE, namespace=ACCOUNT, description=desc, exists_ok=True)
    slug = collection.slug
    # `exists_ok` returns the existing collection untouched, so a re-run has to
    # push the description explicitly or an edited blurb would silently not ship.
    update_collection_metadata(slug, description=desc)

    for repo, kind, note in ITEMS:
        add_collection_item(slug, item_id=repo, item_type=kind, note=note, exists_ok=True)

    # Read it back. Creating and verifying are different claims.
    fresh = get_collection(slug)
    print(f"\nhttps://huggingface.co/collections/{slug}")
    print(f"  title: {fresh.title}")
    print(f"  items: {len(fresh.items)}")
    for item in fresh.items:
        print(f"    {item.item_type:8} {item.item_id}  note={'yes' if item.note else 'NO'}")
    if len(fresh.items) != len(ITEMS):
        print(f"\nexpected {len(ITEMS)} items, the Hub returned {len(fresh.items)}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
