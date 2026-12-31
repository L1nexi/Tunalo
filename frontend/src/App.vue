<script setup lang="ts">
import { onMounted, ref, shallowRef } from "vue"

import type { Locale, Profile } from "@/api/profile"
import { ApiError, getProfile } from "@/api/profile"
import TunaloMark from "@/components/TunaloMark.vue"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { Toaster } from "@/components/ui/sonner"
import { SETTINGS_COPY } from "@/settings/copy"
import MinimalSetupGate from "@/settings/shell/MinimalSetupGate.vue"
import SettingsShell from "@/settings/shell/SettingsShell.vue"

type AppState = "loading" | "gate" | "ready" | "unavailable"

const params = new URLSearchParams(window.location.search)
const initialLocale: Locale = params.get("locale") === "zh" ? "zh" : "en"
const initialOnboarding = ref(params.get("onboarding") === "1")

const state = ref<AppState>("loading")
const profile = shallowRef<Profile | null>(null)
const detail = ref("")

document.documentElement.lang = initialLocale === "zh" ? "zh-CN" : "en"
document.title = SETTINGS_COPY[initialLocale].windowTitle

async function loadProfile(): Promise<void> {
  state.value = "loading"
  detail.value = ""
  try {
    const loaded = await getProfile()
    profile.value = loaded
    state.value = loaded === null ? "gate" : "ready"
  } catch (error) {
    state.value = "unavailable"
    detail.value = error instanceof ApiError ? error.message : SETTINGS_COPY[initialLocale].errors.generic
  }
}

function handleProfileCreated(created: Profile): void {
  profile.value = created
  initialOnboarding.value = true
  state.value = "ready"
}

onMounted(loadProfile)
</script>

<template>
  <SettingsShell
    v-if="state === 'ready' && profile !== null"
    :initial-profile="profile"
    :initial-locale="initialLocale"
    :initial-onboarding="initialOnboarding"
  />

  <MinimalSetupGate
    v-else-if="state === 'gate'"
    :initial-locale="initialLocale"
    @created="handleProfileCreated"
  />

  <main v-else class="grid min-h-[100dvh] place-items-center bg-background p-6 text-foreground">
    <section v-if="state === 'loading'" class="flex w-full max-w-md flex-col gap-5" aria-busy="true">
      <div class="flex items-center gap-2.5">
        <TunaloMark class="size-6 text-primary" />
        <h1 class="text-lg font-semibold">{{ SETTINGS_COPY[initialLocale].loading.title }}</h1>
      </div>
      <div class="flex flex-col gap-3">
        <Skeleton class="h-10 w-full" />
        <Skeleton class="h-24 w-full" />
        <Skeleton class="h-10 w-2/3" />
      </div>
    </section>

    <section v-else class="flex w-full max-w-md flex-col gap-4 rounded-xl border border-border bg-card p-6">
      <h1 class="text-lg font-semibold">{{ SETTINGS_COPY[initialLocale].unavailable.title }}</h1>
      <p class="text-[13px] text-muted-foreground">{{ SETTINGS_COPY[initialLocale].unavailable.description }}</p>
      <p class="text-[13px] text-destructive" role="alert">{{ detail }}</p>
      <Button class="self-start" @click="loadProfile">{{ SETTINGS_COPY[initialLocale].unavailable.retry }}</Button>
    </section>
  </main>

  <Toaster position="bottom-right" />
</template>
