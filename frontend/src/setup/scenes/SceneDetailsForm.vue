<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue"
import type { Dimension, DimensionCues, Locale, PlaylistScanResult, SceneProfile } from "@/api/profile"
import { Button } from "@/components/ui/button"
import { DialogFooter } from "@/components/ui/dialog"
import {
  Field,
  FieldError,
  FieldGroup,
  FieldLabel,
  FieldLegend,
  FieldSet,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { COPY, situationSummary } from "@/setup/copy"
import { copyScene, sceneFingerprint } from "@/setup/profile/model"
import { SCENE_CUES, SCENE_DIMENSIONS } from "./situation"
import ScenePlaylistField from "./ScenePlaylistField.vue"

const props = defineProps<{
  locale: Locale
  scene: SceneProfile | null
  playlists: PlaylistScanResult["playlists"]
}>()
const emit = defineEmits<{ cancel: []; save: [scene: SceneProfile]; dirty: [changed: boolean] }>()
const copy = computed(() => COPY[props.locale].scenes)
const draft = ref<SceneProfile>(
  props.scene === null ? { name: "", situation: {}, playlist: "" } : copyScene(props.scene),
)
const nameEdited = ref(props.scene !== null)
const attempted = ref(false)
const summary = computed(() => situationSummary(draft.value.situation, props.locale))
const baseline = sceneFingerprint({ scene: draft.value })

watch(
  () => sceneFingerprint({ scene: draft.value }) !== baseline,
  (changed) => emit("dirty", changed),
  { immediate: true },
)

function updateName(value: string | number): void {
  draft.value.name = String(value)
  nameEdited.value = true
}

function setCues(dimension: Dimension, value: unknown): void {
  const cues = value as string[]
  if (!cues.length) {
    delete draft.value.situation[dimension]
  } else {
    switch (dimension) {
      case "weather":
        draft.value.situation.weather = cues as DimensionCues["weather"][]
        break
      case "activity":
        draft.value.situation.activity = cues as DimensionCues["activity"][]
        break
      case "time":
        draft.value.situation.time = cues as DimensionCues["time"][]
        break
      case "season":
        draft.value.situation.season = cues as DimensionCues["season"][]
        break
    }
  }
  if (!nameEdited.value) draft.value.name = summary.value
}

async function save(): Promise<void> {
  attempted.value = true
  if (!draft.value.name.trim() || !summary.value) {
    await nextTick()
    document.getElementById(!draft.value.name.trim() ? "scene-name" : "scene-associations-error")?.focus()
    return
  }
  emit("save", { ...draft.value, name: draft.value.name.trim() })
}
</script>

<template>
  <form
    id="scene-editor-form"
    class="min-h-0 overflow-y-auto overscroll-contain px-5 py-5 sm:px-6"
    @submit.prevent="save"
  >
    <FieldGroup>
      <Field :data-invalid="(attempted && !draft.name.trim()) || undefined">
        <FieldLabel for="scene-name">{{ copy.name }}</FieldLabel>
        <Input
          id="scene-name"
          :model-value="draft.name"
          :placeholder="copy.namePlaceholder"
          :aria-invalid="attempted && !draft.name.trim()"
          :aria-describedby="attempted && !draft.name.trim() ? 'scene-name-error' : undefined"
          @update:model-value="updateName"
        />
        <FieldError
          v-if="attempted && !draft.name.trim()"
          id="scene-name-error"
          :errors="[copy.requiredName]"
        />
      </Field>
      <FieldSet class="relative block" :data-invalid="(attempted && !summary) || undefined">
        <FieldLegend class="sr-only">{{ copy.association }}</FieldLegend>
        <FieldGroup>
          <FieldGroup class="grid gap-5 sm:grid-cols-2">
            <Field v-for="dimension in SCENE_DIMENSIONS" :key="dimension">
              <div class="flex items-center justify-between gap-3">
                <FieldLabel :id="`scene-${dimension}-label`">{{ copy.groups[dimension] }}</FieldLabel>
              </div>
              <ToggleGroup
                type="multiple"
                variant="outline"
                :spacing="2"
                class="flex-wrap"
                :aria-labelledby="`scene-${dimension}-label`"
                :aria-invalid="attempted && !summary"
                :model-value="draft.situation[dimension] ?? []"
                @update:model-value="setCues(dimension, $event)"
              >
                <ToggleGroupItem v-for="cue in SCENE_CUES[dimension]" :key="cue" :value="cue">
                  {{ copy.semanticLabels[cue] }}
                </ToggleGroupItem>
              </ToggleGroup>
            </Field>
          </FieldGroup>
          <FieldError
            v-if="attempted && !summary"
            id="scene-associations-error"
            tabindex="-1"
            :errors="[copy.requiredAssociation]"
          />
        </FieldGroup>
      </FieldSet>
      <ScenePlaylistField
        v-model="draft.playlist"
        :locale="locale"
        :playlists="playlists"
        :label="copy.playlist"
      />
    </FieldGroup>
  </form>
  <DialogFooter class="shrink-0 flex-row flex-wrap items-center gap-2 px-5 py-4 sm:px-6">
    <Button type="button" variant="outline" @click="emit('cancel')">{{ copy.cancel }}</Button>
    <Button type="submit" form="scene-editor-form">{{ scene !== null ? copy.done : copy.add }}</Button>
  </DialogFooter>
</template>
