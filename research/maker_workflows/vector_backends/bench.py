"""Shared numeric query workload. This module also runs in the embedded search container."""

from __future__ import annotations

import json
from hashlib import sha256
from time import perf_counter_ns

import numpy as np


class Inputs:
    def __init__(self, root):
        self.docs = np.load(root / "corpus.npy", allow_pickle=False)
        self.genre, self.game, self.live = np.load(root / "metadata.npy", allow_pickle=False).T
        self.vectors = np.load(root / "queries.npy", allow_pickle=False)
        self.jobs = json.loads((root / "jobs.json").read_bytes())

    def eligible(self, j):
        code = j["label"]
        if code == "global":
            return np.arange(len(self.genre))
        if code == "title":
            mask = self.game == j["game"]
        else:
            mask = self.genre == j["genre"]
            if code == "masked":
                mask &= self.live == 1
            elif code not in ("clause", "genre"):
                raise ValueError("Unknown scope")
        return np.flatnonzero(mask)

    def request(self, j):
        return self.vectors[j["q"]]

    def scan(self, job):
        ids = self.eligible(job)
        values = self.docs[ids] @ self.request(job)
        positions = np.argsort(-values, kind="stable")[:40]
        return ids[positions].tolist()


def condition(j):
    mode = j["label"]
    if mode == "global":
        return "true"
    if mode == "title":
        return f"game = {int(j['game'])}"
    if mode == "masked":
        return f"genre = {int(j['genre'])} AND allowed = 1"
    if mode in ("genre", "clause"):
        return f"genre = {int(j['genre'])}"
    raise ValueError("Unknown scope")


def priority(n):
    return sha256(f"workload / 1 / {n}".encode()).digest()


def run(inputs, paths, repeat, *, short=False):
    sequence = sorted(range(len(inputs.jobs)), key=priority, reverse=bool(repeat))
    if short:
        sequence = sequence[:12]
    ranks = {k: {} for k in paths}
    times = {k: {} for k in paths}
    for _ in range(2):
        seen = set()
        for i in sequence:
            job = inputs.jobs[i]
            if job["label"] in seen:
                continue
            for method in paths.values():
                method(job)
            seen.add(job["label"])
    for i in sequence:
        for name in sorted(paths, key=lambda k, n=i: priority(f"{n} / {k}"), reverse=bool(repeat)):
            job = inputs.jobs[i]
            start = perf_counter_ns()
            keys = paths[name](job)
            elapsed = perf_counter_ns() - start
            if len(set(keys)) != len(keys) or len(keys) > 40:
                raise ValueError("Repeated key or excessive selection")
            ranks[name][str(i)] = keys
            times[name][str(i)] = elapsed
    return dict(ranks=ranks, times=times)
