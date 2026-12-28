<script setup lang="ts">
import { Trash2Icon } from "@lucide/vue"
import { computed } from "vue"
import type { Locale, PlaylistScanResult } from "@/api/profile"
import { Button } from "@/components/ui/button"
import { Field, FieldError } from "@/components/ui/field"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { COPY } from "@/setup/copy"
import { isValidSharePercent, parseNumberInput, playlistBindingStatus } from "@/setup/profile/model"
import type { EvergreenDraft } from "@/setup/profile/model"
import PlaylistPicker from "./PlaylistPicker.vue"

const props = defineProps<{
  id: string
  locale: Locale
  entry: EvergreenDraft
  playlists: PlaylistScanResult["playlists"]
  takenPlaylists: ReadonlySet<string>
  duplicate: boolean
  attempted: boolean
}>()
const emit = defineEmits<{
  playlist: [name: string]
  share: [value: number | null]
  remove: []
}>()

const scenesCopy = computed(() => COPY[props.locale].scenes)
const evergreenCopy = computed(() => scenesCopy.value.evergreen)
const available = computed(() => new Set(props.playlists.map((item) => item.name)))
const selectablePlaylists = computed(() =>
  props.playlists.filter((item) => item.name === props.entry.playlist || !props.takenPlaylists.has(item.name)),
)
const bindingStatus = computed(() => playlistBindingStatus(props.entry.playlist, available.value))
const playlistError = computed(() => {
  if (props.duplicate) return evergreenCopy.value.duplicatePlaylist
  if (!props.attempted) return ""
  if (bindingStatus.value === "unbound") return evergreenCopy.value.bindingRequired
  if (bindingStatus.value === "unavailable") return scenesCopy.value.unavailablePlaylist
  return ""
})
const shareInvalid = computed(() => !isValidSharePercent(props.entry.sharePercent))

function onShareInput(value: string | number): void {
  emit("share", parseNumberInput(value))
}
</script>

<template>
  <div
    class="grid min-w-0 grid-cols-[minmax(0,1fr)_auto] items-start gap-x-3 gap-y-2 border-b py-3 last:border-b-0 md:grid-cols-[minmax(0,1fr)_9.5rem_auto] md:py-4"
    role="group"
    :aria-label="entry.playlist || evergreenCopy.list"
  >
    <Field class="min-w-0 gap-1.5" :data-invalid="Boolean(playlistError) || undefined">
      <PlaylistPicker
        :id="`evergreen-playlist-${id}`"
        :model-value="entry.playlist"
        :locale="locale"
        :playlists="selectablePlaylists"
        :label="`${entry.playlist || evergreenCopy.add}: ${scenesCopy.playlist}`"
        :invalid="Boolean(playlistError)"
        :describedby="playlistError ? `evergreen-playlist-error-${id}` : undefined"
        @update:model-value="emit('playlist', $event)"
      />
      <FieldError
        v-if="playlistError"
        :id="`evergreen-playlist-error-${id}`"
        :errors="[playlistError]"
      />
    </Field>
    <Field
      class="col-span-2 row-start-2 gap-1.5 md:col-span-1 md:row-start-auto"
      :data-invalid="shareInvalid || undefined"
    >
      <InputGroup>
        <InputGroupInput
          :id="`evergreen-share-${id}`"
          type="number"
          min="1"
          max="100"
          step="1"
          inputmode="numeric"
          :model-value="entry.sharePercent ?? ''"
          :aria-label="`${entry.playlist || evergreenCopy.add}: ${evergreenCopy.shareLabel}`"
          :aria-invalid="shareInvalid || undefined"
          :aria-describedby="shareInvalid ? `evergreen-share-error-${id}` : undefined"
          @update:model-value="onShareInput"
        />
        <InputGroupAddon align="inline-end">%</InputGroupAddon>
      </InputGroup>
      <FieldError
        v-if="shareInvalid"
        :id="`evergreen-share-error-${id}`"
        :errors="[evergreenCopy.invalidShare]"
      />
    </Field>
    <div class="col-start-2 row-start-1 flex gap-1 md:col-start-3">
      <Button
        variant="ghost"
        size="icon-sm"
        :aria-label="`${scenesCopy.remove}: ${entry.playlist || evergreenCopy.add}`"
        :title="scenesCopy.remove"
        @click="emit('remove')"
      >
        <Trash2Icon />
      </Button>
    </div>
  </div>
</template>
