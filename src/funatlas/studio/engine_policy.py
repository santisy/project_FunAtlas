"""Select the operator's v0.5 policy before accepting untrusted input."""

import os

from .advisor import Policy

# Each route has a separate release decision. Studies always pass an explicit policy.
DEFAULT = Policy()
PROFILES = {
    "default": DEFAULT,
    "classic": Policy(),
    "study-passages": Policy(accounts="passages"),
    "study-verified": Policy(accounts="verified"),
    "study-experiment": Policy(accounts="verified", design="experiment"),
}


def configured() -> Policy:
    key = os.getenv("FUNATLAS_ENGINE", "default")
    if key not in PROFILES:
        raise ValueError("Set FUNATLAS_ENGINE to one of " + ", ".join(PROFILES))
    return PROFILES[key]
