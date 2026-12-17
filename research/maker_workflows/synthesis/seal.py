"""Include the exact active question hashes, ranking code, protocol and model boundary."""

from hashlib import sha256
from pathlib import Path

from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.billing import FINGERPRINT
from research.maker_workflows.engine.confirm_hosted import EDITION

from .cohort import AUTHORS, HERE, ROOT, fingerprint, immutable, read, require

LOCK = HERE / "confirmation-lock.json"
PROTOCOL = "6de4b0e212b7972f80b1d63fa01505c7ed5a985dc6d7872c9b3c024bdefc5a30"
TRAINING = {"edition": EDITION, "model": MODEL_REV, "flash": FINGERPRINT}
FILES = [
    "answers",
    "archive",
    "archive_search",
    "cohort",
    "confirmation_run",
    "judging",
    "maker",
    "meter",
    "pilot",
    "plans",
    "purpose",
    "raw_panel",
    "recorded",
    "routes",
    "seal",
    "select_dev",
    "writer_v1",
]
FEATURES = [
    "account_reader",
    "billing",
    "channel_search",
    "design_evidence",
    "design_model",
    "discovery",
    "evidence_brief",
    "evidence_gateway",
    "evidence_intent",
    "evidence_reader",
    "evidence_roles",
    "evidence_search",
    "examples",
    "gateway",
    "genres",
    "pack",
    "reader",
    "records",
    "release",
    "research_answer",
    "research_plan",
    "retrieval",
    "revision_types",
    "snapshot",
    "sources",
    "statement_index",
    "statement_search",
    "window_selection",
]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def signature():
    require(digest(HERE / "protocol.md") == PROTOCOL, "Original protocol changed")
    source = Path("src/funatlas/studio")
    hashes = {
        str(path): digest(path)
        for path in [
            *(HERE / f"{k}.py" for k in FILES),
            *(source / f"{k}.py" for k in FEATURES),
            source.parent / "embedding.py",
            source.parent / "flash.py",
            HERE / "protocol.md",
            HERE / "confirmation.md",
            Path("scripts/studio/field/passage_index.py"),
            Path("research/evidence_loop/meter.py"),
        ]
    }
    return dict(
        **TRAINING,
        authors=AUTHORS,
        questions="7c808ee9cdf6cdc0dc594117b7c7eb23cb4dd65bb4b8a48b9fb5708d6eb06b3a",
        criteria="bd7e86f21c29aba2c8b07693e1f4531763b22fbdc4ab5adaef8b565b4d0ddfc8",
        vectors=digest(ROOT / "notes.f32"),
        files=hashes,
    )


def verify():
    actual = signature()
    require(read(LOCK) == actual, "The fixed study or question manifest changed")
    return actual


if __name__ == "__main__":
    immutable(LOCK, signature())
    print(fingerprint(verify()))
