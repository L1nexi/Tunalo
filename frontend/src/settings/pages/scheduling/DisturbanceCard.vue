<script setup lang="ts">
import { computed, onBeforeUnmount } from "vue"

import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import SettingsGroup from "../../components/SettingsGroup.vue"
import SettingsRow from "../../components/SettingsRow.vue"
import {
  detectDisturbancePreset,
  DISTURBANCE_PRESETS,
  isNonNegativeInteger,
  parseNumberInput,
} from "../../model"
import type { DisturbancePreset } from "../../model"
import { useSettingsContext } from "../../store/useSettingsStore"

type TimingKey = "startup_grace_seconds" | "idle_before_switch_seconds" | "cycle_interval_minutes"

const { coordinator, draft, copy, registerFlush, commitChange } = useSettingsContext()

const presetKeys = Object.keys(DISTURBANCE_PRESETS) as DisturbancePreset[]
const activePreset = computed(() => detectDisturbancePreset(draft))
const presetHint = computed(() =>
  activePreset.value === "custom"
    ? copy.value.scheduling.customDescription
    : copy.value.scheduling.presetDescriptions[activePreset.value],
)

const fields = computed(() => [
  {
    key: "startup_grace_seconds" as TimingKey,
    label: copy.value.scheduling.startupGrace,
    unit: copy.value.scheduling.seconds,
    hint: copy.value.scheduling.timingHints.startupGrace,
  },
  {
    key: "idle_before_switch_seconds" as TimingKey,
    label: copy.value.scheduling.idleBeforeSwitch,
    unit: copy.value.scheduling.seconds,
    hint: copy.value.scheduling.timingHints.idleBeforeSwitch,
  },
  {
    key: "cycle_interval_minutes" as TimingKey,
    label: copy.value.scheduling.cycleInterval,
    unit: copy.value.scheduling.minutes,
    hint: copy.value.scheduling.timingHints.cycleInterval,
  },
])

function selectPreset(value: unknown): void {
  if (typeof value !== "string" || !(value in DISTURBANCE_PRESETS)) return
  draft.disturbance = { ...DISTURBANCE_PRESETS[value as DisturbancePreset] }
  commitChange(copy.value.scheduling.undoDisturbance)
}

function updateTiming(key: TimingKey, value: string | number): void {
  draft.disturbance = { ...draft.disturbance, [key]: parseNumberInput(value) }
  coordinator.markLocalDraft(true)
}

function commitTiming(): void {
  commitChange(copy.value.scheduling.undoDisturbance)
}

const unregisterFlush = registerFlush(commitTiming)
onBeforeUnmount(unregisterFlush)
</script>

<template>
  <SettingsGroup :title="copy.scheduling.disturbanceTitle">
    <SettingsRow
      :title="copy.scheduling.disturbanceLevel"
      :description="presetHint"
    >
      <Select
        :model-value="activePreset === 'custom' ? undefined : activePreset"
        @update:model-value="selectPreset"
      >
        <SelectTrigger
          id="disturbance-preset"
          size="sm"
          class="w-36"
          :aria-label="copy.scheduling.disturbanceLevel"
        >
          <SelectValue :placeholder="copy.common.custom" />
        </SelectTrigger>
        <SelectContent align="end">
          <SelectGroup>
            <SelectItem v-for="key in presetKeys" :key="key" :value="key">
              {{ copy.scheduling.disturbanceLabels[key] }}
            </SelectItem>
          </SelectGroup>
        </SelectContent>
      </Select>
    </SettingsRow>

    <SettingsRow
      v-for="field in fields"
      :key="field.key"
      :title="field.label"
      :description="field.hint"
    >
      <template #meta>
        <p
          v-if="!isNonNegativeInteger(draft.disturbance[field.key])"
          class="pt-0.5 text-xs text-destructive"
          role="alert"
        >
          {{ copy.scheduling.nonNegative }}
        </p>
      </template>

      <InputGroup class="h-8 w-28">
        <InputGroupInput
          :id="field.key"
          type="number"
          min="0"
          step="1"
          class="no-spinner text-right text-sm tabular-nums"
          :aria-label="field.label"
          :model-value="draft.disturbance[field.key] ?? ''"
          :aria-invalid="!isNonNegativeInteger(draft.disturbance[field.key]) || undefined"
          @update:model-value="updateTiming(field.key, $event)"
          @blur="commitTiming"
          @keydown.enter.prevent="commitTiming"
        />
        <InputGroupAddon align="inline-end" class="text-xs text-muted-foreground">
          {{ field.unit }}
        </InputGroupAddon>
      </InputGroup>
    </SettingsRow>
  </SettingsGroup>
</template>
