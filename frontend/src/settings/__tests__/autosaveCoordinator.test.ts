import { describe, expect, it, vi } from "vitest"
import { ApiError } from "@/api/profile"
import type { Profile } from "@/api/profile"
import { createProfileDraft } from "../model"
import { AutosaveCoordinator } from "../store/autosaveCoordinator"
import { HistoryStack } from "../store/historyStack"

const baseProfile: Profile = {
  version: 5,
  setup_complete: true,
  wallpaper_engine_path: "C:\\WE\\wallpaper64.exe",
  language: "zh",
  weather: { location: { latitude: 31.23, longitude: 121.47 } },
  scenes: {
    s1: { name: "日间工作", playlist: "WORK", situation: { time: ["day"], activity: ["work"] } },
  },
  evergreen: {},
  matching: { preference_tiers: [["weather"]] },
  disturbance: {
    startup_grace_seconds: 15,
    idle_before_switch_seconds: 20,
    cycle_interval_minutes: 15,
  },
  activity: {
    work_processes: ["code"],
    leisure_processes: [],
    work_title_keywords: [],
    leisure_title_keywords: [],
  },
}

const playlists = new Set(["WORK", "RAIN", "AMBIENT"])

function flush(): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, 0))
}

describe("HistoryStack", () => {
  it("supports undo/redo with bounded capacity", () => {
    const stack = new HistoryStack<number>({ maxSize: 2 })
    stack.record(0, "a")
    stack.record(1, "b")
    stack.record(2, "c")
    expect(stack.undoCount).toBe(2)

    const u1 = stack.undo(3)
    expect(u1).toEqual({ snapshot: 2, label: "c" })
    const u2 = stack.undo(2)
    expect(u2).toEqual({ snapshot: 1, label: "b" })
    expect(stack.undo(1)).toBeNull()

    const r1 = stack.redo(1)
    expect(r1).toEqual({ snapshot: 2, label: "b" })
    stack.record(2, "d")
    expect(stack.canRedo).toBe(false)
  })
})

