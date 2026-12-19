"""Count historical source-bearing requests flagged by the current filters. Never print inputs."""

from __future__ import annotations

import unicodedata
from collections import Counter

from funatlas.flash import request_digest
from research.evidence_loop.meter import Tape

from ..common import check, parse, read, save
from ..extraction import FRAME, RESULTS, VIEWS, extract_body, verify_body
from ..frame import view
from ..meter import STORE, screen_passage
from ..transfer.corpus import CREDIT
from .audit import OUT
from .privacy import SIGNATURE


def summarize():
    windows = read(FRAME)
    result = read(RESULTS)
    stats = Counter()
    labels = Counter()
    requests = Counter()

    def verify(stage, body, receipt):
        check(request_digest(body) == receipt, "Wrong payload")
        client = Tape(STORE / stage / receipt, stage, None)
        completion = client.answer("turn", body)
        client.complete()
        requests[stage] += 1
        try:
            screen_passage(stage + "-turn", body)
        except ValueError:
            requests[stage + "_blocked"] += 1
        return parse(completion)

    for k, w in windows.items():
        labels_here = set()
        texts = [w["note"], *view(w, "window").values()]
        for text in texts:
            folded = unicodedata.normalize("NFKC", text)
            if CREDIT.search(folded):
                labels_here.add("credit_or_identifier")
            for m in SIGNATURE.finditer(folded):
                token = m[0]
                if token.startswith("~"):
                    labels_here.add("tilde")
                elif token[0] in "-–—":
                    labels_here.add("terminal_dash")
                elif "&" in token:
                    labels_here.add("capitalized_pair")
                else:
                    labels_here.add("salutation_or_byline")
        stats["examined"] += 1
        if labels_here:
            stats["flagged_records"] += 1
            labels.update(labels_here)
        for mode in VIEWS:
            entry = result[k][mode]
            proposal = verify("extract", extract_body(w, mode), entry["request"])
            if "check" in entry:
                verify("verify", verify_body(w, mode, entry, proposal["witness"]), entry["check"])
    return dict(archive=dict(stats), patterns=dict(labels), requests=dict(requests))


if __name__ == "__main__":
    outcome = summarize()
    print(outcome)
    save(OUT / "retrospective.json", outcome)
