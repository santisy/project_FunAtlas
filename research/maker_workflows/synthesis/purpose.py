"""Route the question by deliverable, before showing the model any notes."""

import argparse
from collections import Counter

from funatlas.studio import evidence_intent as ei

from .answers import make_question
from .cohort import ROOT, development, immutable, require
from .meter import CAP, SCALE, obtain
from .practice import tasks


def infer(trial, live=False, ceiling=CAP):
    requests = {q: ei.request(make_question(t).query) for q, t in trial.items()}
    replies = obtain("intent", requests, live=live, ceiling=ceiling)
    labels = {}
    for q, r in replies.items():
        try:
            require(r.finish == "stop", "Unfinished")
            labels[q] = ei.parse(r.content)
        except ValueError:
            labels[q] = None
    print("Routing", Counter(labels.values()), flush=True)
    return labels


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    trial = {**development(), **tasks()}
    selected = infer(trial, ap.parse_args().live, ceiling=14 * SCALE // 10)
    immutable(ROOT / "pilot/intent.json", selected)
    print("Held development intents", Counter((t["kind"], selected[q]) for q, t in trial.items()))
