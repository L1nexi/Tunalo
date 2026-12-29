<script setup lang="ts">
import { TriangleAlertIcon } from "@lucide/vue"
import { computed } from "vue"

import type { Locale } from "@/api/profile"
import { useAutostart } from "@/autostart"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Switch } from "@/components/ui/switch"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { themeMode } from "@/theme"
import { SETTINGS_COPY } from "../copy"
import SettingsGroup from "../components/SettingsGroup.vue"
import SettingsRow from "../components/SettingsRow.vue"
import { useSettingsContext } from "../store/useSettingsStore"

const { draft, locale, copy, commitChange } = useSettingsContext()
const { enabled, status, canChange, busy, setEnabled, retry } = useAutostart()

const autostartError = computed(() => {
  if (status.value === "load-error") return copy.value.general.loadError
  if (status.value === "save-error") return copy.value.general.saveError
  return ""
})

function setLanguage(value: unknown): void {
  if (value !== "zh" && value !== "en") return
  if (draft.language === value) return
  draft.language = value as Locale
  commitChange({
    zh: SETTINGS_COPY.zh.general.undoLanguage(value),
    en: SETTINGS_COPY.en.general.undoLanguage(value),
  })
}

function setTheme(value: unknown): void {
  if (value === "auto" || value === "light" || value === "dark") {
    themeMode.value = value
  }
}
</script>

<template>
  <div class="flex flex-col gap-6">
    <SettingsGroup :title="copy.general.groupTitle">
      <SettingsRow
        :title="copy.general.language"
        :description="copy.general.languageDescription"
      >
        <Select :model-value="locale" @update:model-value="setLanguage">
          <SelectTrigger
            id="general-language"
            size="sm"
            class="w-32"
            :aria-label="copy.general.language"
          >
            <SelectValue />
          </SelectTrigger>
          <SelectContent align="end">
            <SelectGroup>
              <SelectItem value="zh">简体中文</SelectItem>
              <SelectItem value="en">English</SelectItem>
            </SelectGroup>
          </SelectContent>
        </Select>
      </SettingsRow>

      <SettingsRow
        :title="copy.general.appearance"
        :description="copy.general.appearanceDescription"
      >
        <ToggleGroup
          type="single"
          size="sm"
          :spacing="1"
          class="rounded-lg border border-border bg-muted p-0.5"
          :model-value="themeMode"
          :aria-label="copy.general.appearance"
          @update:model-value="setTheme"
        >
          <ToggleGroupItem value="auto" class="px-2.5">{{ copy.general.themeAuto }}</ToggleGroupItem>
          <ToggleGroupItem value="light" class="px-2.5">{{ copy.general.themeLight }}</ToggleGroupItem>
          <ToggleGroupItem value="dark" class="px-2.5">{{ copy.general.themeDark }}</ToggleGroupItem>
        </ToggleGroup>
      </SettingsRow>

      <SettingsRow
        :title="copy.general.autostart"
        :description="copy.general.autostartDescription"
      >
        <template #meta>
          <p v-if="status === 'unavailable'" class="pt-0.5 text-xs text-muted-foreground/80">
            {{ copy.general.desktopOnly }}
          </p>
          <p v-else-if="busy" class="pt-0.5 text-xs text-muted-foreground" role="status">
            {{ status === 'loading' ? copy.general.loading : copy.general.saving }}
          </p>
        </template>
        <Switch
          id="autostart"
          :model-value="enabled"
          :disabled="!canChange"
          :aria-label="copy.general.autostart"
          @update:model-value="setEnabled"
        />
      </SettingsRow>
    </SettingsGroup>

    <Alert v-if="autostartError" variant="destructive">
      <TriangleAlertIcon />
      <AlertDescription class="flex flex-wrap items-center justify-between gap-3">
        <span>{{ autostartError }}</span>
        <Button type="button" variant="outline" size="xs" @click="retry">
          {{ copy.common.retry }}
        </Button>
      </AlertDescription>
    </Alert>
  </div>
</template>
