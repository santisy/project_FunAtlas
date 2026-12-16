"""Bind private Steam locators to the canonical game keys in the pinned collection."""

from funatlas.studio.fieldwork import Observation
from funatlas.studio.pack import Pack


def canonical(pack: Pack, observation: Observation) -> Observation:
    """Change only identifier fields for older games that have human-assigned keys."""
    app, source, note = observation.app, observation.source, observation.note
    generated = f"g{app}"
    game = pack.games.get(app)
    if (
        app not in pack.catalog
        or (game and game.app_id != app)
        or source.channel != "review"
        or source.game != generated
        or source.key != f"{generated}-r{source.sha256[:14]}"
        or note.key != f"{source.key}-{note.span.sha256[:10]}"
    ):
        raise ValueError("Unexpected private Steam locator")
    if not game or game.key == generated:
        return observation
    target = f"{game.key}-r{source.sha256[:14]}"
    fields = observation.model_dump()
    fields["source"].update(game=game.key, key=target)
    fields["note"].update(key=f"{target}-{note.span.sha256[:10]}", source=target)
    return Observation.model_validate(fields)


def resolve(pack: Pack, records: list[dict], mapping: dict[str, str]):
    """Preserve the mask and attribution. Refuse rewrites of any statement, span or decision."""
    aliases, result = {}, []
    for record in records:
        if not record["row"]:
            result.append(record)
            continue
        original = Observation.model_validate(record["row"])
        if original.note.key != record["key"] or original.note.key in aliases:
            raise ValueError("Repeated or mismatched note key")
        bound = canonical(pack, original)
        aliases[record["key"]] = bound.note.key
        result.append({**record, "key": bound.note.key, "row": bound.model_dump(mode="json")})
    if (
        len(set(aliases.values())) != len(aliases)
        or len(aliases) != len(mapping)
        or aliases.keys() != set(mapping.values())
    ):
        raise ValueError("Missing mask or ambiguous alias")
    updated = {label: aliases[key] for label, key in mapping.items()}
    return result, updated, {k: v for k, v in aliases.items() if k != v}
