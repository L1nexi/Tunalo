import { ApiError } from "@/api/profile"
import type { Locale, Profile, WeatherLocationProfile, WeatherType, WeatherValidationResult } from "@/api/profile"
import {
  activityConflicts,
  copyScene,
  createProfileDraft,
  hasValidEvergreen,
  hasValidLocation,
  hasValidPreferences,
  hasValidTiming,
  isLocationEmpty,
  isLocationSavable,
  isSceneReadyToPersist,
  locationKey,
  normalizePreferenceTiers,
  profileFingerprint,
} from "../model"
import type { EvergreenDraft, ProfileDraft } from "../model"
import { buildEvergreen } from "../model/evergreen"
import { requireNonNegativeInteger } from "../model/timing"
import { HistoryStack } from "./historyStack"

export type GlobalSaveStatus = "saved" | "saving"

export type WeatherSaveStatus =
  | "idle"
  | "validating"
  | "valid"
  | "unverified"
  | "rejected"
  | "unreachable"

export type UndoLabel = string | Record<Locale, string>

export interface WeatherSaveState {
  status: WeatherSaveStatus
  weatherType: WeatherType | null
  testedAt: number | null
  error: unknown
  pendingLocation: { latitude: number; longitude: number } | null
}

export interface AutosaveSnapshot {
  saveStatus: GlobalSaveStatus
  weatherState: WeatherSaveState
  hasLocalDraft: boolean
  canUndo: boolean
  canRedo: boolean
  lastError: unknown
  committedFingerprint: string
}

export interface AutosaveApi {
  applyProfile: (profile: Profile, allowUnverifiedWeather: boolean) => Promise<Profile>
  validateWeatherConnection?: (location: { latitude: number; longitude: number }) => Promise<WeatherValidationResult>
}

interface PendingRequest {
  profile: Profile
  fingerprint: string
  label: UndoLabel | null
  allowUnverifiedWeather: boolean
  weatherCheck: boolean
  recordHistory: boolean
  isUndoRedo: boolean
  hasStagedLocal: boolean
}

export function resolveUndoLabel(label: UndoLabel, locale: Locale): string {
  return typeof label === "string" ? label : label[locale]
}

function cloneJson<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T
}

function buildLocation(location: ProfileDraft["weather"]["location"]): WeatherLocationProfile | null {
  if (isLocationEmpty(location) || !hasValidLocation(location)) return null
  const trimmedName = location.name?.trim()
  return trimmedName
    ? { name: trimmedName, latitude: location.latitude, longitude: location.longitude }
    : { latitude: location.latitude, longitude: location.longitude }
}

/** Merge valid draft sections against fallback so local staged edits never block unrelated saves. */
export function buildPersistableProfile(
  draft: ProfileDraft,
  fallback: Profile,
  availablePlaylists: ReadonlySet<string> | null,
): { profile: Profile; hasStagedLocal: boolean } {
  let hasStagedLocal = false

  const trimmedPath = draft.wallpaper_engine_path.trim()
  let wallpaperEnginePath = fallback.wallpaper_engine_path
  if (trimmedPath) {
    wallpaperEnginePath = trimmedPath
  } else {
    hasStagedLocal = true
  }

  let weather: Profile["weather"]
  if (isLocationSavable(draft.weather.location)) {
    weather = { location: buildLocation(draft.weather.location) }
  } else {
    weather = cloneJson(fallback.weather)
    hasStagedLocal = true
  }

  const scenes: Profile["scenes"] = {}
  for (const [id, scene] of Object.entries(draft.scenes)) {
    if (isSceneReadyToPersist(scene, availablePlaylists)) {
      scenes[id] = copyScene(scene)
    } else {
      hasStagedLocal = true
      if (id in fallback.scenes) {
        scenes[id] = copyScene(fallback.scenes[id]!)
      }
    }
  }

  let evergreen: Profile["evergreen"]
  if (hasValidEvergreen(draft.evergreen, availablePlaylists)) {
    evergreen = buildEvergreen(draft.evergreen)
  } else {
    hasStagedLocal = true
    const filtered: Record<string, EvergreenDraft> = {}
    for (const [id, entry] of Object.entries(draft.evergreen)) {
      if (!entry.playlist && !(id in fallback.evergreen)) continue
      filtered[id] = entry
    }
    evergreen = hasValidEvergreen(filtered, availablePlaylists)
      ? buildEvergreen(filtered)
      : cloneJson(fallback.evergreen)
  }

  let matching: Profile["matching"]
  if (hasValidPreferences(draft.matching)) {
    matching = { preference_tiers: normalizePreferenceTiers(draft.matching.preference_tiers) }
  } else {
    matching = cloneJson(fallback.matching)
    hasStagedLocal = true
  }

  let disturbance: Profile["disturbance"]
  if (hasValidTiming(draft.disturbance)) {
    disturbance = {
      startup_grace_seconds: requireNonNegativeInteger(draft.disturbance.startup_grace_seconds),
      idle_before_switch_seconds: requireNonNegativeInteger(draft.disturbance.idle_before_switch_seconds),
      cycle_interval_minutes: requireNonNegativeInteger(draft.disturbance.cycle_interval_minutes),
    }
  } else {
    disturbance = cloneJson(fallback.disturbance)
    hasStagedLocal = true
  }

  let activity: Profile["activity"]
  if (activityConflicts(draft).length === 0) {
    activity = {
      work_processes: [...draft.activity.work_processes],
      leisure_processes: [...draft.activity.leisure_processes],
      work_title_keywords: [...draft.activity.work_title_keywords],
      leisure_title_keywords: [...draft.activity.leisure_title_keywords],
    }
  } else {
    activity = cloneJson(fallback.activity)
    hasStagedLocal = true
  }

  return {
    profile: {
      version: 5,
      setup_complete: true,
      wallpaper_engine_path: wallpaperEnginePath,
      language: draft.language,
      weather,
      scenes,
      evergreen,
      matching,
      disturbance,
      activity,
    },
    hasStagedLocal,
  }
}

