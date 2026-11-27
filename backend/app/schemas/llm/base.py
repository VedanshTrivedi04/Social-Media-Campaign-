from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class LLMModel(BaseModel):
    """Base for schemas the model fills in. Unknown keys are dropped, strings are trimmed.

    Platform character limits are deliberately not encoded here: they are checked by
    `app.ai.validators` so that over-long output can be repaired instead of discarded.
    """

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)
