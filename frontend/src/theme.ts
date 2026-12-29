import { useColorMode } from "@vueuse/core"
import { watch } from "vue"
import type { WatchStopHandle } from "vue"
import { toast } from "vue-sonner"

import { onNativeBridgeReady } from "./nativeBridge"
import type { PywebviewApi } from "./nativeBridge"

const browserTest = new URLSearchParams(window.location.search).get("test") === "1"

export const { store: themeMode } = useColorMode({
  storageKey: browserTest ? "tunalo-theme" : null,
})

let pendingSave: Promise<void> = Promise.resolve()
let stopFallbackWatch: WatchStopHandle | null = null
let nativeActivated = false

export function reportThemeError(action: "load" | "save"): void {
  const zh = document.documentElement.lang.startsWith("zh")
  const messages = zh
    ? { load: "无法读取外观偏好，暂用系统外观。", save: "外观偏好未能保存，请重试。" }
    : { load: "Couldn't load appearance. Using the system theme.", save: "Couldn't save appearance. Please try again." }
  toast.error(messages[action])
}

async function activateNativeTheme(api: PywebviewApi): Promise<void> {
  if (nativeActivated) return
  nativeActivated = true
  if (stopFallbackWatch) {
    stopFallbackWatch()
    stopFallbackWatch = null
  }
  try {
    themeMode.value = await api.get_theme()
  } catch {
    reportThemeError("load")
  } finally {
    watch(themeMode, (theme) => {
      pendingSave = pendingSave.then(() => api.set_theme(theme)).catch(() => reportThemeError("save"))
    }, { flush: "sync" })
  }
}

function enableLocalFallback(): void {
  try {
    const saved = window.localStorage.getItem("tunalo-theme")
    if (saved === "auto" || saved === "light" || saved === "dark") {
      themeMode.value = saved
    }
  } catch {
    // Ignore storage errors in restricted browser contexts.
  }
  stopFallbackWatch = watch(themeMode, (theme) => {
    try {
      window.localStorage.setItem("tunalo-theme", theme)
    } catch {
      // Ignore storage errors.
    }
  }, { flush: "sync" })
}

function waitForPywebview(timeoutMs: number): Promise<boolean> {
  if (window.pywebview?.api) return Promise.resolve(true)
  return new Promise<boolean>((resolve) => {
    let settled = false
    const onReady = (): void => {
      if (settled) return
      settled = true
      window.clearTimeout(timer)
      resolve(true)
    }
    const timer = window.setTimeout(() => {
      if (settled) return
      settled = true
      window.removeEventListener("pywebviewready", onReady)
      resolve(Boolean(window.pywebview?.api))
    }, timeoutMs)
    window.addEventListener("pywebviewready", onReady, { once: true })
  })
}

export async function initializeTheme(): Promise<void> {
  if (browserTest) return
  if (window.pywebview?.api) {
    await activateNativeTheme(window.pywebview.api)
    return
  }
  const hasBridge = await waitForPywebview(300)
  if (hasBridge && window.pywebview?.api) {
    await activateNativeTheme(window.pywebview.api)
    return
  }
  enableLocalFallback()
  onNativeBridgeReady((api) => {
    void activateNativeTheme(api)
  })
}

export async function flushThemePreference(): Promise<void> {
  let saving: Promise<void>
  do {
    saving = pendingSave
    await saving
  } while (saving !== pendingSave)
}
