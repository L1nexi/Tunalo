import type { SceneProfile, SceneSituation } from "@/api/profile"
import type { ProfileDraft } from "./draft"

export function playlistBindingStatus(
  playlist: string,
  available: ReadonlySet<string>,
): "bound" | "unbound" | "unavailable" {
  if (!playlist) return "unbound"
  return available.has(playlist) ? "bound" : "unavailable"
}

export function hasValidScenes(
  scenes: ProfileDraft["scenes"],
  available: ReadonlySet<string>,
): boolean {
  return Object.values(scenes).every(
    (scene) =>
      scene.name.trim().length > 0 &&
      Object.values(scene.situation).some((cues) => cues.length > 0) &&
      playlistBindingStatus(scene.playlist, available) === "bound",
  )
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

/** 场景映射的规范化指纹，供整体与分步指纹共用同一语义。 */
export function sceneFingerprint(scenes: ProfileDraft["scenes"]): string {
  return JSON.stringify(sortedScenes(scenes))
}
