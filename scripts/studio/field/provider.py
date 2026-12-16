"""Limit recovery for bulk data collection to one metered retry after a bad gateway."""

import logging
import time
from typing import Any

from funatlas.flash import Completion, FlashHTTPError
from funatlas.studio.design_model import DesignModel


class FieldModel(DesignModel):
    def measure(self, stage: str, body: dict[str, Any]) -> Completion:
        try:
            return super().measure(stage, body)
        except FlashHTTPError as exc:
            if exc.status != 502:
                raise
        logging.warning(
            "Flash returned HTTP 502 at %s. Keeping the reservation and retrying once.", stage
        )
        time.sleep(4)
        return super().measure(stage, body)
