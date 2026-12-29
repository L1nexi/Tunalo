export type Locale = "zh" | "en"

export const DIMENSIONS = ["weather", "activity", "time", "season"] as const
export type Dimension = (typeof DIMENSIONS)[number]

export interface ActivityProfile {
  work_processes: string[]
  leisure_processes: string[]
  work_title_keywords: string[]
  leisure_title_keywords: string[]
}

export interface WeatherLocationProfile {
  name?: string
  latitude: number
  longitude: number
}

export interface EvergreenProfile {
  playlist: string
  share: number
}

export interface Profile {
  version: 5
  setup_complete: true
  wallpaper_engine_path: string
  language: Locale | null
  weather: {
    location: WeatherLocationProfile | null
  }
  scenes: Record<string, SceneProfile>
  evergreen: Record<string, EvergreenProfile>
  matching: {
    preference_tiers: Dimension[][]
  }
  disturbance: {
    startup_grace_seconds: number
    idle_before_switch_seconds: number
    cycle_interval_minutes: number
  }
  activity: ActivityProfile | null
}

export type Season = "spring" | "summer" | "autumn" | "winter"
export type TimeOfDay = "dawn" | "day" | "sunset" | "night"
export type Weather = "clear" | "cloudy" | "rain" | "snow"
export type Activity = "work" | "leisure"

export interface DimensionCues {
  season: Season
  time: TimeOfDay
  weather: Weather
  activity: Activity
}

export type Cue = DimensionCues[Dimension]

export type SceneSituation = {
  [D in Dimension]?: DimensionCues[D][]
}

export interface SceneProfile {
  name: string
  situation: SceneSituation
  playlist: string
}

export interface PlaylistScanResult {
  wallpaper_engine_path: string
  playlists: Array<{
    name: string
    item_count: number
  }>
}

export interface DetectedLocation {
  latitude: number
  longitude: number
  city?: string
}

export type WeatherType =
  | "clear"
  | "mainly_clear"
  | "partly_cloudy"
  | "overcast"
  | "fog"
  | "light_drizzle"
  | "drizzle"
  | "dense_drizzle"
  | "light_freezing_drizzle"
  | "dense_freezing_drizzle"
  | "light_rain"
  | "rain"
  | "heavy_rain"
  | "light_freezing_rain"
  | "heavy_freezing_rain"
  | "light_snow"
  | "snow"
  | "heavy_snow"
  | "snow_grains"
  | "light_rain_shower"
  | "rain_shower"
  | "violent_rain_shower"
  | "light_snow_shower"
  | "heavy_snow_shower"
  | "thunderstorm"
  | "thunderstorm_with_hail"
  | "strong_thunderstorm"
  | "strong_thunderstorm_with_hail"
  | "unknown"

export interface WeatherValidationResult {
  status: "valid"
  weather: { type: WeatherType }
}

export interface ValidationIssue {
  path: Array<string | number>
  code: string
  message: string
}

export interface ApiErrorPayload {
  error: string
  issues?: ValidationIssue[]
  stage?: "compile" | "persist"
  detail?: string
  reason?: string
  http_status?: number
}

export class ApiError extends Error {
  readonly status: number
  readonly payload: ApiErrorPayload

  constructor(status: number, payload: ApiErrorPayload) {
    super(payload.detail || payload.error)
    this.name = "ApiError"
    this.status = status
    this.payload = payload
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init)
  const payload = (await response.json()) as T | ApiErrorPayload
  if (!response.ok) {
    throw new ApiError(response.status, payload as ApiErrorPayload)
  }
  return payload as T
}

function jsonRequest(body: object, method: "POST" | "PUT" = "POST"): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }
}

export async function getProfile(): Promise<Profile | null> {
  try {
    const response = await requestJson<{ profile: Profile }>("/api/profile")
    return response.profile
  } catch (error) {
    if (error instanceof ApiError && error.status === 404 && error.payload.error === "profile_not_found") {
      return null
    }
    throw error
  }
}

export async function detectLocation(): Promise<DetectedLocation> {
  const response = await requestJson<{ location: DetectedLocation }>("/api/location-estimates", { method: "POST" })
  return response.location
}

export function validateWeatherConnection(location: WeatherLocationProfile): Promise<WeatherValidationResult> {
  return requestJson<WeatherValidationResult>("/api/weather-validations", jsonRequest({
    latitude: location.latitude,
    longitude: location.longitude,
  }))
}

export function scanPlaylists(wallpaperEnginePath: string): Promise<PlaylistScanResult> {
  return requestJson(
    "/api/wallpaper-engine/playlist-scans",
    jsonRequest({ wallpaper_engine_path: wallpaperEnginePath }),
  )
}

export async function createInitialProfile(profile: Profile, allowUnverifiedWeather = false): Promise<Profile> {
  const response = await requestJson<{ status: "created"; profile: Profile }>(
    allowUnverifiedWeather ? "/api/profile?allow_unverified_weather=1" : "/api/profile",
    jsonRequest(profile),
  )
  return response.profile
}

export async function applyProfile(profile: Profile, allowUnverifiedWeather = false): Promise<Profile> {
  const response = await requestJson<{ status: "applied"; profile: Profile }>(
    allowUnverifiedWeather ? "/api/profile?allow_unverified_weather=1" : "/api/profile",
    jsonRequest(profile, "PUT"),
  )
  return response.profile
}
