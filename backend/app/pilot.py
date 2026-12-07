"""Privacy-safe anonymous feedback writer for the Stage 11 Philly pilot."""

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from uuid import uuid4

from .schemas import PilotFeedbackRequest, PilotFeedbackResponse

LOGGER = logging.getLogger(__name__)


class PilotLog:
    """Append-only JSONL log storing anonymous pilot verdicts without PII or coordinates."""

    def __init__(self, path: Path | None):
        self.path = path
        self._lock = Lock()

    def record(self, payload: PilotFeedbackRequest) -> PilotFeedbackResponse:
        feedback_id = str(uuid4())
        top3_saved = payload.verdict == "no" and payload.selected_category != payload.top_category
        entry = {
            "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "feedback_id": feedback_id,
            "participant_id": payload.participant_id,
            "source_mode": payload.source_mode,
            "top_category": payload.top_category,
            "selected_category": payload.selected_category,
            "verdict": payload.verdict,
            "top3_saved": top3_saved,
            "clicked_311": payload.clicked_311,
            "note": payload.note,
        }
        persisted = False
        if self.path is not None:
            with self._lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(entry) + "\n")
            persisted = True

        LOGGER.info(
            "Pilot feedback id=%s mode=%s top=%s selected=%s verdict=%s top3_saved=%s clicked=%s",
            feedback_id,
            payload.source_mode,
            payload.top_category,
            payload.selected_category,
            payload.verdict,
            top3_saved,
            payload.clicked_311,
        )
        return PilotFeedbackResponse(
            feedback_id=feedback_id,
            persisted=persisted,
            top3_saved=top3_saved,
        )
