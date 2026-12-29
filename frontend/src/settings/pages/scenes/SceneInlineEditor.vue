<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from "vue"

import type { Dimension, DimensionCues, SceneProfile } from "@/api/profile"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { formatSituationSummary } from "../../copy"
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
    class="flex flex-col gap-3.5 bg-muted/35 px-4 py-4"
    @submit.prevent="submit"
    @keydown.esc.stop.prevent="emit('cancel')"
  >
    <div class="flex flex-col gap-1.5">
      <label for="inline-scene-name" class="text-xs font-medium text-muted-foreground">
        {{ copy.scenes.nameLabel }}
      </label>
      <Input
        id="inline-scene-name"
        class="h-8 max-w-xs text-sm"
        :model-value="local.name"
        :placeholder="copy.scenes.namePlaceholder"
        :aria-invalid="nameInvalid || undefined"
        @update:model-value="updateName"
      />
      <p v-if="nameInvalid" class="text-xs text-destructive" role="alert">
        {{ copy.scenes.nameRequired }}
      </p>
    </div>

    <div class="flex flex-col gap-2">
      <p class="text-xs font-medium text-muted-foreground">{{ copy.scenes.situationLabel }}</p>
      <div class="grid gap-2.5 sm:grid-cols-2">
        <div
          v-for="dimension in SCENE_DIMENSIONS"
          :key="dimension"
          class="flex items-center gap-2"
        >
          <span class="w-10 shrink-0 text-xs text-muted-foreground">
            {{ copy.scenes.presetGroups[dimension] }}
          </span>
          <ToggleGroup
            type="multiple"
            variant="outline"
            size="sm"
            :spacing="1"
            class="flex-wrap"
            :aria-label="copy.scenes.presetGroups[dimension]"
            :model-value="local.situation[dimension] ?? []"
            @update:model-value="setCues(dimension, $event)"
          >
            <ToggleGroupItem
              v-for="cue in SCENE_CUES[dimension]"
              :key="cue"
              :value="cue"
              class="h-7 px-2 text-xs"
            >
              {{ copy.scenes.cueLabels[cue] }}
            </ToggleGroupItem>
          </ToggleGroup>
        </div>
      </div>
      <p v-if="cuesInvalid" class="text-xs text-destructive" role="alert">
        {{ copy.scenes.cuesRequired }}
      </p>
    </div>

    <div class="flex items-center justify-end gap-2 pt-1">
      <Button type="button" variant="ghost" size="xs" @click="emit('cancel')">
        {{ copy.common.cancel }}
      </Button>
      <Button type="submit" size="xs">
        {{ copy.common.done }}
      </Button>
    </div>
  </form>
</template>
