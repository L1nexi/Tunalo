import { computed, inject, onBeforeUnmount, onMounted, provide, reactive, ref, shallowRef, watch } from "vue"
import type { InjectionKey } from "vue"
import { toast } from "vue-sonner"

import {
  applyProfile,
  detectWallpaperEngine,
  scanPlaylists,
  validateWeatherConnection,
} from "@/api/profile"
import type { Locale, PlaylistScanResult, Profile } from "@/api/profile"
import { flushAutostartPreference } from "@/autostart"
import { onNativeBridgeReady, useNativeBridge } from "@/nativeBridge"
import { flushThemePreference } from "@/theme"
import { SETTINGS_COPY } from "../copy"
import { describeError, describeScanError, describeWeatherError } from "../errorMessages"
import {
  activityConflicts,
  createProfileDraft,
  hasUnboundOrUnavailableScenes,
  hasValidEvergreen,
  hasValidTiming,
  isLocationPartial,
  isLocationSavable,
} from "../model"
import type { ProfileDraft } from "../model"
import { AutosaveCoordinator, resolveUndoLabel } from "./autosaveCoordinator"
import type { GlobalSaveStatus, UndoLabel, WeatherSaveState } from "./autosaveCoordinator"

export type SettingsPageId = "general" | "wallpaper" | "weather" | "scenes" | "scheduling" | "activity"
export type ScenesTab = "contextual" | "evergreen"
export type ScanStatus = "idle" | "loading" | "success" | "empty" | "error"
export type ScanAction = "idle" | "validate" | "detect" | "refresh"
export type ScanFeedbackKind = "validated" | "detected"

const NATIVE_CLOSE_EVENT = "tunalo:native-close-request"

