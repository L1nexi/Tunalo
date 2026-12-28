<script setup lang="ts">
import { TriangleAlertIcon } from "@lucide/vue"
import { computed, nextTick } from "vue"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { COPY } from "@/setup/copy"
import ApplicationSettings from "@/setup/application/ApplicationSettings.vue"
import {
  useSetupEditor,
  useSetupFlowContext,
  useSetupNativeWindow,
  useSetupScan,
  useSetupWeather,
} from "./useSetupWorkspace"
import SetupWeatherContent from "@/setup/weather/SetupWeatherContent.vue"
import ActivityRulesStep from "@/setup/activity/ActivityRulesStep.vue"
import SceneBindingsStep from "@/setup/scenes/SceneBindingsStep.vue"
import SchedulingStep from "@/setup/scheduling/SchedulingStep.vue"
import WallpaperStep from "@/setup/wallpaper/WallpaperStep.vue"
import ReviewStep from "@/setup/review/ReviewStep.vue"

const { locale, draft, savedDraft, mode, pendingActivity, pendingActivityFields, preferenceLayers } =
  useSetupEditor()
const {
  activePage,
  currentPage,
  evaluation,
  allValid,
  missingSteps,
  stepError,
  stepErrorText,
  submissionError,
  issuesByStep,
  timingOpen,
  scenesTab,
  isStepValid,
  navigateToStep,
  updatePath,
  updateScenes,
  updateEvergreen,
  removeScene,
  updatePreferenceLayers,
  addPreferenceLayer,
  updateDisturbance,
  updateActivity,
  updatePendingActivity,
} = useSetupFlowContext()
const scan = useSetupScan()
const { hasNativeBridge } = useSetupNativeWindow()
const { weatherConnectionState, weatherConnectionSummary, weatherTestedAtText, weatherConnectionError, validatingWeather, testWeatherConnection } =
  useSetupWeather()
const copy = computed(() => COPY[locale.value])

async function openScene(id: string): Promise<void> {
  navigateToStep("scenes")
  scenesTab.value = "scenes"
  await nextTick()
  const targetId = scan.usablePlaylists.value.length ? `scene-playlist-${id}` : `edit-scene-${id}`
  document.getElementById(targetId)?.focus()
}

async function openEvergreen(id: string): Promise<void> {
  navigateToStep("scenes")
  scenesTab.value = "evergreen"
  await nextTick()
  const picker = document.getElementById(`evergreen-playlist-${id}`) as HTMLButtonElement | null
  const target = picker && !picker.disabled ? picker : document.getElementById(`evergreen-share-${id}`)
  target?.focus()
}
</script>

<template>
  <div class="flex w-full flex-col" :class="currentPage.contentClass">
    <template v-if="currentPage.feedback === 'profile'">
      <Alert v-if="stepErrorText" variant="destructive" class="mb-6">
        <TriangleAlertIcon />
        <AlertTitle>{{ copy.common.needsAttention }}</AlertTitle>
        <AlertDescription>{{ stepErrorText }}</AlertDescription>
      </Alert>
      <Alert v-if="submissionError" variant="destructive" class="mb-6">
        <TriangleAlertIcon />
        <AlertTitle>{{ copy.errors.generic }}</AlertTitle>
        <AlertDescription>{{ submissionError }}</AlertDescription>
      </Alert>
    </template>
    <ApplicationSettings v-if="activePage === 'application'" :locale="locale" />
    <WallpaperStep
      v-else-if="activePage === 'wallpaper'"
      :locale="locale"
      :path="draft.wallpaper_engine_path"
      :status="scan.status.value"
      :detail="scan.detail.value"
      :playlists="scan.playlists.value"
      :usable-count="scan.usablePlaylists.value.length"
      :native-bridge="hasNativeBridge"
      :invalid="Boolean(stepError) && !isStepValid('wallpaper')"
      :errors="issuesByStep.wallpaper.wallpaper_engine_path ?? []"
      @update:path="updatePath"
      @scan="scan.rescan"
      @choose="scan.chooseWallpaperEngine"
    />
    <SetupWeatherContent v-else-if="activePage === 'weather'" />
    <SceneBindingsStep
      v-else-if="activePage === 'scenes'"
      :locale="locale"
      :scenes="draft.scenes"
      :evergreen="draft.evergreen"
      :active-tab="scenesTab"
      :playlists="scan.usablePlaylists.value"
      :valid="isStepValid('scenes')"
      :attempted="Boolean(stepError)"
      :errors="issuesByStep.scenes.scenes ?? []"
      :evergreen-errors="issuesByStep.scenes.evergreen ?? []"
      @update:scenes="updateScenes"
      @update:evergreen="updateEvergreen"
      @update:active-tab="scenesTab = $event"
      @remove-scene="removeScene"
      @open-wallpaper="navigateToStep('wallpaper')"
    />
    <SchedulingStep
      v-else-if="activePage === 'scheduling'"
      :locale="locale"
      :layers="preferenceLayers"
      :disturbance="draft.disturbance"
      :timing-open="timingOpen"
      :errors="issuesByStep.scheduling"
      @update:layers="updatePreferenceLayers"
      @add-layer="addPreferenceLayer"
      @update:disturbance="updateDisturbance"
      @update:timing-open="timingOpen = $event"
    />
    <ActivityRulesStep
      v-else-if="activePage === 'activity'"
      :locale="locale"
      :activity="draft.activity"
      :pending="pendingActivity"
      :show-pending="stepError === 'pendingActivity'"
      :conflicts="evaluation.conflicts"
      :errors="issuesByStep.activity.activity ?? []"
      @update:activity="updateActivity"
      @update:pending="updatePendingActivity"
    />
    <ReviewStep
      v-else
      :locale="locale"
      :draft="draft"
      :saved-draft="savedDraft"
      :playlists="scan.usablePlaylists.value"
      :mode="mode"
      :valid="allValid"
      :missing-steps="missingSteps"
      :weather-connection-state="weatherConnectionState"
      :weather-connection-summary="weatherConnectionSummary"
      :weather-tested-at-text="weatherTestedAtText"
      :weather-connection-error="weatherConnectionError"
      :validating-weather="validatingWeather"
      :has-pending-activity="pendingActivityFields.length > 0"
      @validate-weather="testWeatherConnection"
      @open-step="navigateToStep"
      @open-scene="openScene"
      @open-evergreen="openEvergreen"
    />
  </div>
</template>
