<script setup lang="ts">
import { computed } from "vue"

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { COPY, ZH_WEATHER_SAVE_PROMPT } from "@/setup/copy"
import {
  useSetupEditor,
  useSetupNativeWindow,
  useSetupSubmission,
  useSetupWeather,
} from "./useSetupWorkspace"

const { locale, mode } = useSetupEditor()
const { closeDialogOpen, closeWindow } = useSetupNativeWindow()
const { submitting, evergreenFullDialogOpen, submitProfile } = useSetupSubmission()
const { weatherSaveDialogOpen, weatherSaveFailure } = useSetupWeather()
const copy = computed(() => COPY[locale.value])
let closeReturnFocus: HTMLElement | null = null

function rememberCloseFocus(): void {
  closeReturnFocus = document.activeElement as HTMLElement
}

function restoreCloseFocus(event: Event): void {
  event.preventDefault()
  closeReturnFocus?.focus()
}
</script>

<template>
  <AlertDialog v-model:open="closeDialogOpen">
    <AlertDialogContent
      v-if="closeDialogOpen"
      @open-auto-focus="rememberCloseFocus"
      @close-auto-focus="restoreCloseFocus"
    >
      <AlertDialogHeader>
        <AlertDialogTitle>{{ copy.nav.discardTitle }}</AlertDialogTitle>
        <AlertDialogDescription>{{
          mode === "setup" ? copy.nav.discardSetupDescription : copy.nav.discardSettingsDescription
        }}</AlertDialogDescription>
      </AlertDialogHeader>
      <AlertDialogFooter>
        <AlertDialogCancel>{{ copy.nav.keepEditing }}</AlertDialogCancel>
        <AlertDialogAction @click="closeWindow">{{ copy.nav.discardChanges }}</AlertDialogAction>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
  <AlertDialog v-model:open="evergreenFullDialogOpen">
    <AlertDialogContent>
      <AlertDialogHeader>
        <AlertDialogTitle>{{ copy.review.evergreenFullTitle }}</AlertDialogTitle>
        <AlertDialogDescription>{{ copy.review.evergreenFullDescription }}</AlertDialogDescription>
      </AlertDialogHeader>
      <AlertDialogFooter>
        <AlertDialogCancel>{{ copy.common.cancel }}</AlertDialogCancel>
        <AlertDialogAction
          :disabled="submitting"
          @click="submitProfile({ allowFullEvergreen: true })"
        >{{ copy.review.continueSave }}</AlertDialogAction>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
  <AlertDialog v-model:open="weatherSaveDialogOpen">
    <AlertDialogContent>
      <AlertDialogHeader>
        <AlertDialogTitle>{{
          locale === "zh" ? ZH_WEATHER_SAVE_PROMPT.title : copy.errors.weatherValidationUnavailable
        }}</AlertDialogTitle>
        <AlertDialogDescription>
          {{ weatherSaveFailure }}
          <template v-if="locale === 'zh'">{{ ZH_WEATHER_SAVE_PROMPT.description }}</template>
        </AlertDialogDescription>
      </AlertDialogHeader>
      <AlertDialogFooter>
        <AlertDialogCancel>{{ copy.common.back }}</AlertDialogCancel>
        <AlertDialogAction
          :disabled="submitting"
          @click="submitProfile({ allowUnverifiedWeather: true, allowFullEvergreen: true })"
        >{{
          mode === "setup" ? copy.review.create : copy.review.save
        }}</AlertDialogAction>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
</template>
