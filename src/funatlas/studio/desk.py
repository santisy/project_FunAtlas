"""Shared data boundaries for the private browser studio."""

from typing import Any

from pydantic import Field

from ..steam import AppId
from .design_evidence import Channel, channels_for, combine, select
from .design_search import Search, sources
from .discovery import Browse, Evidence, browse, describe
from .engine import Call, Prior, Request, advise
from .genres import LABELS
from .readiness import consultation_status
from .retrieval import rank, validate_genre
from .revision_types import snapshot
from .revisions import Project, Submission
from .service import Library
from .sources import Key, Record
from .timeline import ChangeQuery, inspect_changes
from .view_assessments import ViewFilter, assessed_views


class Dialogue(Request):
    history: list[Prior] = Field(default_factory=list, max_length=40)


class Detail(Record):
    app: AppId | None = None
    keys: list[Key] = Field(default_factory=list, max_length=16)


class ResearchSearch(Search):
    channel: Channel | None = None
    across_genres: bool = Field(default=False, strict=True)


def filtered_search(lib: Library, request: ResearchSearch) -> list[Evidence]:
    if request.across_genres and (request.app or request.genre or not lib.pack.genres):
        raise ValueError("A cross-genre query needs an unscoped, expanded collection")
    if not request.channel:
        return sources(lib, request, across_genres=request.across_genres)
    validate_genre(lib.pack, request.genre, [request.app] if request.app else [])
    if request.app and request.app not in lib.pack.catalog:
        raise ValueError("Unknown game")
    if request.topic is not None and request.topic not in lib.pack.topics:
        raise ValueError("Unknown topic")
    channels = ["catalog" if c == "store" else c for c in channels_for([request.channel])]
    with lib.read() as conn:
        ranking = rank(
            conn,
            lib,
            request.query,
            study=False,
            apps=[request.app] if request.app else None,
            channels=channels,
            genres=[request.genre] if request.genre else [],
            balanced=request.across_genres,
            excluded=snapshot(lib).excluded,
            topic=request.topic,
            kind=request.kind,
            phase=request.phase,
            operator=request.operator,
        )
    keys = select(lib.pack, combine([ranking]), [], request.limit, balanced=request.across_genres)
    return describe(lib.pack, lib.edition, keys).records


def dispatch(lib: Library, model: Call | None, path: str, data: Any) -> Any:
    pack = lib.pack
    if path == "overview":
        status = consultation_status(model)
        return {
            "edition": lib.edition,
            "revision": pack.revision,
            "coverage": {
                **pack.stats(),
                "with_evidence": len(set(pack.apps.values())),
                "passages": len(pack.apps),
                "historical_reviews": sum(s.stage == "backfill" for s in pack.screening.values()),
            },
            "topics": {k: t.en for k, t in pack.topics.items()},
            "genres": {k: v for k, v in LABELS.items() if k in set(pack.genres.values())},
            "feedback": isinstance(lib.reviews, Project),
            "by_genre": pack.coverage_by_genre,
            "encoder": bool(lib.encoder),
            "available": status == "configured",
            "consultation": status,
        }
    if path == "titles":
        return browse(lib, Browse.model_validate(data)).model_dump(mode="json")
    if path == "perspectives":
        return assessed_views(
            pack,
            lib.edition,
            ViewFilter.model_validate(data),
            excluded=tuple(snapshot(lib).excluded),
        ).model_dump(mode="json")
    if path == "timeline":
        return inspect_changes(
            pack,
            lib.edition,
            ChangeQuery.model_validate(data),
            excluded=tuple(snapshot(lib).excluded),
        ).model_dump(mode="json")
    if path == "search":
        return [
            e.model_dump(mode="json")
            for e in filtered_search(lib, ResearchSearch.model_validate(data))
        ]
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
    if path == "feedback":
        if not isinstance(lib.reviews, Project):
            raise ValueError("A private feedback project is required")
        return lib.reviews.submit(Submission.model_validate(data)).model_dump(mode="json")
    if path == "consult":
        if model is None:
            raise RuntimeError("Flash is unavailable. The dataset remains searchable.")
        dialogue = Dialogue.model_validate(data)
        return advise(lib, model, dialogue, dialogue.history).model_dump(mode="json")
    raise ValueError("Unknown operation")
