"""Can the independent binary service index reproduce every token and document boundary?"""

from hashlib import sha256

from funatlas.config import Settings
from funatlas.embedding import Encoder
from funatlas.studio import snapshot, token_vectors
from research.maker_workflows.architecture.common import check, digest, fingerprint, read, save

from .token_index import FILES, LAB, TOKENS


def run():
    pack = snapshot.load().pack
    encoder = Encoder(Settings().cache)
    path = LAB / "serving.f32"
    db = token_vectors.load(path, pack, encoder.tokenizer.get_vocab_size())
    tables = (db.rows, db.pieces, db.offsets)
    data = {k: sha256(memoryview(m)).hexdigest() for k, m in zip(FILES, tables, strict=True)}
    check(data == read(TOKENS / "manifest.json")["sha256"], "Deployment feature mismatch")
    check(data == {name: fingerprint(TOKENS / name) for name in FILES}, "Research index changed")
    proof = dict(
        edition=pack.revision,
        index=fingerprint(path),
        bytes=path.stat().st_size,
        statements=len(db.offsets) - 1,
        pieces=len(db.rows),
        features=data,
    )
    save(LAB / "deployment.json", proof)
    print("Exact", proof["statements"], proof["pieces"], proof["bytes"], digest(proof))


if __name__ == "__main__":
    run()
