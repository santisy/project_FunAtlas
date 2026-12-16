"""Distinguish an installed index, a configured server and a verified provider reply."""

import os
import sqlite3
from pathlib import Path
from typing import Any

from .billing import SCALE
from .design_model import METER, DesignModel, committed_today, daily_ceiling
from .service import Library

UNAVAILABLE = {
    "off": "Live consultation is off. Local evidence search remains available.",
    "daily_limit": "The local daily Flash limit has been reached. Local search remains available. Refresh after 00:00 UTC.",
    "meter_error": "The local Flash meter cannot be read. Check its configuration. Local search remains available.",
}


def consultation_status(model: object | None) -> str:
    """Only a coarse flag is safe for the browser and the MCP instructions."""
    if model is None:
        return "off"
    if isinstance(model, DesignModel):
        try:
            if committed_today(model.path) >= model.daily_limit:
                return "daily_limit"
        except (ValueError, OSError, sqlite3.Error):
            return "meter_error"
    return "configured"


def diagnose(lib: Library, version: str, meter: Path = METER) -> dict[str, Any]:
    """Private CLI output. No provider object, reservations, project data or credential values."""
    result: dict[str, Any] = {
        "version": version,
        "dataset": lib.pack.revision,
        "catalog_games": len(lib.pack.catalog),
        "installed_index": lib.edition,
        "retrieval": "vectors_and_text" if lib.encoder is not None else "text",
        "mcp_session_started": False,
        "provider_requests": 0,
    }
    if version == "v02":
        return {**result, "consultation": "pilot"}
    configured = bool(os.environ.get("DEEPSEEK_API_KEY", "").strip())
    result["provider_key_present"] = configured
    try:
        ceiling = daily_ceiling()
        used = committed_today(meter)
    except (ValueError, OSError, sqlite3.Error):
        return {**result, "consultation": "meter_error"}
    result["daily_limit_cny"] = ceiling / SCALE
    result["remaining_at_peak_cny"] = max(0, ceiling - used) / SCALE
    if not configured:
        result["consultation"] = "missing_key"
    elif used >= ceiling:
        result["consultation"] = "daily_limit"
    else:
        result["consultation"] = "configured_unverified"
    return result
