import type { ActivityProfile, Dimension, Locale, Profile, SceneProfile, WeatherLocationProfile } from "@/api/profile"
import { copyActivity } from "./activity"
import { buildEvergreen, evergreenFromProfile, sortedEvergreen } from "./evergreen"
import type { EvergreenDraft } from "./evergreen"
import { hasValidPreferences, normalizePreferenceTiers } from "./preferences"
import { copyScenes, sortedScenes } from "./scenes"
import { DISTURBANCE_PRESETS, hasValidTiming, requireNonNegativeInteger } from "./timing"

export interface ProfileDraft {
  version: 5
  setup_complete: true
  wallpaper_engine_path: string
  language: Locale | null
  weather: {
    location: {
      name?: string
      latitude: number | null
      longitude: number | null
    }
  }
  scenes: Record<string, SceneProfile>
  evergreen: Record<string, EvergreenDraft>
  matching: {
    preference_tiers: Dimension[][]
  }
  disturbance: {
    startup_grace_seconds: number | null
    idle_before_switch_seconds: number | null
    cycle_interval_minutes: number | null
  }
  activity: ActivityProfile
}

export function createProfileDraft(profile: Profile | null, locale: Locale): ProfileDraft {
  if (profile !== null) {
    return {
      version: 5,
      setup_complete: true,
      wallpaper_engine_path: profile.wallpaper_engine_path,
      language: profile.language,
      weather: {
        location: {
          name: profile.weather.location?.name ?? "",
          latitude: profile.weather.location?.latitude ?? null,
          longitude: profile.weather.location?.longitude ?? null,
        },
      },
      scenes: copyScenes(profile.scenes),
      evergreen: evergreenFromProfile(profile.evergreen),
      matching: { preference_tiers: normalizePreferenceTiers(profile.matching.preference_tiers) },
      disturbance: { ...profile.disturbance },
      activity: copyActivity(profile.activity),
    }
  }

  return {
    version: 5,
    setup_complete: true,
    wallpaper_engine_path: "",
    language: locale,
    weather: {
      location: {
        name: "",
        latitude: null,
        longitude: null,
      },
    },
    scenes: {},
    evergreen: {},
    matching: {
      preference_tiers: [],
    },
    disturbance: { ...DISTURBANCE_PRESETS.balanced },
    activity: copyActivity(null),
  }
}

export function isLocationEmpty(location: ProfileDraft["weather"]["location"]): boolean {
  return location.latitude === null && location.longitude === null
}

export function isLocationPartial(location: ProfileDraft["weather"]["location"]): boolean {
  return (location.latitude === null) !== (location.longitude === null)
}

export function isValidLatitude(value: number | null): value is number {
  return value !== null && Number.isFinite(value) && value >= -90 && value <= 90
}

export function isValidLongitude(value: number | null): value is number {
  return value !== null && Number.isFinite(value) && value >= -180 && value <= 180
}

export function hasValidLocation(
  location: ProfileDraft["weather"]["location"],
): location is WeatherLocationProfile {
  return isValidLatitude(location.latitude) && isValidLongitude(location.longitude)
}

export function isLocationSavable(location: ProfileDraft["weather"]["location"]): boolean {
  return isLocationEmpty(location) || hasValidLocation(location)
}

export function locationKey(location: WeatherLocationProfile | null): string {
  return location === null ? "" : `${location.latitude},${location.longitude}`
}

export function buildProfile(draft: ProfileDraft): Profile {
  const location = draft.weather.location
  let builtLocation: WeatherLocationProfile | null = null
  if (!isLocationEmpty(location)) {
    if (!hasValidLocation(location)) {
      throw new Error("invalid_location_coordinates")
    }
    const trimmedName = location.name?.trim()
    builtLocation = trimmedName
      ? {
          name: trimmedName,
          latitude: location.latitude,
          longitude: location.longitude,
        }
      : {
          latitude: location.latitude,
          longitude: location.longitude,
        }
  }
  if (!draft.wallpaper_engine_path.trim()) {
    throw new Error("wallpaper_engine_path_required")
  }
  if (!hasValidPreferences(draft.matching)) {
    throw new Error("invalid_preference_tiers")
  }
  if (!hasValidTiming(draft.disturbance)) {
    throw new Error("non_negative_integer_required")
  }

  return {
    version: 5,
    setup_complete: true,
    wallpaper_engine_path: draft.wallpaper_engine_path.trim(),
    language: draft.language,
    weather: {
      location: builtLocation,
    },
    scenes: copyScenes(draft.scenes),
    evergreen: buildEvergreen(draft.evergreen),
    matching: { preference_tiers: normalizePreferenceTiers(draft.matching.preference_tiers) },
    disturbance: {
      startup_grace_seconds: requireNonNegativeInteger(draft.disturbance.startup_grace_seconds),
      idle_before_switch_seconds: requireNonNegativeInteger(draft.disturbance.idle_before_switch_seconds),
      cycle_interval_minutes: requireNonNegativeInteger(draft.disturbance.cycle_interval_minutes),
    },
    activity: {
      work_processes: [...draft.activity.work_processes],
      leisure_processes: [...draft.activity.leisure_processes],
      work_title_keywords: [...draft.activity.work_title_keywords],
      leisure_title_keywords: [...draft.activity.leisure_title_keywords],
    },
  }
}

export function profileFingerprint(draft: ProfileDraft): string {
  return JSON.stringify({
    version: draft.version,
    setup_complete: draft.setup_complete,
    wallpaper_engine_path: draft.wallpaper_engine_path.trim(),
    language: draft.language,
    weather: {
      location: {
        latitude: draft.weather.location.latitude,
        longitude: draft.weather.location.longitude,
      },
    },
    scenes: sortedScenes(draft.scenes),
    evergreen: sortedEvergreen(draft.evergreen),
    matching: { preference_tiers: normalizePreferenceTiers(draft.matching.preference_tiers) },
    disturbance: draft.disturbance,
    activity: draft.activity,
  })
}
