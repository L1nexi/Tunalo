<script setup lang="ts">
import { ChevronRightIcon, CircleHelpIcon } from "@lucide/vue"
import { computed, onBeforeUnmount, ref } from "vue"

import { Button } from "@/components/ui/button"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"
import { cn } from "@/lib/utils"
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
const advancedOpen = ref(false)

const presetKeys = Object.keys(DISTURBANCE_PRESETS) as DisturbancePreset[]
const activePreset = computed(() => detectDisturbancePreset(draft))
const summaryText = computed(() =>
  copy.value.scheduling.timingSummary(
    draft.disturbance.startup_grace_seconds,
    draft.disturbance.idle_before_switch_seconds,
    draft.disturbance.cycle_interval_minutes,
  ),
)
const presetHint = computed(() =>
  activePreset.value === "custom"
    ? copy.value.common.custom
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
      <template #meta>
        <p class="pt-0.5 text-xs tabular-nums text-muted-foreground/85" role="status">
          {{ summaryText }}
        </p>
      </template>

      <Select
        :model-value="activePreset === 'custom' ? undefined : activePreset"
        @update:model-value="selectPreset"
      >
        <SelectTrigger class="w-32 sm:hidden" size="sm" :aria-label="copy.scheduling.disturbanceLevel">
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

      <ToggleGroup
        type="single"
        size="sm"
        :spacing="1"
        class="hidden rounded-lg border border-border bg-muted p-0.5 sm:flex"
        :model-value="activePreset === 'custom' ? undefined : activePreset"
        :aria-label="copy.scheduling.disturbanceLevel"
        @update:model-value="selectPreset"
      >
        <ToggleGroupItem v-for="key in presetKeys" :key="key" :value="key" class="px-2.5 text-xs">
          {{ copy.scheduling.disturbanceLabels[key] }}
        </ToggleGroupItem>
      </ToggleGroup>
    </SettingsRow>

    <Collapsible v-model:open="advancedOpen">
      <CollapsibleTrigger as-child>
        <button
          type="button"
          class="flex w-full items-center gap-2 px-4 py-3 text-left text-xs font-medium text-muted-foreground transition-colors outline-none hover:bg-muted/40 hover:text-foreground focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
        >
          <span>{{ copy.scheduling.customTiming }}</span>
          <ChevronRightIcon :class="cn('size-3.5 transition-transform duration-150', advancedOpen && 'rotate-90')" />
        </button>
      </CollapsibleTrigger>
      <CollapsibleContent class="border-t border-border bg-muted/25 px-4 py-4">
        <TooltipProvider>
          <div class="grid gap-4 sm:grid-cols-3">
            <div v-for="field in fields" :key="field.key" class="flex flex-col gap-1.5">
              <div class="flex items-center gap-1">
                <label :for="field.key" class="text-xs font-medium text-foreground">
                  {{ field.label }}
                </label>
                <Tooltip>
                  <TooltipTrigger as-child>
                    <Button type="button" variant="ghost" size="icon-xs" class="size-5 text-muted-foreground" :aria-label="field.label">
                      <CircleHelpIcon class="size-3.5" />
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent side="top" class="max-w-60 text-xs leading-relaxed">
                    {{ field.hint }}
                  </TooltipContent>
                </Tooltip>
              </div>
              <InputGroup class="h-8">
                <InputGroupInput
                  :id="field.key"
                  type="number"
                  min="0"
                  step="1"
                  class="no-spinner text-sm tabular-nums"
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
              <p
                v-if="!isNonNegativeInteger(draft.disturbance[field.key])"
                class="text-[11px] text-destructive"
              >
                {{ copy.scheduling.nonNegative }}
              </p>
            </div>
          </div>
        </TooltipProvider>
      </CollapsibleContent>
    </Collapsible>
  </SettingsGroup>
</template>
