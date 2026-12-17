"""Evaluate top-k selection and physical layout separately from representation quality."""

from collections import defaultdict

import numpy as np


def select(values, ids, count=40):
    """Include boundary ties in stable document order."""
    if len(values) != len(ids) or count <= 0:
        raise ValueError("Invalid selection")
    if len(values) <= count:
        chosen = np.arange(len(values))
    else:
        threshold = np.partition(values, -count)[-count]
        above = np.flatnonzero(values > threshold)
        tied = np.flatnonzero(values == threshold)
        boundary = tied[np.argsort(ids[tied], kind="stable")[: count - len(above)]]
        chosen = np.concatenate((above, boundary))
    ordered = np.lexsort((ids[chosen], -values[chosen]))
    return ids[chosen[ordered]].tolist()


class Tables:
    def __init__(self, data):
        self.data = data
        self.planes = {}
        self.bytes = 0
        titles = defaultdict(list)
        for i, app in enumerate(data.game):
            titles[int(app)].append(i)
        self.titles = {g: np.array(v, dtype=np.intp) for g, v in titles.items()}
        self.bytes += sum(v.nbytes for v in self.titles.values())
        for g in np.unique(data.genre):
            ids = np.flatnonzero(data.genre == g)
            rows = data.docs[ids]
            self.planes[int(g)] = (ids, rows)
            self.bytes += ids.nbytes + rows.nbytes
        self.ids = np.arange(len(data.docs))
        self.bytes += self.ids.nbytes

    def global_filter(self, j):
        scores = self.data.docs @ self.data.request(j)
        ids = self.data.eligible(j)
        return select(scores[ids], ids)

    def scoped(self, j):
        label = j["label"]
        if label == "global":
            ids, rows = self.ids, self.data.docs
        elif label == "title":
            ids = self.titles[j["game"]]
            rows = self.data.docs[ids]
        elif label in ("genre", "clause", "masked"):
            ids, rows = self.planes[j["genre"]]
        else:
            raise ValueError("Unknown scope")
        values = rows @ self.data.request(j)
        if label == "masked":
            include = self.data.live[ids] == 1
            values, ids = values[include], ids[include]
        return select(values, ids)
