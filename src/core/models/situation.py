from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from core.models.selection import Activity, Cue, Dimension, Season, TimeOfDay, Weather


def _freeze_cues[T: Cue](values: Iterable[T], expected: type[T], name: str) -> frozenset[T]:
    """Validate and freeze cues belonging to one dimension.

    Raises:
        TypeError: If ``values`` is a string/bytes or contains an element that is not an instance of ``expected``.
    """
    if isinstance(values, (str, bytes)):
        raise TypeError(f"{name} cues must be an iterable of {expected.__name__}, not {type(values).__name__}")
    frozen: list[T] = []
    for item in values:
        if not isinstance(item, expected):
            raise TypeError(f"{name} cue must be {expected.__name__}, got {item!r}")
        frozen.append(item)
    return frozenset(frozen)


@dataclass(frozen=True)
class Situation:
    season: frozenset[Season] = frozenset()
    time: frozenset[TimeOfDay] = frozenset()
    weather: frozenset[Weather] = frozenset()
    activity: frozenset[Activity] = frozenset()

    def __init__(
        self,
        *,
        season: Iterable[Season] = (),
        time: Iterable[TimeOfDay] = (),
        weather: Iterable[Weather] = (),
        activity: Iterable[Activity] = (),
    ) -> None:
        """Build an immutable situation grouped by dimension.

        Raises:
            TypeError: If any dimension receives a string/bytes or a cue of the wrong type.
            ValueError: If no cues are provided in any dimension.
        """
        frozen_season = _freeze_cues(season, Season, "season")
        frozen_time = _freeze_cues(time, TimeOfDay, "time")
        frozen_weather = _freeze_cues(weather, Weather, "weather")
        frozen_activity = _freeze_cues(activity, Activity, "activity")
        if not (frozen_season or frozen_time or frozen_weather or frozen_activity):
            raise ValueError("A situation must contain at least one cue")
        object.__setattr__(self, "season", frozen_season)
        object.__setattr__(self, "time", frozen_time)
        object.__setattr__(self, "weather", frozen_weather)
        object.__setattr__(self, "activity", frozen_activity)

    @property
    def dimensions(self) -> frozenset[Dimension]:
        return frozenset(self.by_dimension())

    def cues_for(self, dimension: Dimension) -> frozenset[Cue]:
        match dimension:
            case Dimension.SEASON:
                return self.season
            case Dimension.TIME:
                return self.time
            case Dimension.WEATHER:
                return self.weather
            case Dimension.ACTIVITY:
                return self.activity

    def by_dimension(self) -> dict[Dimension, frozenset[Cue]]:
        groups: dict[Dimension, frozenset[Cue]] = {}
        for dimension in Dimension:
            cues = self.cues_for(dimension)
            if cues:
                groups[dimension] = cues
        return groups

    def to_dict(self) -> dict[str, list[str]]:
        return {dimension.value: sorted(cue.value for cue in cues) for dimension, cues in self.by_dimension().items()}
