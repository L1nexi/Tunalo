import type { Cue, Dimension, DimensionCues, SceneSituation } from "@/api/profile"

export const SCENE_DIMENSIONS: Dimension[] = ["season", "time", "weather", "activity"]

export const SCENE_CUES: { [D in Dimension]: readonly DimensionCues[D][] } = {
  season: ["spring", "summer", "autumn", "winter"],
  time: ["dawn", "day", "sunset", "night"],
  weather: ["clear", "cloudy", "rain", "snow"],
  activity: ["work", "leisure"],
}

export function situationKey(situation: SceneSituation): string {
  return SCENE_DIMENSIONS.map((dimension) => {
    const cues: readonly Cue[] = situation[dimension] ?? []
    return [...cues].sort().join(",")
  }).join("|")
}

export function listSituationCues(situation: SceneSituation): Cue[] {
  return SCENE_DIMENSIONS.flatMap((dimension) => situation[dimension] ?? [])
}
