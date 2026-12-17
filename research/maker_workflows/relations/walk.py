"""Restarted walks with a probability-conserving transition and a matched null walk."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def likelihood(signal):
    values = np.asarray(signal, dtype=np.float64)
    if values.ndim != 1 or len(values) == 0 or not np.isfinite(values).all():
        raise ValueError("Expected a finite score per node")
    raw = np.exp(np.clip(values - values.max(), -100, 0))
    return raw / raw.sum()


def zscore(values):
    x = np.asarray(values, dtype=np.float64)
    return (x - x.mean()) / max(float(x.std()), 1e-7)


@dataclass(frozen=True)
class Walk:
    neighbors: np.ndarray
    transition: np.ndarray
    popularity: np.ndarray

    def step(self, prob):
        incoming = np.bincount(
            self.neighbors.ravel(),
            weights=(prob[:, None] * self.transition).ravel(),
            minlength=len(prob),
        )
        return incoming

    def visit(self, entry, *, restart=0.35, limit=56):
        if not 0 < restart <= 1 or limit <= 0:
            raise ValueError("Use a restart probability and positive iteration bound")
        q = np.asarray(entry, dtype=np.float64)
        if (
            q.shape != (len(self.neighbors),)
            or not np.isfinite(q).all()
            or np.any(q < 0)
            or not np.isclose(q.sum(), 1)
        ):
            raise ValueError("Invalid probability")
        pos = q
        for _ in range(limit):
            new = restart * q + (1 - restart) * self.step(pos)
            if np.abs(new - pos).sum() < 1e-10:
                return new
            pos = new
        return pos

    @classmethod
    def build(cls, vectors, fanout):
        if vectors.ndim != 2 or not np.isfinite(vectors).all() or not 0 < fanout < len(vectors):
            raise ValueError("Need at least one node outside the neighborhood")
        n = len(vectors)
        if not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-4):
            raise ValueError("Expected unit vectors")
        ids = np.empty((n, fanout), dtype=np.intp)
        for i in range(0, n, 128):
            end = min(n, i + 128)
            block = vectors[i:end] @ vectors.T
            block[np.arange(end - i), np.arange(i, end)] = -np.inf
            ids[i:end] = np.argsort(-block, axis=1, kind="stable")[:, :fanout]
        # Equal transition probabilities make all query dependence explicit at restart.
        weight = np.full(ids.shape, 1.0 / fanout)
        flat = np.full(n, 1.0 / n)
        popularity = cls(ids, weight, flat).visit(flat)
        return cls(ids, weight, popularity)


def conditional(membership, weight, count):
    """Distribute the mass of each page over its children once."""
    totals = np.bincount(membership, weights=weight, minlength=count)
    if len(totals) != count or np.any(totals <= 0):
        raise ValueError("Disconnected or malformed membership")
    return weight / totals[membership]


def alternatives(fine: Walk, coarse: Walk, rows, statement, pages):
    direct = likelihood(zscore(statement))
    p = fine.visit(direct)
    prior = likelihood(zscore(pages))
    visited = coarse.visit(prior)
    inherited = conditional(rows, direct, len(pages))
    combined = visited[rows] * inherited
    both = fine.visit(combined)
    flat = conditional(rows, np.ones_like(rows), len(pages))
    null = fine.visit(coarse.popularity[rows] * flat)
    return {
        "base": statement,
        "neighbors": zscore(statement) + zscore(statement[fine.neighbors].mean(axis=1)),
        "page": zscore(statement) + zscore(pages[rows]),
        "group": np.log(prior[rows] * inherited),
        "record_walk": np.log(p),
        "record_lift": np.log(p / fine.popularity),
        "uniform": np.log(fine.visit(visited[rows] * flat)),
        "two_level": np.log(both),
        "two_level_lift": np.log(both / null),
    }
