from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict


@dataclass(frozen=True)
class SceneBinding:
    playlist: str


class SceneCatalogEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    playlist: str
    associations: dict[str, list[str]]


class Scenes:
    def __init__(self, ids: list[str] | None = None) -> None:
        self._ids = list(dict.fromkeys(ids or []))

    @classmethod
    def from_distribution(cls, probabilities: Mapping[str, float]) -> Scenes:
        ranked = sorted(probabilities.items(), key=lambda item: item[1], reverse=True)
        return cls([scene_id for scene_id, probability in ranked if probability > 0])

    def ids(self) -> list[str]:
        return list(self._ids)

    def __len__(self) -> int:
        return len(self._ids)

    def __bool__(self) -> bool:
        return bool(self._ids)

    def __getitem__(self, index: int) -> str:
        return self._ids[index]

    def __contains__(self, scene_id: object) -> bool:
        return scene_id in self._ids

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Scenes):
            return NotImplemented
        return set(self._ids) == set(other._ids)

    def __hash__(self) -> int:
        return hash(frozenset(self._ids))

    def __repr__(self) -> str:
        return f"Scenes({self._ids!r})"
