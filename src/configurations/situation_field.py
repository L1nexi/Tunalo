from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer

from core.models.selection import Activity, Season, TimeOfDay, Weather
from core.models.situation import Situation


class _SituationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    season: frozenset[Season] = Field(default=frozenset(), min_length=1)
    time: frozenset[TimeOfDay] = Field(default=frozenset(), min_length=1)
    weather: frozenset[Weather] = Field(default=frozenset(), min_length=1)
    activity: frozenset[Activity] = Field(default=frozenset(), min_length=1)


def _validate_situation(value: object) -> Situation:
    """Validate a raw mapping into a ``Situation``.

    Raises:
        ValidationError: If the payload structure or cues are invalid.
        ValueError: If no cues are provided in any dimension.
    """
    if isinstance(value, Situation):
        return value
    payload = _SituationPayload.model_validate(value)
    return Situation(
        season=payload.season,
        time=payload.time,
        weather=payload.weather,
        activity=payload.activity,
    )


SituationField = Annotated[
    Situation,
    BeforeValidator(_validate_situation),
    PlainSerializer(lambda situation: situation.to_dict(), return_type=dict[str, list[str]]),
]
