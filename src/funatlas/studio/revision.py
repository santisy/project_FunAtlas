"""Compare two complete bundles without publishing either or modifying a research plan."""

from .indexing import material
from .pack import Pack
from .sources import Digest, Key, Record


class Delta(Record):
    previous: Digest
    candidate: Digest
    added_apps: list[int]
    removed_apps: list[int]
    changed_descriptions: list[int]
    added_keys: list[Key]
    removed_keys: list[Key]
    changed_keys: list[Key]
    changed_sources: list[Key]
    changed_plans: list[Key]
    review_plans: list[Key]
    passages_requiring_encoding: int
    notes: str


def diff(old: Pack, new: Pack) -> Delta:
    if old.plan.pack != new.plan.pack:
        raise ValueError("Compare editions of the same pack")
    both = old.catalog.keys() & new.catalog.keys()
    stores = {app for app in both if old.catalog[app].sha256 != new.catalog[app].sha256}
    # Retrieval time can change while a source revision and its locator remain identical.
    sources = old.sources.keys() ^ new.sources.keys()
    for key in old.sources.keys() & new.sources.keys():
        if old.sources[key].model_dump(exclude={"fetched"}) != new.sources[key].model_dump(
            exclude={"fetched"}
        ):
            sources.add(key)

    def signature(p: Pack, k: str) -> tuple[object, ...]:
        return p.apps[k], p.notes.get(k), p.changes.get(k), p.proposals.get(k)

    changed = {
        k
        for k in old.apps.keys() & new.apps.keys()
        if signature(old, k) != signature(new, k)
        or (k in new.notes and new.notes[k].source in sources)
    }
    added = new.apps.keys() - old.apps.keys()
    removed = old.apps.keys() - new.apps.keys()
    altered = {
        k
        for k in old.studies.keys() | new.studies.keys()
        if old.studies.get(k) != new.studies.get(k)
    }
    topics = {
        k for k in old.topics.keys() | new.topics.keys() if old.topics.get(k) != new.topics.get(k)
    }
    impacted = altered.copy()
    for p in (old, new):
        for study in p.studies.values():
            if (
                set(study.support + study.counter) & (added | removed | changed)
                or set(study.topics) & topics
            ):
                impacted.add(study.id)
    prior = {u.body_hash for u in material(old)}
    return Delta(
        previous=old.revision,
        candidate=new.revision,
        added_apps=sorted(new.catalog.keys() - old.catalog.keys()),
        removed_apps=sorted(old.catalog.keys() - new.catalog.keys()),
        changed_descriptions=sorted(stores),
        added_keys=sorted(added),
        removed_keys=sorted(removed),
        changed_keys=sorted(changed),
        changed_sources=sorted(sources),
        changed_plans=sorted(altered),
        review_plans=sorted(impacted),
        passages_requiring_encoding=len({u.body_hash for u in material(new)} - prior),
        notes="Review where the source, claim, condition, topic or research plan changed. The passage count assumes the same encoder and only the preceding edition in cache. A version change isolates previous feedback even if retrieval text is unchanged.",
    )
