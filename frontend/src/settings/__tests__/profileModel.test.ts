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
  normalizeProcess,
  normalizeTitle,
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

  it("keeps activity rule packs non-overlapping and free of process-backed title keywords", () => {
    expect(ACTIVITY_RULE_PACKS.map((p) => p.id)).toEqual([
      "development",
      "agent",
      "office",
      "social",
      "multimedia",
      "gaming",
    ])

    const seenProcesses = new Set<string>()
    const seenTitles = new Set<string>()
    for (const pack of ACTIVITY_RULE_PACKS) {
      for (const app of pack.apps) {
        if (app.processes.length > 0) {
          expect(app.titleKeywords ?? [], `${pack.id}/${app.name}`).toEqual([])
        }
        for (const proc of app.processes) {
          const key = normalizeProcess(proc)
          expect(seenProcesses.has(key), `duplicate process: ${key}`).toBe(false)
          seenProcesses.add(key)
        }
        for (const title of app.titleKeywords ?? []) {
          const key = normalizeTitle(title)
          expect(seenTitles.has(key), `duplicate title: ${key}`).toBe(false)
          seenTitles.add(key)
        }
      }
    }

    const agentPack = ACTIVITY_RULE_PACKS.find((p) => p.id === "agent")!
    const agentProcesses = agentPack.apps.flatMap((app) => app.processes)
    expect(agentProcesses).toContain("chatgpt")
    expect(agentProcesses).toContain("antigravity")

    const officePack = ACTIVITY_RULE_PACKS.find((p) => p.id === "office")!
    const officeProcesses = officePack.apps.flatMap((app) => app.processes)
    expect(officeProcesses).toEqual(expect.arrayContaining(["feishu", "wemeetapp", "slack"]))

    const gamingPack = ACTIVITY_RULE_PACKS.find((p) => p.id === "gaming")!
    const gamingProcesses = gamingPack.apps.flatMap((app) => app.processes)
    expect(gamingProcesses).toEqual(expect.arrayContaining(["steam", "steamwebhelper"]))
  })
})