export function useSettingsStore(initialProfile: Profile, initialLocale: Locale, initialOnboarding: boolean) {
  const coordinator = new AutosaveCoordinator(initialProfile, {
    applyProfile,
    validateWeatherConnection,
  })
  const { hasNativeBridge } = useNativeBridge()

  const draft = reactive<ProfileDraft>(createProfileDraft(initialProfile, initialLocale))
  const fallbackLocale = ref<Locale>(initialLocale)
  const locale = computed<Locale>(() => draft.language ?? fallbackLocale.value)
  const copy = computed(() => SETTINGS_COPY[locale.value])

  const activePage = ref<SettingsPageId>("scenes")
  const scenesTab = ref<ScenesTab>("contextual")
  const onboardingActive = ref(initialOnboarding)

  const saveStatus = ref<GlobalSaveStatus>("saved")
  const weatherState = ref<WeatherSaveState>(coordinator.getSnapshot().weatherState)
  const hasLocalDraft = ref(false)
  const canUndo = ref(false)
  const canRedo = ref(false)
  const lastError = shallowRef<unknown>(null)
  const closeDialogOpen = ref(false)

  const unsubscribe = coordinator.subscribe((snap) => {
    saveStatus.value = snap.saveStatus
    weatherState.value = snap.weatherState
    hasLocalDraft.value = snap.hasLocalDraft
    canUndo.value = snap.canUndo
    canRedo.value = snap.canRedo
    lastError.value = snap.lastError
  })

  // Wallpaper Engine scan state (path input stays isolated until a scan succeeds)
  const wallpaperPathInput = ref(initialProfile.wallpaper_engine_path)
  const scanStatus = ref<ScanStatus>("idle")
  const scanAction = ref<ScanAction>("idle")
  const scanDetail = ref("")
  const lastScanFeedback = ref<ScanFeedbackKind | null>(null)
  const playlists = ref<PlaylistScanResult["playlists"]>([])
  const scannedPath = ref<string | null>(null)
  const scanStale = computed(
    () => wallpaperPathInput.value.trim() !== (scannedPath.value ?? draft.wallpaper_engine_path).trim(),
  )
  watch(scanStale, (stale) => {
    if (stale) lastScanFeedback.value = null
  })
  watch(wallpaperPathInput, () => {
    if (scanStatus.value === "error") {
      scanStatus.value = playlists.value.length > 0 ? "success" : "idle"
      scanDetail.value = ""
    }
  })
  const usablePlaylists = computed(() => playlists.value.filter((item) => item.item_count > 0))
  const availablePlaylistNames = computed(() => new Set(usablePlaylists.value.map((item) => item.name)))
  const hasScannedPlaylists = computed(() => scanStatus.value === "success" || scanStatus.value === "empty")

  // Registered flush callbacks (active inputs on Weather / Evergreen / Scheduling)
  const flushCallbacks = new Set<() => void>()
  function registerFlush(cb: () => void): () => void {
    flushCallbacks.add(cb)
    return () => {
      flushCallbacks.delete(cb)
    }
  }
  function flushActiveInputs(): void {
    for (const cb of flushCallbacks) cb()
  }

  watch(
    locale,
    (lang) => {
      document.documentElement.lang = lang === "zh" ? "zh-CN" : "en"
      document.title = SETTINGS_COPY[lang].windowTitle
    },
    { immediate: true },
  )

  const lastErrorMessage = computed(() =>
    lastError.value ? describeError(lastError.value, locale.value) : "",
  )

  const pageAttention = computed<Record<SettingsPageId, boolean>>(() => ({
    general: false,
    wallpaper: scanStale.value || scanStatus.value === "error",
    weather:
      isLocationPartial(draft.weather.location) ||
      !isLocationSavable(draft.weather.location) ||
      weatherState.value.status === "rejected" ||
      weatherState.value.status === "unreachable",
    scenes:
      hasUnboundOrUnavailableScenes(draft.scenes, availablePlaylistNames.value) ||
      !hasValidEvergreen(draft.evergreen, availablePlaylistNames.value),
    scheduling: !hasValidTiming(draft.disturbance),
    activity: activityConflicts(draft).length > 0,
  }))

  const hasUnsavedWork = computed(
    () =>
      hasLocalDraft.value ||
      scanStale.value ||
      saveStatus.value === "saving" ||
      weatherState.value.status === "validating" ||
      Boolean(lastError.value),
  )

  function replaceDraftFromProfile(profile: Profile): void {
    const next = createProfileDraft(profile, fallbackLocale.value)
    draft.wallpaper_engine_path = next.wallpaper_engine_path
    wallpaperPathInput.value = next.wallpaper_engine_path
    draft.language = next.language
    draft.weather.location.latitude = next.weather.location.latitude
    draft.weather.location.longitude = next.weather.location.longitude
    draft.scenes = next.scenes
    draft.evergreen = next.evergreen
    draft.matching.preference_tiers = next.matching.preference_tiers
    draft.disturbance = next.disturbance
    draft.activity = next.activity
  }

  function commitChange(
    label: UndoLabel,
    options: { allowUnverifiedWeather?: boolean; forceWeatherCheck?: boolean } = {},
  ): boolean {
    return coordinator.applyChange(draft, label, {
      availablePlaylists: availablePlaylistNames.value,
      hasScannedPlaylists: hasScannedPlaylists.value,
      allowUnverifiedWeather: options.allowUnverifiedWeather,
      forceWeatherCheck: options.forceWeatherCheck,
    })
  }

  function undoAction(): void {
    const result = coordinator.undo()
    if (!result) return
    replaceDraftFromProfile(result.profile)
    toast(copy.value.status.undone(resolveUndoLabel(result.label, locale.value)))
  }

  function redoAction(): void {
    const result = coordinator.redo()
    if (!result) return
    replaceDraftFromProfile(result.profile)
    toast(copy.value.status.redone(resolveUndoLabel(result.label, locale.value)))
  }

  async function rescan(
    pathOverride?: string,
    options: { source?: "init" | "validate" | "detect" | "refresh" } = {},
  ): Promise<boolean> {
    const source = options.source ?? "validate"
    const targetPath = (pathOverride ?? wallpaperPathInput.value).trim()
    if (!targetPath) {
      scanStatus.value = "error"
      scanDetail.value = copy.value.errors.scanCodes.wallpaper_engine_executable_not_found ?? ""
      scanAction.value = "idle"
      return false
    }
    scanStatus.value = "loading"
    scanDetail.value = ""
    if (source !== "init") {
      scanAction.value = source
      if (source !== "refresh") {
        lastScanFeedback.value = null
      }
    }
    try {
      const result = await scanPlaylists(targetPath)
      playlists.value = result.playlists
      scannedPath.value = result.wallpaper_engine_path
      if (source !== "refresh") {
        wallpaperPathInput.value = result.wallpaper_engine_path
      }
      draft.wallpaper_engine_path = result.wallpaper_engine_path
      const usable = result.playlists.filter((item) => item.item_count > 0)
      scanStatus.value = usable.length > 0 ? "success" : "empty"
      if (result.wallpaper_engine_path !== coordinator.getCommittedProfile().wallpaper_engine_path) {
        commitChange(copy.value.wallpaper.undoLabel)
      }
      if (source === "validate" || source === "detect") {
        lastScanFeedback.value = source === "detect" ? "detected" : "validated"
      } else if (source === "refresh") {
        toast(copy.value.wallpaper.refreshedToast)
      }
      return true
    } catch (error) {
      scanStatus.value = "error"
      scanDetail.value = describeScanError(error, locale.value)
      return false
    } finally {
      scanAction.value = "idle"
    }
  }

  async function detectWallpaperEnginePath(): Promise<boolean> {
    scanAction.value = "detect"
    scanStatus.value = "loading"
    scanDetail.value = ""
    lastScanFeedback.value = null
    try {
      const detected = await detectWallpaperEngine()
      wallpaperPathInput.value = detected
      return await rescan(detected, { source: "detect" })
    } catch (error) {
      scanStatus.value = "error"
      scanDetail.value = describeScanError(error, locale.value)
      scanAction.value = "idle"
      return false
    }
  }

  async function chooseWallpaperEngine(): Promise<void> {
    const selected = await window.pywebview?.api.choose_wallpaper_engine()
    if (!selected) return
    wallpaperPathInput.value = selected
    await rescan(selected, { source: "validate" })
  }

  function testWeather(): void {
    coordinator.testOrCommitLocation(draft, copy.value.weather.undoSet, {
      availablePlaylists: availablePlaylistNames.value,
      hasScannedPlaylists: hasScannedPlaylists.value,
    })
  }

  function saveWeatherAnyway(): void {
    commitChange(copy.value.weather.undoSet, { allowUnverifiedWeather: true })
  }

  function clearWeatherLocation(): void {
    draft.weather.location.latitude = null
    draft.weather.location.longitude = null
    coordinator.resetWeatherState()
    commitChange(copy.value.weather.undoClear)
  }

  function weatherStateMessage(): string {
    const state = weatherState.value
    if (state.status === "valid") {
      if (state.weatherType && state.weatherType !== "unknown") {
        return copy.value.weather.connectedWithWeather(copy.value.weather.weatherTypes[state.weatherType])
      }
      return state.weatherType === "unknown"
        ? copy.value.weather.connectedUnknownWeather
        : copy.value.weather.connected
    }
    if (state.status === "rejected" || state.status === "unreachable") {
      return describeWeatherError(state.error, locale.value)
    }
    return ""
  }

  async function openExternal(url: string): Promise<void> {
    if (window.pywebview?.api) {
      await window.pywebview.api.open_external(url)
    } else {
      window.open(url, "_blank", "noopener,noreferrer")
    }
  }

  async function closeWindowNow(): Promise<void> {
    closeDialogOpen.value = false
    await Promise.all([flushThemePreference(), flushAutostartPreference()])
    window.pywebview?.api.close()
  }

  function handleNativeClose(): void {
    flushActiveInputs()
    if (!hasUnsavedWork.value) {
      void closeWindowNow()
      return
    }
    closeDialogOpen.value = true
  }

  function isTextEditingTarget(target: EventTarget | null): boolean {
    if (!(target instanceof HTMLElement)) return false
    const tag = target.tagName
    return tag === "INPUT" || tag === "TEXTAREA" || target.isContentEditable
  }

  function handleKeydown(event: KeyboardEvent): void {
    const mod = event.ctrlKey || event.metaKey
    if (!mod) return
    const key = event.key.toLocaleLowerCase()

    if (key === "s") {
      event.preventDefault()
      flushActiveInputs()
      return
    }

    if (isTextEditingTarget(event.target)) return

    if (key === "z" && !event.shiftKey) {
      if (!canUndo.value) return
      event.preventDefault()
      undoAction()
      return
    }

    if ((key === "z" && event.shiftKey) || key === "y") {
      if (!canRedo.value) return
      event.preventDefault()
      redoAction()
    }
  }

  function dismissOnboarding(): void {
    onboardingActive.value = false
  }

  let cleanupBridgeReady: () => void = () => {}

  onMounted(() => {
    window.addEventListener("keydown", handleKeydown)
    window.addEventListener(NATIVE_CLOSE_EVENT, handleNativeClose)
    cleanupBridgeReady = onNativeBridgeReady((api) => {
      void api.page_ready()
    })
    void rescan(undefined, { source: "init" })
  })

  onBeforeUnmount(() => {
    unsubscribe()
    cleanupBridgeReady()
    window.removeEventListener("keydown", handleKeydown)
    window.removeEventListener(NATIVE_CLOSE_EVENT, handleNativeClose)
  })

  return {
    coordinator,
    draft,
    wallpaperPathInput,
    locale,
    copy,
    activePage,
    scenesTab,
    onboardingActive,
    saveStatus,
    weatherState,
    hasLocalDraft,
    canUndo,
    canRedo,
    lastErrorMessage,
    closeDialogOpen,
    pageAttention,
    scanStatus,
    scanAction,
    scanDetail,
    lastScanFeedback,
    scanStale,
    playlists,
    usablePlaylists,
    availablePlaylistNames,
    hasScannedPlaylists,
    registerFlush,
    commitChange,
    undoAction,
    redoAction,
    rescan,
    detectWallpaperEnginePath,
    chooseWallpaperEngine,
    testWeather,
    saveWeatherAnyway,
    clearWeatherLocation,
    weatherStateMessage,
    openExternal,
    closeWindowNow,
    dismissOnboarding,
    hasNativeBridge,
  }
}

export type SettingsStore = ReturnType<typeof useSettingsStore>

export const SETTINGS_STORE_KEY: InjectionKey<SettingsStore> = Symbol("TunaloSettingsStore")

export function provideSettingsStore(store: SettingsStore): void {
  provide(SETTINGS_STORE_KEY, store)
}

export function useSettingsContext(): SettingsStore {
  const store = inject(SETTINGS_STORE_KEY)
  if (!store) throw new Error("SettingsStore is not provided")
  return store
}
