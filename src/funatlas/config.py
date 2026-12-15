"""Local defaults match PostgreSQL peer authentication. No secrets are required."""

import os
from dataclasses import dataclass, field
from pathlib import Path

PACKAGE = Path(__file__).parent


@dataclass(frozen=True)
class Settings:
    dsn: str = field(
        default_factory=lambda: os.getenv("FUNATLAS_DB", "postgresql:///funatlas"), repr=False
    )
    schema: str = field(default_factory=lambda: os.getenv("FUNATLAS_SCHEMA", "funatlas"))
    cache: Path = field(
        default_factory=lambda: Path(os.getenv("FUNATLAS_CACHE", ".cache")).resolve()
    )
    static: Path = field(
        default_factory=lambda: Path(os.getenv("FUNATLAS_WEB", "web/dist")).resolve()
    )
