"""Download data, never upstream programs. Pin revisions and verify every artifact."""

import hashlib
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import httpx

MODEL_REV = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"
_MODEL = f"https://huggingface.co/Xenova/multilingual-e5-small/resolve/{MODEL_REV}"


@dataclass(frozen=True)
class Asset:
    location: str
    url: str
    sha256: str

    def verified(self, directory: Path) -> bool:
        path = directory / self.location
        if not path.is_file():
            return False
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest() == self.sha256

    def fetch(self, client: httpx.Client, directory: Path) -> Path:
        path = directory / self.location
        if self.verified(directory):
            return path
        path.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        with tempfile.NamedTemporaryFile(dir=path.parent, delete_on_close=False) as tmp:
            with client.stream("GET", self.url) as response:
                response.raise_for_status()
                for chunk in response.iter_bytes():
                    tmp.write(chunk)
                    digest.update(chunk)
            tmp.close()
            if digest.hexdigest() != self.sha256:
                raise ValueError(f"Checksum mismatch: {self.location}")
            # Keep the same filesystem for atomic replacement.
            Path(tmp.name).replace(path)
        return path


MODEL_FILES = (
    Asset(
        "models/tokenizer.json",
        f"{_MODEL}/tokenizer.json",
        "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    ),
    Asset(
        "models/model_quantized.onnx",
        f"{_MODEL}/onnx/model_quantized.onnx",
        "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
    ),
)


def acquire(assets: Iterable[Asset], cache: Path) -> None:
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        for asset in assets:
            asset.fetch(client, cache)
