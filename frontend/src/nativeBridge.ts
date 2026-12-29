import { readonly, ref } from "vue"

export type PywebviewApi = NonNullable<Window["pywebview"]>["api"]

const bridgeReady = ref(Boolean(window.pywebview?.api))
const readyCallbacks = new Set<(api: PywebviewApi) => void>()
let listening = false

function notifyReady(): void {
  const api = window.pywebview?.api
  if (!api) return
  bridgeReady.value = true
  for (const cb of readyCallbacks) {
    readyCallbacks.delete(cb)
    cb(api)
  }
}

function ensureListener(): void {
  if (listening || bridgeReady.value) return
  listening = true
  window.addEventListener("pywebviewready", notifyReady, { once: true })
}

export function useNativeBridge() {
  ensureListener()
  return { hasNativeBridge: readonly(bridgeReady) }
}

export function onNativeBridgeReady(cb: (api: PywebviewApi) => void): () => void {
  const api = window.pywebview?.api
  if (api) {
    bridgeReady.value = true
    cb(api)
    return () => {}
  }
  readyCallbacks.add(cb)
  ensureListener()
  return () => {
    readyCallbacks.delete(cb)
  }
}
