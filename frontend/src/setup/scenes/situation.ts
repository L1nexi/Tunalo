import type { Cue, Dimension, DimensionCues, SceneSituation } from "@/api/profile"

export const SCENE_DIMENSIONS: Dimension[] = ["time", "activity", "season", "weather"]

export const SCENE_CUES: { [D in Dimension]: readonly DimensionCues[D][] } = {
  time: ["dawn", "day", "sunset", "night"],
  activity: ["work", "leisure"],
  season: ["spring", "summer", "autumn", "winter"],
  weather: ["clear", "cloudy", "rain", "snow"],
}

export function situationKey(situation: SceneSituation): string {
  return SCENE_DIMENSIONS.map((dimension) => {
    const cues: readonly Cue[] = situation[dimension] ?? []
    return [...cues].sort().join(",")
  }).join("|")
}
