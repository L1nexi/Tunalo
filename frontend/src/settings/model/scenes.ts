import type { SceneProfile, SceneSituation } from "@/api/profile"
import type { ProfileDraft } from "./draft"

export function playlistBindingStatus(
  playlist: string,
  available: ReadonlySet<string> | null,
): "bound" | "unbound" | "unavailable" {
  if (!playlist) return "unbound"
  if (available === null) return "bound"
  return available.has(playlist) ? "bound" : "unavailable"
}

export function isSceneReadyToPersist(
  scene: SceneProfile,
  available: ReadonlySet<string> | null,
): boolean {
  return (
    scene.name.trim().length > 0 &&
    Object.values(scene.situation).some((cues) => cues.length > 0) &&
    playlistBindingStatus(scene.playlist, available) === "bound"
  )
}

export function hasValidScenes(
  scenes: ProfileDraft["scenes"],
  available: ReadonlySet<string> | null,
): boolean {
  return Object.values(scenes).every((scene) => isSceneReadyToPersist(scene, available))
}

export function hasUnboundOrUnavailableScenes(
  scenes: ProfileDraft["scenes"],
  available: ReadonlySet<string>,
): boolean {
  return Object.values(scenes).some((scene) => playlistBindingStatus(scene.playlist, available) !== "bound")
}

function copySituation(situation: SceneSituation, sort = false): SceneSituation {
  const copy: SceneSituation = {}
  const clone = <T extends string>(items: T[] | undefined): T[] | undefined => {
    if (!items?.length) return undefined
    return sort ? [...items].sort() : [...items]
  }
  const weather = clone(situation.weather)
  const activity = clone(situation.activity)
  const time = clone(situation.time)
  const season = clone(situation.season)
  if (weather) copy.weather = weather
  if (activity) copy.activity = activity
  if (time) copy.time = time
  if (season) copy.season = season
  return copy
}

export function copyScene(scene: SceneProfile): SceneProfile {
  return {
    ...scene,
    situation: copySituation(scene.situation),
  }
}

export function copyScenes(scenes: ProfileDraft["scenes"]): ProfileDraft["scenes"] {
  return Object.fromEntries(Object.entries(scenes).map(([id, scene]) => [id, copyScene(scene)]))
}

export function sortedScenes(scenes: ProfileDraft["scenes"]): ProfileDraft["scenes"] {
  return Object.fromEntries(
    Object.entries(scenes)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([id, scene]) => [
        id,
        {
          name: scene.name,
          playlist: scene.playlist,
          situation: copySituation(scene.situation, true),
        },
      ]),
  )
}
