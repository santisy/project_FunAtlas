"""In-process multilingual E5 for retrieval. This encoder makes no network calls."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import cast

import numpy as np
import onnxruntime as ort  # type: ignore[import-untyped]
from numpy.typing import NDArray
from tokenizers import Tokenizer

from .encoder_assets import MODEL_FILES


class Encoder:
    def __init__(self, cache: Path) -> None:
        if not all(asset.verified(cache) for asset in MODEL_FILES):
            raise ValueError("Invalid model files. Run the studio install command with --fetch.")
        self.tokenizer = Tokenizer.from_file(str(cache / MODEL_FILES[0].location))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.session = ort.InferenceSession(
            str(cache / MODEL_FILES[1].location), options, providers=["CPUExecutionProvider"]
        )

    def query(self, text: str) -> list[float]:
        return self._encode(["query: " + text])[0]

    def passages(self, texts: Sequence[str]) -> list[list[float]]:
        return self._encode(["passage: " + text for text in texts])

    def _encode(self, texts: list[str]) -> list[list[float]]:
        items = self.tokenizer.encode_batch(texts)
        mask = np.asarray([item.attention_mask for item in items], dtype=np.int64)
        inputs = {
            "input_ids": np.asarray([item.ids for item in items], dtype=np.int64),
            "attention_mask": mask,
            "token_type_ids": np.zeros_like(mask),
        }
        hidden = cast(NDArray[np.float32], self.session.run(["last_hidden_state"], inputs)[0])
        vectors = np.sum(hidden * mask[..., None], axis=1) / mask.sum(axis=1, keepdims=True)
        vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
        return cast(list[list[float]], vectors.tolist())
