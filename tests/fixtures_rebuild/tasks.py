"""Synthetic Inspect tasks for `assay.rebuild`. None of them is third-party."""

import random

from inspect_ai import Task
from inspect_ai.dataset import MemoryDataset, Sample
from inspect_ai.model import ChatMessageUser, ContentImage, ContentText


def _samples():
    out = []
    for i in range(40):
        message = ChatMessageUser(
            content=[ContentText(text=f"question {i}"), ContentImage(image=f"data:image/png;base64,AAAA{i}")]
        )
        out.append(Sample(input=[message], choices=["a", "b", "c", "d"], target="A", metadata={"object": object()}))
    return out


def seeded():
    ds = MemoryDataset(_samples())
    ds.shuffle(seed=42)
    ds.shuffle_choices(seed=42)
    return Task(dataset=ds)


def unseeded_order():
    ds = MemoryDataset(_samples())
    ds.shuffle()
    return Task(dataset=ds)


def unseeded_choices():
    ds = MemoryDataset(_samples())
    ds.shuffle_choices()
    return Task(dataset=ds)


def global_rng_fewshot():
    picks = random.sample(range(1000), 3)
    return Task(dataset=MemoryDataset([Sample(input=f"shots {picks} then q{i}", target="x") for i in range(10)]))


def reseeds_global_rng():
    random.seed(7)
    samples = [Sample(input=f"q{i}", target="x") for i in range(30)]
    random.shuffle(samples)
    return Task(dataset=MemoryDataset(samples))


def raises():
    raise RuntimeError("gated dataset")


def empty():
    return Task(dataset=MemoryDataset([]))


def hangs():
    import time

    time.sleep(600)
