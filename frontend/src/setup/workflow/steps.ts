import type { PlaylistScanResult } from "@/api/profile"
import {
  activityConflicts,
  evergreenFingerprint,
  hasValidEvergreen,
  hasValidLocation,
  hasValidPreferences,
  hasValidScenes,
  hasValidTiming,
  preferenceFingerprint,
  sceneFingerprint,
} from "@/setup/profile/model"
import type { ProfileDraft } from "@/setup/profile/model"

export const STEP_ORDER = [
  "wallpaper",
  "weather",
  "scenes",
  "scheduling",
  "activity",
  "review",
] as const

export type StepId = (typeof STEP_ORDER)[number]
export type EditableStepId = Exclude<StepId, "review">

export interface StepEvaluation {
  validity: Record<EditableStepId, boolean>
  conflicts: string[]
  scenesErrorTab: "scenes" | "evergreen"
}

export function stepFingerprint(draft: ProfileDraft, id: EditableStepId): string {
  switch (id) {
    case "wallpaper": return JSON.stringify(draft.wallpaper_engine_path)
    case "weather": return JSON.stringify(draft.weather)
    case "scenes": return JSON.stringify([sceneFingerprint(draft.scenes), evergreenFingerprint(draft.evergreen)])
    case "scheduling": return JSON.stringify([preferenceFingerprint(draft.matching), draft.disturbance])
    case "activity": return JSON.stringify(draft.activity)
  }
}

export function stepForIssue(path: Array<string | number>): StepId {
  const root = path[0]
  if (root === "wallpaper_engine_path") return "wallpaper"
  if (root === "weather") return "weather"
  if (root === "scenes" || root === "evergreen") return "scenes"
  if (root === "matching" || root === "disturbance") return "scheduling"
  if (root === "activity") return "activity"
  return "review"
}

export function evaluateSteps(
  draft: ProfileDraft,
  wallpaperReady: boolean,
  playlists: PlaylistScanResult["playlists"],
): StepEvaluation {
  const available = new Set(playlists.map((playlist) => playlist.name))
  const hasAnyTarget = Object.keys(draft.scenes).length > 0 || Object.keys(draft.evergreen).length > 0
  const scenesListValid = hasValidScenes(draft.scenes, available)
  const evergreenValid = hasValidEvergreen(draft.evergreen, available)
  const scenesValid = hasAnyTarget && scenesListValid && evergreenValid
  const conflicts = activityConflicts(draft)

  return {
    validity: {
      wallpaper: wallpaperReady,
      weather: hasValidLocation(draft.weather.location),
      scenes: scenesValid,
      scheduling: hasValidTiming(draft.disturbance) && hasValidPreferences(draft.matching),
      activity: conflicts.length === 0,
    },
    conflicts,
    scenesErrorTab: scenesListValid && !evergreenValid ? "evergreen" : "scenes",
  }
}
