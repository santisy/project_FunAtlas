"""Hash the vector cache as stored by pgvector, independent of decimal serialization."""

import sqlite3
from contextlib import closing
from hashlib import sha256

import numpy as np

from funatlas.encoder_assets import MODEL_REV
from funatlas.studio import snapshot
from funatlas.studio.indexing import material

from .grades import require
from .vectors import CACHE

EXPECTED = "95edabefa0e6e44f3b26b1af38feb2e5e71469f9000217362908532a46d6d2d3"


def check(path=CACHE):
    needed = {doc.body_hash for doc in material(snapshot.load().pack)}
    h = sha256()
    total = 0
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for key, raw, checksum in db.execute(
            "SELECT hash,vec,checksum FROM vectors WHERE encoder=? ORDER BY hash", (MODEL_REV,)
        ):
            if key not in needed:
                continue
            require(sha256(raw.encode()).hexdigest() == checksum, "Invalid cache entry")
            row = np.fromstring(raw.strip("[]"), sep=",", dtype="<f4")
            require(row.shape == (384,) and np.isfinite(row).all(), "Malformed embedding")
            h.update(key.encode("ascii"))
            h.update(row.tobytes())
            total += 1
    require(total == len(needed) == 20133 and h.hexdigest() == EXPECTED, "Different index contents")
    print("Float32 vectors", total, "SHA-256", h.hexdigest())


if __name__ == "__main__":
    check()
