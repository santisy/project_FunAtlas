"""Shared, safe recovery messages for the local studio and MCP tool clients."""

from pydantic import ValidationError

INPUT = "Check the input length, game and evidence keys."
SERVICE = "The service could not complete this request."
MISSING_KEY = (
    "Unknown reference. Run find_examples and use an evidence key from the current edition."
)
UNKNOWN_TOPIC = "Unknown topic. Run browse_games without a topic to see available themes."
UNKNOWN_GAME = "Unknown game. Run browse_games with a title and use an AppID from this edition."
MESSAGES = {
    "Unknown reference. Use keys returned by the current edition.": MISSING_KEY,
    "Unknown evidence key": MISSING_KEY,
    "Use 1 to 8 distinct keys from the current edition": (
        "Use the edition returned by find_examples and one to eight distinct keys from that result."
    ),
    "Unknown topic. Browse without a topic to list available themes.": UNKNOWN_TOPIC,
    "Unknown topic. Use browse_games for available topics.": UNKNOWN_TOPIC,
    "Unknown topic": UNKNOWN_TOPIC,
    "Unknown store tag. Browse once without a tag to see available facets.": (
        "Run browse_games without a store tag to see the available facets."
    ),
    "Unknown game": UNKNOWN_GAME,
    "Game is outside this edition": UNKNOWN_GAME,
    "Unknown game, evidence key or topic": "Choose a game, key or topic from the current edition.",
    "App and title disagree. Search one game at a time or omit the app.": (
        "The title and AppID disagree. Search one game at a time or omit the AppID."
    ),
    "Compare at most two games at a time.": "Compare at most two games at a time.",
    "Allow at least one result per named game": "Raise the limit to allow a result for each named game.",
    "Compare genres using search terms without a game or genre filter": (
        "For across_genres, supply a search phrase and remove the game and genre filters."
    ),
    "The selected game or pinned source is outside the requested genre": (
        "Check the genre of the selected game or pin. Remove the genre filter to search all groups."
    ),
    "Semantic search requires a vector edition. Use anchored matching.": (
        "Semantic search is unavailable in this edition. Use anchored matching."
    ),
    "Unknown feedback receipt for this project and edition": (
        "Use a feedback receipt from the same project and edition."
    ),
    "Choose a specific evidence key from the active edition": MISSING_KEY,
    "Review pending feedback before adding further observations": (
        "An operator must review pending feedback before accepting more observations."
    ),
    "A pinned note was excluded by the reviewed project": (
        "The project excludes a pinned note. Remove that pin and try again."
    ),
    "Use distinct evidence keys in this edition": (
        "Choose distinct evidence keys from this edition. Browse the dataset to find replacements."
    ),
    "Unknown pinned reference": "Remove the unknown pin or choose evidence from this edition.",
    "The pinned source belongs to a different game": (
        "A pin belongs to another game. Remove the pin or clear the game filter."
    ),
    "The pinned source does not match the requested channel": (
        "A pin falls outside the source filter. Clear the filter or remove the pin."
    ),
    "Scope filters on consultation require the v0.4 edition": (
        "Remove the selection filters or connect to the v0.4 edition."
    ),
    "Flash returned an invalid answer. No turn was saved.": (
        "Flash could not produce a verified response. No turn was saved. Try a narrower question."
    ),
    "Daily Flash budget reached. No new request was sent.": (
        "The daily Flash limit has been reached. Local evidence search is still available."
    ),
    "The provider returned a different Flash deployment.": (
        "The Flash deployment changed. No response was accepted. Use local evidence search."
    ),
    "The model receipt failed validation.": (
        "The Flash response could not be verified. No turn was saved."
    ),
    "DeepSeek HTTP 401": "The provider declined the server key. Contact the server operator.",
    "DeepSeek HTTP 402": "The provider requires additional credit. Local search is available.",
    "DeepSeek HTTP 429": "The provider is rate limiting this service. Retry later.",
}
SHORTEN = frozenset(
    {
        "Shorten the game brief or playtest note",
        "Use a shorter game brief or playtest note",
        "Shorten the context to include the requested sources",
        "Shorten the game brief to include the selected notes",
        "Request exceeds study bounds",
        "Flash did not complete this turn. Try a shorter question.",
    }
)


def notice(error: Exception) -> str:
    """Never interpolate provider bodies, caller input, credentials or paths."""
    if isinstance(error, ValidationError):
        return INPUT
    text = str(error)
    if text in SHORTEN:
        return "Shorten the question, brief or playtest note and try again."
    if text.startswith(("DeepSeek network failure", "DeepSeek HTTP 5")):
        return "The provider could not complete this request. Retry later or use local search."
    return MESSAGES.get(text, INPUT if isinstance(error, ValueError) else SERVICE)
