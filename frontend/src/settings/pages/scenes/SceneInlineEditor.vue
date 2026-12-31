<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from "vue"

import type { Dimension, DimensionCues, SceneProfile } from "@/api/profile"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { formatSituationPreview, formatSituationSummary } from "../../copy"
import { copyScene, SCENE_CUES, SCENE_DIMENSIONS } from "../../model"
import { useSettingsContext } from "../../store/useSettingsStore"

const props = defineProps<{
  scene: SceneProfile | null
}>()

const emit = defineEmits<{
  save: [scene: SceneProfile]
  cancel: []
}>()

const { locale, copy } = useSettingsContext()
const local = ref<SceneProfile>(
  props.scene === null
    ? { name: "", situation: {}, playlist: "" }
    : copyScene(props.scene),
)
const nameEdited = ref(props.scene !== null)
const attempted = ref(false)

function focusNameInput(): void {
  document.getElementById("inline-scene-name")?.focus()
}

const summary = computed(() => formatSituationSummary(local.value.situation, locale.value))
const activeDimensions = computed(() =>
  SCENE_DIMENSIONS.filter((dimension) => (local.value.situation[dimension]?.length ?? 0) > 0),
)
const totalSelectedCues = computed(() =>
  activeDimensions.value.reduce((total, dim) => total + (local.value.situation[dim]?.length ?? 0), 0),
)
const previewText = computed(() => {
  const dimCount = activeDimensions.value.length
  if (dimCount === 0) return ""
  const sameAsName = local.value.name.trim() === summary.value
  if (dimCount === 1) {
    if (totalSelectedCues.value <= 1 || sameAsName) return ""
    return summary.value
  }
  if (sameAsName) {
    return copy.value.scenes.matchAllGroupsHint(dimCount)
  }
  return formatSituationPreview(local.value.situation, locale.value)
})
const nameInvalid = computed(() => attempted.value && !local.value.name.trim())
const cuesInvalid = computed(() => attempted.value && !summary.value)

function updateName(value: string | number): void {
  local.value.name = String(value)
  nameEdited.value = true
}

function setCues(dimension: Dimension, value: unknown): void {
  const cues = value as string[]
  if (!cues.length) {
    delete local.value.situation[dimension]
  } else {
    switch (dimension) {
      case "season":
        local.value.situation.season = cues as DimensionCues["season"][]
        break
      case "time":
        local.value.situation.time = cues as DimensionCues["time"][]
        break
      case "weather":
        local.value.situation.weather = cues as DimensionCues["weather"][]
        break
      case "activity":
        local.value.situation.activity = cues as DimensionCues["activity"][]
        break
    }
  }
  if (!nameEdited.value) {
    local.value.name = summary.value
  }
}

async function submit(): Promise<void> {
  attempted.value = true
  if (!local.value.name.trim() || !summary.value) {
    await nextTick()
    if (!local.value.name.trim()) {
      focusNameInput()
    }
    return
  }
  emit("save", {
    ...copyScene(local.value),
    name: local.value.name.trim(),
  })
}

onMounted(() => {
  void nextTick(focusNameInput)
})
</script>

<template>
  <form
    class="flex flex-col divide-y divide-border bg-muted/25"
    @submit.prevent="submit"
    @keydown.esc.stop.prevent="emit('cancel')"
  >
    <div class="flex flex-col gap-2 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between sm:gap-6">
      <div class="flex min-w-0 flex-col gap-0.5">
        <label for="inline-scene-name" class="text-sm font-medium text-card-foreground">
          {{ copy.scenes.nameLabel }}
        </label>
        <p v-if="nameInvalid" class="text-xs text-destructive" role="alert">
          {{ copy.scenes.nameRequired }}
        </p>
      </div>
      <Input
        id="inline-scene-name"
        class="h-8 w-full text-sm sm:w-56"
        :model-value="local.name"
        :placeholder="copy.scenes.namePlaceholder"
        :aria-invalid="nameInvalid || undefined"
        @update:model-value="updateName"
      />
    </div>

    <div
      v-for="dimension in SCENE_DIMENSIONS"
      :key="dimension"
      class="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-6"
    >
      <span class="shrink-0 text-sm font-medium text-card-foreground">
        {{ copy.scenes.presetGroups[dimension] }}
      </span>
      <ToggleGroup
        type="multiple"
        size="sm"
        :spacing="1"
        class="flex-wrap self-start rounded-lg border border-border bg-muted p-0.5 sm:self-auto"
        :aria-label="copy.scenes.presetGroups[dimension]"
        :model-value="local.situation[dimension] ?? []"
        @update:model-value="setCues(dimension, $event)"
      >
        <ToggleGroupItem
          v-for="cue in SCENE_CUES[dimension]"
          :key="cue"
          :value="cue"
          class="h-7 px-2.5 text-xs"
        >
          {{ copy.scenes.cueLabels[cue] }}
        </ToggleGroupItem>
      </ToggleGroup>
    </div>

    <div class="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
      <div class="min-w-0 flex-1">
        <p v-if="cuesInvalid" class="text-xs text-destructive" role="alert">
          {{ copy.scenes.cuesRequired }}
        </p>
        <p v-else-if="previewText" class="text-xs text-muted-foreground" role="status">
          {{ previewText }}
        </p>
      </div>
      <div class="flex shrink-0 items-center gap-2">
        <Button type="button" variant="ghost" size="xs" @click="emit('cancel')">
          {{ copy.common.cancel }}
        </Button>
        <Button type="submit" size="xs">
          {{ copy.common.done }}
        </Button>
      </div>
    </div>
  </form>
</template>
