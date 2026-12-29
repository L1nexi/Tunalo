import type { Cue, Dimension, SceneSituation } from "@/api/profile"

export type ScenePresetGroup = Dimension | "time_activity"

export type ScenePresetId =
  | Cue
  | `${"day" | "night"}_${"work" | "leisure"}`

export interface ScenePreset {
  id: ScenePresetId
  situation: SceneSituation
}

export const PRESET_GROUPS = ["season", "time", "activity", "weather", "time_activity"] as const

export const SCENE_PRESETS: Record<ScenePresetGroup, ScenePreset[]> = {
  season: [
    { id: "spring", situation: { season: ["spring"] } },
    { id: "summer", situation: { season: ["summer"] } },
    { id: "autumn", situation: { season: ["autumn"] } },
    { id: "winter", situation: { season: ["winter"] } },
  ],
  time: [
    { id: "dawn", situation: { time: ["dawn"] } },
    { id: "day", situation: { time: ["day"] } },
    { id: "sunset", situation: { time: ["sunset"] } },
    { id: "night", situation: { time: ["night"] } },
  ],
  activity: [
    { id: "work", situation: { activity: ["work"] } },
    { id: "leisure", situation: { activity: ["leisure"] } },
  ],
  weather: [
    { id: "clear", situation: { weather: ["clear"] } },
    { id: "cloudy", situation: { weather: ["cloudy"] } },
    { id: "rain", situation: { weather: ["rain"] } },
    { id: "snow", situation: { weather: ["snow"] } },
  ],
  time_activity: [
    { id: "day_work", situation: { time: ["day"], activity: ["work"] } },
    { id: "day_leisure", situation: { time: ["day"], activity: ["leisure"] } },
    { id: "night_work", situation: { time: ["night"], activity: ["work"] } },
    { id: "night_leisure", situation: { time: ["night"], activity: ["leisure"] } },
  ],
}