function isWeatherRejection(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    error.payload.error === "weather_validation_failed" &&
    (error.payload.issues?.some((issue) => issue.code === "weather_location_invalid") ?? false)
  )
}

function isWeatherUnreachable(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    (error.payload.error === "weather_validation_unavailable" ||
      (error.payload.error === "weather_validation_failed" &&
        (error.payload.issues?.some((issue) => issue.code === "weather_api_quota_exceeded") ?? false)))
  )
}

export class AutosaveCoordinator {
  private readonly api: AutosaveApi
  private readonly history: HistoryStack<Profile, UndoLabel>
  private readonly verifiedLocations = new Set<string>()
  private readonly acceptedUnverifiedLocations = new Set<string>()
  private readonly listeners = new Set<(snapshot: AutosaveSnapshot) => void>()

  private committedProfile: Profile
  private committedFingerprint: string
  private targetProfile: Profile
  private targetFingerprint: string
  private saveStatus: GlobalSaveStatus = "saved"
  private weatherState: WeatherSaveState = {
    status: "idle",
    weatherType: null,
    testedAt: null,
    error: null,
    pendingLocation: null,
  }
  private hasLocalDraft = false
  private lastError: unknown = null
  private inFlight = false
  private inFlightIsUndoRedo = false
  private queued: PendingRequest | null = null

  constructor(
    initialProfile: Profile,
    api: AutosaveApi,
    options: { maxHistory?: number } = {},
  ) {
    this.api = api
    this.history = new HistoryStack<Profile, UndoLabel>({ maxSize: options.maxHistory ?? 30 })
    this.committedProfile = cloneJson(initialProfile)
    this.targetProfile = cloneJson(initialProfile)
    const initialDraft = createProfileDraft(this.committedProfile, this.committedProfile.language ?? "en")
    this.committedFingerprint = profileFingerprint(initialDraft)
    this.targetFingerprint = this.committedFingerprint
    const initialLoc = this.committedProfile.weather.location
    if (initialLoc !== null) {
      this.verifiedLocations.add(locationKey(initialLoc))
    }
  }

  subscribe(listener: (snapshot: AutosaveSnapshot) => void): () => void {
    this.listeners.add(listener)
    listener(this.getSnapshot())
    return () => {
      this.listeners.delete(listener)
    }
  }

  getCommittedProfile(): Profile {
    return cloneJson(this.committedProfile)
  }

  getSnapshot(): AutosaveSnapshot {
    return {
      saveStatus: this.saveStatus,
      weatherState: { ...this.weatherState },
      hasLocalDraft: this.hasLocalDraft,
      canUndo: this.history.canUndo,
      canRedo: this.history.canRedo,
      lastError: this.lastError,
      committedFingerprint: this.committedFingerprint,
    }
  }

  isLocationVerified(location: { latitude: number; longitude: number } | null): boolean {
    if (location === null) return true
    return this.verifiedLocations.has(locationKey(location))
  }

  private emit(): void {
    const snap = this.getSnapshot()
    for (const listener of this.listeners) {
      listener(snap)
    }
  }

