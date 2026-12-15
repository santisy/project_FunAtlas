"""Shared data boundaries for the private browser studio."""

from typing import Any

from pydantic import Field

from ..steam import AppId
from .design_search import Search, sources
from .discovery import Browse, browse, describe
from .engine import Call, Prior, Request, advise
from .service import Library
from .sources import Key, Record


class Dialogue(Request):
    history: list[Prior] = Field(default_factory=list, max_length=40)


class Detail(Record):
    app: AppId | None = None
    keys: list[Key] = Field(default_factory=list, max_length=16)


def dispatch(lib: Library, model: Call | None, path: str, data: Any) -> Any:
    pack = lib.pack
    if path == "overview":
        return {
            "edition": lib.edition,
            "revision": pack.revision,
            "coverage": {
                **pack.stats(),
                "with_evidence": len(set(pack.apps.values())),
                "passages": len(pack.apps),
            },
            "topics": {k: t.en for k, t in pack.topics.items()},
            "encoder": bool(lib.encoder),
            "available": model is not None,
        }
    if path == "titles":
        return browse(lib, Browse.model_validate(data)).model_dump(mode="json")
    if path == "search":
        return [e.model_dump(mode="json") for e in sources(lib, Search.model_validate(data))]
    if path == "evidence":
        detail = Detail.model_validate(data)
        if detail.app is not None:
            if detail.keys or detail.app not in pack.catalog:
                raise ValueError("Choose one indexed game or a list of keys")
            keys = [*pack.anchors.get(detail.app, ()), *pack.candidates.get(detail.app, ())]
        else:
            keys = list(dict.fromkeys(detail.keys))
        if any(key not in pack.apps for key in keys):
            raise ValueError("Unknown evidence")
        return describe(pack, lib.edition, keys).model_dump(mode="json")
    if path == "consult":
        if model is None:
            raise RuntimeError("Flash is unavailable. The dataset remains searchable.")
        dialogue = Dialogue.model_validate(data)
        return advise(lib, model, dialogue, dialogue.history).model_dump(mode="json")
    raise ValueError("Unknown operation")
