import type { Page } from "@playwright/test"
import type { Profile } from "../../src/api/profile"

export const defaultPlaylists = [
  { name: "CASUAL_ANIME", item_count: 60 },
  { name: "LOFI_RAIN", item_count: 24 },
  { name: "MINIMAL_STUDIO", item_count: 42 },
  { name: "EMPTY_LIST", item_count: 0 },
]

export const baseProfile: Profile = {
  version: 5,
  setup_complete: true,
  wallpaper_engine_path: "C:\\Wallpaper Engine\\wallpaper64.exe",
  language: "zh",
  weather: {
    location: { latitude: 31.2304, longitude: 121.4737 },
  },
  scenes: {
    day_work: {
      name: "日间工作",
      playlist: "MINIMAL_STUDIO",
      situation: { time: ["day"], activity: ["work"] },
    },
  },
  evergreen: {},
  matching: { preference_tiers: [["weather"]] },
  disturbance: {
    startup_grace_seconds: 15,
    idle_before_switch_seconds: 20,
    cycle_interval_minutes: 15,
  },
  activity: {
    work_processes: ["code.exe"],
    leisure_processes: [],
    work_title_keywords: [],
    leisure_title_keywords: [],
  },
}

export interface MockApiController {
  getCommitted: () => Profile
  getPutCount: () => number
  getLastPutQuery: () => string
}

export async function mockTunaloApi(
  page: Page,
  options: {
    initialProfile?: Profile | null
    playlists?: Array<{ name: string; item_count: number }>
    onPut?: (profile: Profile, query: URLSearchParams) => { status: number; body: unknown } | null
    weatherValidation?: () => { status: number; body: unknown }
  } = {},
): Promise<MockApiController> {
  let committed: Profile | null = options.initialProfile === undefined
    ? structuredClone(baseProfile)
    : options.initialProfile
      ? structuredClone(options.initialProfile)
      : null
  let putCount = 0
  let lastPutQuery = ""
  const playlists = options.playlists ?? defaultPlaylists

  await page.route(/\/api\/profile(?:\?.*)?$/, async (route) => {
    const method = route.request().method()
    const url = new URL(route.request().url())
    if (method === "GET") {
      if (committed === null) {
        await route.fulfill({ status: 404, json: { error: "profile_not_found" } })
      } else {
        await route.fulfill({ json: { profile: committed } })
      }
      return
    }
    const payload = route.request().postDataJSON() as Profile
    if (method === "POST") {
      committed = structuredClone(payload)
      await route.fulfill({ status: 201, json: { status: "created", profile: committed } })
      return
    }
    if (method === "PUT") {
      putCount++
      lastPutQuery = url.search
      const custom = options.onPut?.(payload, url.searchParams)
      if (custom) {
        if (custom.status >= 200 && custom.status < 300) {
          committed = structuredClone(payload)
        }
        await route.fulfill({ status: custom.status, json: custom.body })
        return
      }
      committed = structuredClone(payload)
      await route.fulfill({ status: 200, json: { status: "applied", profile: committed } })
    }
  })

  await page.route("**/api/wallpaper-engine/detections", async (route) => {
    await route.fulfill({
      status: 200,
      json: { wallpaper_engine_path: baseProfile.wallpaper_engine_path },
    })
  })

  await page.route("**/api/wallpaper-engine/playlist-scans", async (route) => {
    const body = route.request().postDataJSON() as { wallpaper_engine_path?: string }
    if (!body.wallpaper_engine_path?.trim()) {
      await route.fulfill({
        status: 422,
        json: { error: "invalid_wallpaper_engine_request" },
      })
      return
    }
    await route.fulfill({
      status: 201,
      json: { wallpaper_engine_path: body.wallpaper_engine_path, playlists },
    })
  })

  await page.route("**/api/weather-validations", async (route) => {
    const custom = options.weatherValidation?.()
    if (custom) {
      await route.fulfill({ status: custom.status, json: custom.body })
      return
    }
    await route.fulfill({ status: 200, json: { status: "valid", weather: { type: "light_rain" } } })
  })

  return {
    getCommitted: () => committed!,
    getPutCount: () => putCount,
    getLastPutQuery: () => lastPutQuery,
  }
}