  applyChange(
    draft: ProfileDraft,
    label: UndoLabel,
    options: {
      availablePlaylists: ReadonlySet<string>
      hasScannedPlaylists: boolean
      allowUnverifiedWeather?: boolean
      forceWeatherCheck?: boolean
    },
  ): boolean {
    const available = options.hasScannedPlaylists ? options.availablePlaylists : null
    const { profile: nextProfile, hasStagedLocal } = buildPersistableProfile(
      draft,
      this.targetProfile,
      available,
    )
    const nextFingerprint = profileFingerprint(
      createProfileDraft(nextProfile, nextProfile.language ?? "en"),
    )
    const targetLocKey = locationKey(this.targetProfile.weather.location)
    const nextLocKey = locationKey(nextProfile.weather.location)
    const locationChanged = nextLocKey !== targetLocKey

    if (nextFingerprint === this.targetFingerprint) {
      this.hasLocalDraft = hasStagedLocal
      if (options.forceWeatherCheck && nextProfile.weather.location !== null) {
        this.emit()
        void this.testCurrentLocation(nextProfile.weather.location)
        return !hasStagedLocal
      }
      if (
        options.allowUnverifiedWeather &&
        nextProfile.weather.location !== null &&
        !this.verifiedLocations.has(nextLocKey)
      ) {
        this.acceptedUnverifiedLocations.add(nextLocKey)
        this.weatherState = {
          status: "unverified",
          weatherType: null,
          testedAt: Date.now(),
          error: null,
          pendingLocation: null,
        }
      }
      this.emit()
      return !hasStagedLocal
    }

    const isVerified = nextProfile.weather.location !== null && this.verifiedLocations.has(nextLocKey)
    const needsWeatherCheck =
      nextProfile.weather.location !== null &&
      !options.allowUnverifiedWeather &&
      (Boolean(options.forceWeatherCheck) || (locationChanged && !isVerified))

    const allowBypass =
      Boolean(options.allowUnverifiedWeather) ||
      (!options.forceWeatherCheck && locationChanged && isVerified)

    this.hasLocalDraft = hasStagedLocal
    this.lastError = null
    this.targetProfile = cloneJson(nextProfile)
    this.targetFingerprint = nextFingerprint
    this.enqueue({
      profile: nextProfile,
      fingerprint: nextFingerprint,
      label,
      allowUnverifiedWeather: allowBypass,
      weatherCheck: needsWeatherCheck,
      recordHistory: true,
      isUndoRedo: false,
      hasStagedLocal,
    })
    return true
  }

  testOrCommitLocation(
    draft: ProfileDraft,
    label: UndoLabel,
    options: {
      availablePlaylists: ReadonlySet<string>
      hasScannedPlaylists: boolean
    },
  ): boolean {
    if (!isLocationSavable(draft.weather.location) || isLocationEmpty(draft.weather.location)) {
      return false
    }
    return this.applyChange(draft, label, {
      ...options,
      forceWeatherCheck: true,
    })
  }

  async testCurrentLocation(location: { latitude: number; longitude: number }): Promise<void> {
    if (!this.api.validateWeatherConnection) return
    const key = locationKey(location)
    this.weatherState = {
      status: "validating",
      weatherType: null,
      testedAt: null,
      error: null,
      pendingLocation: { ...location },
    }
    this.emit()
    try {
      const result = await this.api.validateWeatherConnection(location)
      this.verifiedLocations.add(key)
      this.acceptedUnverifiedLocations.delete(key)
      this.weatherState = {
        status: "valid",
        weatherType: result.weather.type,
        testedAt: Date.now(),
        error: null,
        pendingLocation: null,
      }
    } catch (error) {
      this.weatherState = {
        status: isWeatherRejection(error) ? "rejected" : "unreachable",
        weatherType: null,
        testedAt: Date.now(),
        error,
        pendingLocation: { ...location },
      }
    }
    this.emit()
  }

  markLocalDraft(dirty: boolean): void {
    if (this.hasLocalDraft === dirty) return
    this.hasLocalDraft = dirty
    this.emit()
  }

  resetWeatherState(): void {
    this.weatherState = {
      status: "idle",
      weatherType: null,
      testedAt: null,
      error: null,
      pendingLocation: null,
    }
    this.emit()
  }

  undo(): { profile: Profile; label: UndoLabel } | null {
    return this.applyHistory("undo")
  }

  redo(): { profile: Profile; label: UndoLabel } | null {
    return this.applyHistory("redo")
  }

  private applyHistory(direction: "undo" | "redo"): { profile: Profile; label: UndoLabel } | null {
    if (this.inFlight && !this.inFlightIsUndoRedo) return null
    const entry =
      direction === "undo"
        ? this.history.undo(this.targetProfile)
        : this.history.redo(this.targetProfile)
    if (!entry) return null

    const nextDraft = createProfileDraft(entry.snapshot, entry.snapshot.language ?? "en")
    const nextFingerprint = profileFingerprint(nextDraft)
    const loc = entry.snapshot.weather.location
    const locKey = locationKey(loc)
    const allowBypass =
      loc === null ||
      this.verifiedLocations.has(locKey) ||
      this.acceptedUnverifiedLocations.has(locKey)

    this.hasLocalDraft = false
    this.lastError = null
    this.targetProfile = cloneJson(entry.snapshot)
    this.targetFingerprint = nextFingerprint
    this.enqueue({
      profile: entry.snapshot,
      fingerprint: nextFingerprint,
      label: entry.label,
      allowUnverifiedWeather: allowBypass,
      weatherCheck: false,
      recordHistory: false,
      isUndoRedo: true,
      hasStagedLocal: false,
    })
    return { profile: cloneJson(entry.snapshot), label: entry.label }
  }