describe("AutosaveCoordinator", () => {
  it("holds locally invalid drafts without overwriting valid committed state", async () => {
    const applyProfile = vi.fn(async (p: Profile) => p)
    const coordinator = new AutosaveCoordinator(baseProfile, { applyProfile })

    const draft = createProfileDraft(baseProfile, "zh")
    draft.evergreen = {
      e1: { playlist: "AMBIENT", sharePercent: 70 },
      e2: { playlist: "RAIN", sharePercent: 50 },
    }
    const saved = coordinator.applyChange(draft, "evergreen", {
      availablePlaylists: playlists,
      hasScannedPlaylists: true,
    })
    await flush()

    expect(saved).toBe(false)
    expect(applyProfile).not.toHaveBeenCalled()
    expect(coordinator.getSnapshot().hasLocalDraft).toBe(true)
  })

  it("persists unrelated discrete edits while another section has staged local invalid state", async () => {
    const applyProfile = vi.fn(async (p: Profile) => p)
    const coordinator = new AutosaveCoordinator(baseProfile, { applyProfile })

    const draft = createProfileDraft(baseProfile, "zh")
    draft.scenes.unbound = {
      name: "雨天",
      playlist: "",
      situation: { weather: ["rain"] },
    }
    draft.evergreen = {
      e1: { playlist: "AMBIENT", sharePercent: 70 },
      e2: { playlist: "RAIN", sharePercent: 50 },
    }
    draft.language = "en"
    draft.disturbance.cycle_interval_minutes = 30

    const accepted = coordinator.applyChange(draft, "disturbance", {
      availablePlaylists: playlists,
      hasScannedPlaylists: true,
    })
    await flush()

    expect(accepted).toBe(true)
    expect(applyProfile).toHaveBeenCalledTimes(1)
    const committed = coordinator.getCommittedProfile()
    expect(committed.language).toBe("en")
    expect(committed.disturbance.cycle_interval_minutes).toBe(30)
    expect(committed.scenes).toEqual(baseProfile.scenes)
    expect(committed.evergreen).toEqual({})
    expect(coordinator.getSnapshot().hasLocalDraft).toBe(true)
  })

  it("serializes and coalesces rapid concurrent PUT calls while preserving accurate undo snapshots", async () => {
    const resolvers: Array<(p: Profile) => void> = []
    const sent: number[] = []
    const applyProfile = vi.fn((p: Profile) => {
      sent.push(p.disturbance.startup_grace_seconds)
      return new Promise<Profile>((resolve) => resolvers.push(resolve))
    })
    const coordinator = new AutosaveCoordinator(baseProfile, { applyProfile })

    const d1 = createProfileDraft(baseProfile, "zh")
    d1.disturbance.startup_grace_seconds = 30
    coordinator.applyChange(d1, "t1", { availablePlaylists: playlists, hasScannedPlaylists: true })

    const d2 = createProfileDraft(baseProfile, "zh")
    d2.disturbance.startup_grace_seconds = 45
    coordinator.applyChange(d2, "t2", { availablePlaylists: playlists, hasScannedPlaylists: true })

    const d3 = createProfileDraft(baseProfile, "zh")
    d3.disturbance.startup_grace_seconds = 60
    coordinator.applyChange(d3, "t3", { availablePlaylists: playlists, hasScannedPlaylists: true })

    expect(sent).toEqual([30])
    expect(coordinator.getSnapshot().saveStatus).toBe("saving")

    resolvers[0]!({ ...baseProfile, disturbance: { ...baseProfile.disturbance, startup_grace_seconds: 30 } })
    await flush()
    expect(sent).toEqual([30, 60])

    resolvers[1]!({ ...baseProfile, disturbance: { ...baseProfile.disturbance, startup_grace_seconds: 60 } })
    await flush()
    expect(coordinator.getSnapshot().saveStatus).toBe("saved")
    expect(coordinator.getCommittedProfile().disturbance.startup_grace_seconds).toBe(60)

    const u1 = coordinator.undo()
    expect(u1?.profile.disturbance.startup_grace_seconds).toBe(30)
    resolvers[2]!({ ...baseProfile, disturbance: { ...baseProfile.disturbance, startup_grace_seconds: 30 } })
    await flush()

    const u2 = coordinator.undo()
    expect(u2?.profile.disturbance.startup_grace_seconds).toBe(15)
    resolvers[3]!(baseProfile)
    await flush()
  })

  it("preserves full redo stack across rapid consecutive undo calls while PUT is in flight", async () => {
    const resolvers: Array<(p: Profile) => void> = []
    const applyProfile = vi.fn(
      () => new Promise<Profile>((resolve) => resolvers.push(resolve)),
    )
    const coordinator = new AutosaveCoordinator(baseProfile, { applyProfile })

    const d1 = createProfileDraft(baseProfile, "zh")
    d1.disturbance.startup_grace_seconds = 30
    coordinator.applyChange(d1, "s1", { availablePlaylists: playlists, hasScannedPlaylists: true })
    resolvers[0]!({ ...baseProfile, disturbance: { ...baseProfile.disturbance, startup_grace_seconds: 30 } })
    await flush()

    const d2 = createProfileDraft(coordinator.getCommittedProfile(), "zh")
    d2.disturbance.startup_grace_seconds = 60
    coordinator.applyChange(d2, "s2", { availablePlaylists: playlists, hasScannedPlaylists: true })
    resolvers[1]!({ ...baseProfile, disturbance: { ...baseProfile.disturbance, startup_grace_seconds: 60 } })
    await flush()

    // Trigger two rapid undos before the first undo PUT resolves
    const u1 = coordinator.undo()
    const u2 = coordinator.undo()
    expect(u1?.profile.disturbance.startup_grace_seconds).toBe(30)
    expect(u2?.profile.disturbance.startup_grace_seconds).toBe(15)

    resolvers[2]!({ ...baseProfile, disturbance: { ...baseProfile.disturbance, startup_grace_seconds: 30 } })
    await flush()
    resolvers[3]!(baseProfile)
    await flush()

    const r1 = coordinator.redo()
    expect(r1?.profile.disturbance.startup_grace_seconds).toBe(30)
    resolvers[4]!({ ...baseProfile, disturbance: { ...baseProfile.disturbance, startup_grace_seconds: 30 } })
    await flush()

    const r2 = coordinator.redo()
    expect(r2?.profile.disturbance.startup_grace_seconds).toBe(60)
    resolvers[5]!({ ...baseProfile, disturbance: { ...baseProfile.disturbance, startup_grace_seconds: 60 } })
    await flush()
  })

  it("resets global saveStatus to saved when a queued weather check begins", async () => {
    const resolvers: Array<(p: Profile) => void> = []
    const statusesDuringWeather: string[] = []
    const applyProfile = vi.fn(
      () => new Promise<Profile>((resolve) => resolvers.push(resolve)),
    )
    const coordinator = new AutosaveCoordinator(baseProfile, { applyProfile })
    coordinator.subscribe((s) => {
      if (s.weatherState.status === "validating") {
        statusesDuringWeather.push(s.saveStatus)
      }
    })

    const d1 = createProfileDraft(baseProfile, "zh")
    d1.disturbance.startup_grace_seconds = 25
    coordinator.applyChange(d1, "timing", { availablePlaylists: playlists, hasScannedPlaylists: true })

    const d2 = createProfileDraft(d1.language ? { ...baseProfile, disturbance: { ...baseProfile.disturbance, startup_grace_seconds: 25 } } : baseProfile, "zh")
    d2.weather.location = { latitude: 35.68, longitude: 139.76 }
    coordinator.applyChange(d2, "location", { availablePlaylists: playlists, hasScannedPlaylists: true })

    resolvers[0]!({ ...baseProfile, disturbance: { ...baseProfile.disturbance, startup_grace_seconds: 25 } })
    await flush()

    expect(statusesDuringWeather.length).toBeGreaterThan(0)
    expect(statusesDuringWeather.every((s) => s === "saved")).toBe(true)

    resolvers[1]!({
      ...baseProfile,
      disturbance: { ...baseProfile.disturbance, startup_grace_seconds: 25 },
      weather: { location: { latitude: 35.68, longitude: 139.76 } },
    })
    await flush()
  })

  it("validates weather locally, marks save-anyway as unverified, and preserves bypass on undo", async () => {
    const applyProfile = vi.fn(async (p: Profile, bypass: boolean) => {
      if (!bypass && p.weather.location !== null && p.weather.location.latitude === 35.68) {
        throw new ApiError(503, { error: "weather_validation_unavailable", reason: "timeout" })
      }
      return p
    })
    const coordinator = new AutosaveCoordinator(baseProfile, { applyProfile })
    const statuses: string[] = []
    coordinator.subscribe((s) => statuses.push(s.saveStatus))

    const moved = createProfileDraft(baseProfile, "zh")
    moved.weather.location = { latitude: 35.68, longitude: 139.76 }
    coordinator.applyChange(moved, "location", { availablePlaylists: playlists, hasScannedPlaylists: true })
    await flush()

    expect(statuses.every((s) => s === "saved")).toBe(true)
    expect(coordinator.getSnapshot().weatherState.status).toBe("unreachable")
    expect(coordinator.getSnapshot().hasLocalDraft).toBe(true)

    coordinator.applyChange(moved, "location", {
      availablePlaylists: playlists,
      hasScannedPlaylists: true,
      allowUnverifiedWeather: true,
    })
    await flush()

    expect(applyProfile).toHaveBeenLastCalledWith(expect.anything(), true)
    expect(coordinator.getCommittedProfile().weather.location).toEqual({ latitude: 35.68, longitude: 139.76 })
    expect(coordinator.getSnapshot().weatherState.status).toBe("unverified")
    expect(coordinator.getSnapshot().hasLocalDraft).toBe(false)

    // Clear coordinates, then undo back to the unverified coordinates while Open-Meteo is still down
    const cleared = createProfileDraft(coordinator.getCommittedProfile(), "zh")
    cleared.weather.location = { name: "", latitude: null, longitude: null }
    coordinator.applyChange(cleared, "clear", { availablePlaylists: playlists, hasScannedPlaylists: true })
    await flush()
    expect(coordinator.getCommittedProfile().weather.location).toBeNull()

    coordinator.undo()
    await flush()
    expect(applyProfile).toHaveBeenLastCalledWith(expect.anything(), true)
    expect(coordinator.getCommittedProfile().weather.location).toEqual({ latitude: 35.68, longitude: 139.76 })
    expect(coordinator.getSnapshot().weatherState.status).toBe("unverified")
    expect(coordinator.getSnapshot().lastError).toBeNull()
  })

  it("testOrCommitLocation runs live Open-Meteo check for unchanged verified coordinates", async () => {
    const applyProfile = vi.fn(async (p: Profile) => p)
    const validateWeatherConnection = vi.fn(async () => {
      throw new ApiError(503, { error: "weather_validation_unavailable", reason: "timeout" })
    })
    const coordinator = new AutosaveCoordinator(baseProfile, { applyProfile, validateWeatherConnection })

    const same = createProfileDraft(baseProfile, "zh")
    coordinator.testOrCommitLocation(same, "test", {
      availablePlaylists: playlists,
      hasScannedPlaylists: true,
    })
    await flush()

    expect(applyProfile).not.toHaveBeenCalled()
    expect(validateWeatherConnection).toHaveBeenCalledWith({ latitude: 31.23, longitude: 121.47 })
    expect(coordinator.getSnapshot().weatherState.status).toBe("unreachable")
  })

  it("skips weather re-verification when undoing back to a previously verified location", async () => {
    const applyProfile = vi.fn(async (p: Profile) => p)
    const coordinator = new AutosaveCoordinator(baseProfile, { applyProfile })

    const moved = createProfileDraft(baseProfile, "zh")
    moved.weather.location = { latitude: 35.68, longitude: 139.76 }
    coordinator.applyChange(moved, "修改地点", { availablePlaylists: playlists, hasScannedPlaylists: true })
    await flush()
    expect(applyProfile).toHaveBeenLastCalledWith(expect.anything(), false)

    const undone = coordinator.undo()
    await flush()
    expect(undone?.label).toBe("修改地点")
    expect(applyProfile).toHaveBeenLastCalledWith(expect.anything(), true)

    const redone = coordinator.redo()
    await flush()
    expect(redone?.label).toBe("修改地点")
    expect(applyProfile).toHaveBeenLastCalledWith(expect.anything(), true)
  })

  it("clears location to null without triggering weather validation", async () => {
    const applyProfile = vi.fn(async (p: Profile) => p)
    const coordinator = new AutosaveCoordinator(baseProfile, { applyProfile })

    const cleared = createProfileDraft(baseProfile, "zh")
    cleared.weather.location = { latitude: null, longitude: null }
    coordinator.applyChange(cleared, "清空地点", { availablePlaylists: playlists, hasScannedPlaylists: true })
    await flush()

    expect(coordinator.getSnapshot().weatherState.status).toBe("idle")
    expect(coordinator.getCommittedProfile().weather.location).toBeNull()
  })
})
