import { describe, expect, it } from "vitest"
import type { Profile } from "@/api/profile"
import {
  activityConflicts,
  buildProfile,
  countMissingPackRules,
  createProfileDraft,
  evergreenTotalPercent,
  importActivityRulePack,
  isLocationEmpty,
  isLocationPartial,
  isValidLatitude,
  isValidLongitude,
  scaleEvergreenTo100,
  ACTIVITY_RULE_PACKS,
} from "../model"

const baseProfile: Profile = {
  version: 5,
  setup_complete: true,
  wallpaper_engine_path: "C:\\WE\\wallpaper64.exe",
  language: "zh",
  weather: { location: null },
  scenes: {},
  evergreen: {},
  matching: { preference_tiers: [] },
  disturbance: {
    startup_grace_seconds: 15,
    idle_before_switch_seconds: 20,
    cycle_interval_minutes: 15,
  },
  activity: null,
}

describe("profile model (relaxed v5)", () => {
  it("allows empty scenes, empty evergreen, and null location", () => {
    const draft = createProfileDraft(baseProfile, "zh")
    expect(isLocationEmpty(draft.weather.location)).toBe(true)
    expect(isLocationPartial(draft.weather.location)).toBe(false)

    const built = buildProfile(draft)
    expect(built.weather.location).toBeNull()
    expect(built.scenes).toEqual({})
    expect(built.evergreen).toEqual({})
  })

  it("rejects partial coordinates and out-of-range coordinates", () => {
    const partial = createProfileDraft(baseProfile, "zh")
    partial.weather.location = { latitude: 31.23, longitude: null }
    expect(isLocationPartial(partial.weather.location)).toBe(true)
    expect(() => buildProfile(partial)).toThrow("invalid_location_coordinates")

    expect(isValidLatitude(31.23)).toBe(true)
    expect(isValidLatitude(95)).toBe(false)
    expect(isValidLongitude(121.47)).toBe(true)
    expect(isValidLongitude(-181)).toBe(false)

    const outOfRange = createProfileDraft(baseProfile, "zh")
    outOfRange.weather.location = { latitude: 95, longitude: 121 }
    expect(() => buildProfile(outOfRange)).toThrow("invalid_location_coordinates")
  })

  it("preserves non-empty weather location name and omits blank name", () => {
    const named: Profile = {
      ...baseProfile,
      weather: { location: { name: "  上海  ", latitude: 31.23, longitude: 121.47 } },
    }
    const namedDraft = createProfileDraft(named, "zh")
    expect(buildProfile(namedDraft).weather.location).toEqual({
      name: "上海",
      latitude: 31.23,
      longitude: 121.47,
    })

    namedDraft.weather.location.name = "   "
    expect(buildProfile(namedDraft).weather.location).toEqual({
      latitude: 31.23,
      longitude: 121.47,
    })
  })

  it("scales evergreen shares proportionally to exactly 100%", () => {
    const scaled = scaleEvergreenTo100({
      a: { playlist: "A", sharePercent: 90 },
      b: { playlist: "B", sharePercent: 30 },
      c: { playlist: "C", sharePercent: 30 },
    })
    expect(evergreenTotalPercent(scaled)).toBe(100)
    expect(scaled.a?.sharePercent).toBe(60)
    expect(scaled.b?.sharePercent).toBe(20)
    expect(scaled.c?.sharePercent).toBe(20)

    const rounding = scaleEvergreenTo100({
      a: { playlist: "A", sharePercent: 50 },
      b: { playlist: "B", sharePercent: 40 },
      c: { playlist: "C", sharePercent: 40 },
    })
    expect(evergreenTotalPercent(rounding)).toBe(100)
    expect(Object.values(rounding).every((e) => e.sharePercent !== null && e.sharePercent >= 1)).toBe(true)
  })

  it("detects normalized activity conflicts and missing rule pack entries", () => {
    const draft = createProfileDraft(baseProfile, "zh")
    draft.activity.work_processes = ["CODE.EXE"]
    draft.activity.leisure_processes = ["code"]
    expect(activityConflicts(draft)).toEqual(["code"])

    const devPack = ACTIVITY_RULE_PACKS.find((p) => p.id === "development")!
    const before = countMissingPackRules(
      { work_processes: [], leisure_processes: [], work_title_keywords: [], leisure_title_keywords: [] },
      devPack,
    )
    expect(before).toBeGreaterThan(0)
    const imported = importActivityRulePack(
      { work_processes: [], leisure_processes: [], work_title_keywords: [], leisure_title_keywords: [] },
      devPack,
      "work",
    )
    expect(imported.added).toBe(before)
    expect(countMissingPackRules(imported.activity, devPack)).toBe(0)
  })
})