  private enqueue(request: PendingRequest): void {
    if (this.inFlight) {
      if (this.queued && !request.isUndoRedo) {
        this.queued = {
          ...request,
          recordHistory: this.queued.recordHistory || request.recordHistory,
          hasStagedLocal: request.hasStagedLocal,
        }
      } else {
        this.queued = request
      }
      return
    }
    void this.run(request)
  }

  private async run(request: PendingRequest): Promise<void> {
    this.inFlight = true
    this.inFlightIsUndoRedo = request.isUndoRedo
    if (request.weatherCheck) {
      this.saveStatus = "saved"
      this.weatherState = {
        status: "validating",
        weatherType: null,
        testedAt: null,
        error: null,
        pendingLocation: request.profile.weather.location
          ? { ...request.profile.weather.location }
          : null,
      }
    } else {
      this.saveStatus = "saving"
    }
    this.emit()

    try {
      const committed = await this.api.applyProfile(request.profile, request.allowUnverifiedWeather)
      const previousCommitted = cloneJson(this.committedProfile)
      const previousCommittedFingerprint = this.committedFingerprint
      const committedDraft = createProfileDraft(committed, committed.language ?? "en")
      const committedFingerprint = profileFingerprint(committedDraft)

      if (
        request.recordHistory &&
        request.label !== null &&
        committedFingerprint !== previousCommittedFingerprint
      ) {
        this.history.record(previousCommitted, request.label)
      }

      this.committedProfile = cloneJson(committed)
      this.committedFingerprint = committedFingerprint
      this.hasLocalDraft = request.hasStagedLocal

      const committedLoc = committed.weather.location
      const committedLocKey = locationKey(committedLoc)

      if (committedLoc === null) {
        this.weatherState = {
          status: "idle",
          weatherType: null,
          testedAt: null,
          error: null,
          pendingLocation: null,
        }
      } else if (request.weatherCheck) {
        this.verifiedLocations.add(committedLocKey)
        this.acceptedUnverifiedLocations.delete(committedLocKey)
        let weatherType: WeatherType | null = null
        if (this.api.validateWeatherConnection) {
          try {
            const check = await this.api.validateWeatherConnection(committedLoc)
            weatherType = check.weather.type
          } catch {
            // Save already succeeded; omit optional weather readout if second check fails.
          }
        }
        this.weatherState = {
          status: "valid",
          weatherType,
          testedAt: Date.now(),
          error: null,
          pendingLocation: null,
        }
      } else if (request.allowUnverifiedWeather && !this.verifiedLocations.has(committedLocKey)) {
        this.acceptedUnverifiedLocations.add(committedLocKey)
        this.weatherState = {
          status: "unverified",
          weatherType: null,
          testedAt: Date.now(),
          error: null,
          pendingLocation: null,
        }
      } else if (request.isUndoRedo) {
        if (
          this.acceptedUnverifiedLocations.has(committedLocKey) &&
          !this.verifiedLocations.has(committedLocKey)
        ) {
          this.weatherState = {
            status: "unverified",
            weatherType: null,
            testedAt: Date.now(),
            error: null,
            pendingLocation: null,
          }
        } else if (
          this.weatherState.status === "rejected" ||
          this.weatherState.status === "unreachable" ||
          this.weatherState.status === "unverified"
        ) {
          this.weatherState = {
            status: "idle",
            weatherType: null,
            testedAt: null,
            error: null,
            pendingLocation: null,
          }
        }
      }
      this.lastError = null
    } catch (error) {
      if (!this.queued) {
        this.targetProfile = cloneJson(this.committedProfile)
        this.targetFingerprint = this.committedFingerprint
      }
      if (request.weatherCheck) {
        this.weatherState = {
          status: isWeatherRejection(error)
            ? "rejected"
            : isWeatherUnreachable(error)
              ? "unreachable"
              : "rejected",
          weatherType: null,
          testedAt: Date.now(),
          error,
          pendingLocation: request.profile.weather.location
            ? { ...request.profile.weather.location }
            : null,
        }
        this.hasLocalDraft = true
      } else {
        this.lastError = error
        this.hasLocalDraft = true
      }
    } finally {
      this.inFlight = false
      this.inFlightIsUndoRedo = false
      const next = this.queued
      this.queued = null
      if (next) {
        await this.run(next)
      } else {
        this.saveStatus = "saved"
        this.emit()
      }
    }
  }
}
