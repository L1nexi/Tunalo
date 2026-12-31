<script setup lang="ts">
import { CheckIcon, FolderOpenIcon, SearchIcon, TriangleAlertIcon } from "@lucide/vue"
import { computed, ref } from "vue"

import { createInitialProfile, detectWallpaperEngine, scanPlaylists } from "@/api/profile"
import type { Locale, PlaylistScanResult, Profile } from "@/api/profile"
import TunaloMark from "@/components/TunaloMark.vue"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from "@/components/ui/input-group"
import { Spinner } from "@/components/ui/spinner"
import { useNativeBridge } from "@/nativeBridge"
import { SETTINGS_COPY } from "../copy"
import { describeError, describeScanError } from "../errorMessages"
import { DEFAULT_DISTURBANCE } from "../model"

const props = defineProps<{ initialLocale: Locale }>()
const emit = defineEmits<{ created: [profile: Profile] }>()

const copy = computed(() => SETTINGS_COPY[props.initialLocale])
const path = ref("")
const scanStatus = ref<"idle" | "loading" | "success" | "empty" | "error">("idle")
const activeAction = ref<"idle" | "validate" | "detect">("idle")
const playlists = ref<PlaylistScanResult["playlists"]>([])
const scanError = ref("")
const submitError = ref("")
const submitting = ref(false)
const { hasNativeBridge } = useNativeBridge()

const canStart = computed(() => scanStatus.value === "success" || scanStatus.value === "empty")

async function browse(): Promise<void> {
  const selected = await window.pywebview?.api.choose_wallpaper_engine()
  if (!selected) return
  path.value = selected
  await runScan(selected, "validate")
}

async function runScan(pathOverride?: string, source: "validate" | "detect" = "validate"): Promise<void> {
  const target = (pathOverride ?? path.value).trim()
  if (!target) {
    scanStatus.value = "error"
    scanError.value = copy.value.errors.scanCodes.wallpaper_engine_executable_not_found ?? ""
    activeAction.value = "idle"
    return
  }
  activeAction.value = source
  scanStatus.value = "loading"
  scanError.value = ""
  submitError.value = ""
  try {
    const result = await scanPlaylists(target)
    path.value = result.wallpaper_engine_path
    playlists.value = result.playlists
    const usable = result.playlists.filter((item) => item.item_count > 0)
    scanStatus.value = usable.length > 0 ? "success" : "empty"
  } catch (error) {
    scanStatus.value = "error"
    scanError.value = describeScanError(error, props.initialLocale)
  } finally {
    activeAction.value = "idle"
  }
}

async function runDetect(): Promise<void> {
  activeAction.value = "detect"
  scanStatus.value = "loading"
  scanError.value = ""
  submitError.value = ""
  try {
    const detected = await detectWallpaperEngine()
    path.value = detected
    await runScan(detected, "detect")
  } catch (error) {
    scanStatus.value = "error"
    scanError.value = describeScanError(error, props.initialLocale)
    activeAction.value = "idle"
  }
}

async function start(): Promise<void> {
  if (!canStart.value || submitting.value) return
  submitting.value = true
  submitError.value = ""
  try {
    const initial: Profile = {
      version: 5,
      setup_complete: true,
      wallpaper_engine_path: path.value.trim(),
      language: props.initialLocale,
      weather: { location: null },
      scenes: {},
      evergreen: {},
      matching: { preference_tiers: [] },
      disturbance: { ...DEFAULT_DISTURBANCE },
      activity: null,
    }
    const created = await createInitialProfile(initial, true)
    if (window.pywebview?.api) {
      window.pywebview.api.close()
    } else {
      emit("created", created)
    }
  } catch (error) {
    submitError.value = describeError(error, props.initialLocale)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <main class="grid min-h-[100dvh] place-items-center bg-background p-6 text-foreground">
    <section class="flex w-full max-w-lg flex-col gap-6 rounded-xl border border-border bg-card p-6 shadow-sm">
      <header class="flex flex-col gap-2">
        <div class="flex items-center gap-2.5">
          <TunaloMark class="size-7 text-primary" />
          <h1 class="text-lg font-semibold tracking-tight">{{ copy.gate.title }}</h1>
        </div>
        <p class="text-[13px] leading-relaxed text-muted-foreground">{{ copy.gate.description }}</p>
      </header>

      <div class="flex flex-col gap-2.5">
        <label for="gate-we-path" class="text-sm font-medium">{{ copy.wallpaper.pathLabel }}</label>
        <InputGroup>
          <InputGroupInput
            id="gate-we-path"
            v-model="path"
            :title="path || undefined"
            :placeholder="copy.wallpaper.pathPlaceholder"
            @keydown.enter.prevent="runScan()"
          />
          <InputGroupAddon v-if="hasNativeBridge" align="inline-end">
            <InputGroupButton :aria-label="copy.wallpaper.chooseFile" @click="browse">
              <FolderOpenIcon />
              <span>{{ copy.wallpaper.chooseFile }}</span>
            </InputGroupButton>
          </InputGroupAddon>
        </InputGroup>
        <div class="flex flex-wrap items-center justify-end gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            :disabled="scanStatus === 'loading'"
            @click="runDetect"
          >
            <Spinner v-if="activeAction === 'detect'" data-icon="inline-start" />
            <SearchIcon v-else data-icon="inline-start" />
            {{ copy.wallpaper.detect }}
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            :disabled="!path.trim() || scanStatus === 'loading'"
            @click="runScan()"
          >
            <Spinner v-if="activeAction === 'validate'" data-icon="inline-start" />
            <CheckIcon v-else data-icon="inline-start" />
            {{ copy.wallpaper.validate }}
          </Button>
        </div>
      </div>

      <Alert v-if="scanStatus === 'error'" variant="destructive">
        <TriangleAlertIcon />
        <AlertDescription>{{ scanError }}</AlertDescription>
      </Alert>

      <p
        v-else-if="scanStatus === 'success' || scanStatus === 'empty'"
        class="text-xs text-muted-foreground"
        role="status"
      >
        {{
          copy.wallpaper.foundSummary(
            playlists.filter((item) => item.item_count > 0).length,
            playlists.length,
          )
        }}
      </p>

      <Alert v-if="submitError" variant="destructive">
        <TriangleAlertIcon />
        <AlertDescription>{{ submitError }}</AlertDescription>
      </Alert>

      <div class="flex justify-end">
        <Button :disabled="!canStart || submitting" @click="start">
          <Spinner v-if="submitting" data-icon="inline-start" />
          {{ submitting ? copy.gate.starting : copy.gate.start }}
        </Button>
      </div>
    </section>
  </main>
</template>
