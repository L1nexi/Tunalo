<script setup lang="ts">
import { computed, onBeforeUnmount } from "vue"

import NumberComboInput from "../../components/NumberComboInput.vue"
import SettingsGroup from "../../components/SettingsGroup.vue"
import SettingsRow from "../../components/SettingsRow.vue"
import { DISTURBANCE_SUGGESTIONS, isNonNegativeInteger } from "../../model"
import { useSettingsContext } from "../../store/useSettingsStore"

type TimingKey = keyof typeof DISTURBANCE_SUGGESTIONS

const { coordinator, draft, copy, registerFlush, commitChange } = useSettingsContext()

const fields = computed(() => [
  {
    key: "startup_grace_seconds" as TimingKey,
    label: copy.value.scheduling.startupGrace,
    unit: copy.value.scheduling.seconds,
    hint: copy.value.scheduling.timingHints.startupGrace,
    suggestions: DISTURBANCE_SUGGESTIONS.startup_grace_seconds.map((value) => ({
      value,
      label: copy.value.scheduling.timingOptionLabel.startupGrace(value),
    })),
  },
  {
    key: "idle_before_switch_seconds" as TimingKey,
    label: copy.value.scheduling.idleBeforeSwitch,
    unit: copy.value.scheduling.seconds,
    hint: copy.value.scheduling.timingHints.idleBeforeSwitch,
    suggestions: DISTURBANCE_SUGGESTIONS.idle_before_switch_seconds.map((value) => ({
      value,
      label: copy.value.scheduling.timingOptionLabel.idleBeforeSwitch(value),
    })),
  },
  {
    key: "cycle_interval_minutes" as TimingKey,
    label: copy.value.scheduling.cycleInterval,
    unit: copy.value.scheduling.minutes,
    hint: copy.value.scheduling.timingHints.cycleInterval,
    suggestions: DISTURBANCE_SUGGESTIONS.cycle_interval_minutes.map((value) => ({
      value,
      label: copy.value.scheduling.timingOptionLabel.cycleInterval(value),
    })),
  },
])

function updateTiming(key: TimingKey, value: number | null): void {
  draft.disturbance = { ...draft.disturbance, [key]: value }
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

      <NumberComboInput
        :id="field.key"
        :model-value="draft.disturbance[field.key]"
        :unit="field.unit"
        :label="field.label"
        :suggestions-label="copy.scheduling.suggestionsAria(field.label)"
        :suggestions="field.suggestions"
        :invalid="!isNonNegativeInteger(draft.disturbance[field.key])"
        @update:model-value="updateTiming(field.key, $event)"
        @commit="commitTiming"
      />
    </SettingsRow>
  </SettingsGroup>
</template>
