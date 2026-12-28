<script setup lang="ts">
import { InfoIcon, PlusIcon } from "@lucide/vue"
import { computed, nextTick } from "vue"
import type { Locale, PlaylistScanResult } from "@/api/profile"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { FieldError } from "@/components/ui/field"
import { Progress } from "@/components/ui/progress"
import { COPY } from "@/setup/copy"
import { duplicateEvergreenPlaylists, evergreenTotalPercent, isValidSharePercent } from "@/setup/profile/model"
import type { EvergreenDraft } from "@/setup/profile/model"
import EvergreenRow from "./EvergreenRow.vue"

const props = defineProps<{
  locale: Locale
  evergreen: Record<string, EvergreenDraft>
  playlists: PlaylistScanResult["playlists"]
  hasScenes: boolean
  attempted: boolean
  errors: string[]
}>()
const emit = defineEmits<{
  "update:evergreen": [evergreen: Record<string, EvergreenDraft>]
}>()

const copy = computed(() => COPY[props.locale].scenes.evergreen)
const entries = computed(() => Object.entries(props.evergreen))
const totalPercent = computed(() => evergreenTotalPercent(props.evergreen))
const remainingPercent = computed(() => Math.max(0, 100 - totalPercent.value))
const allSharesValid = computed(() => entries.value.every(([, entry]) => isValidSharePercent(entry.sharePercent)))
const duplicates = computed(() => duplicateEvergreenPlaylists(props.evergreen))
const takenPlaylists = computed(
  () => new Set(entries.value.map(([, entry]) => entry.playlist).filter(Boolean)),
)
const hasEmptyRow = computed(() => entries.value.some(([, entry]) => !entry.playlist))
const allPlaylistsAssigned = computed(
  () =>
    props.playlists.length > 0 &&
    !hasEmptyRow.value &&
    props.playlists.every((item) => takenPlaylists.value.has(item.name)),
)
const canAdd = computed(() => props.playlists.length > 0 && entries.value.length < props.playlists.length)

function takenByOthers(currentId: string): Set<string> {
  return new Set(
    entries.value
      .filter(([id, entry]) => id !== currentId && Boolean(entry.playlist))
      .map(([, entry]) => entry.playlist),
  )
}

async function addEntry(): Promise<void> {
  if (!canAdd.value) return
  const id = crypto.randomUUID()
  const suggested = totalPercent.value < 100 ? Math.min(20, Math.max(1, 100 - totalPercent.value)) : 10
  emit("update:evergreen", {
    ...props.evergreen,
    [id]: { playlist: "", sharePercent: suggested },
  })
  await nextTick()
  document.getElementById(`evergreen-playlist-${id}`)?.focus()
}

function updatePlaylist(id: string, playlist: string): void {
  const current = props.evergreen[id]
  if (!current) return
  emit("update:evergreen", { ...props.evergreen, [id]: { ...current, playlist } })
}

function updateShare(id: string, sharePercent: number | null): void {
  const current = props.evergreen[id]
  if (!current) return
  emit("update:evergreen", { ...props.evergreen, [id]: { ...current, sharePercent } })
}

async function removeEntry(id: string): Promise<void> {
  const index = entries.value.findIndex(([entryId]) => entryId === id)
  const next = entries.value[index + 1] ?? entries.value[index - 1]
  const updated = { ...props.evergreen }
  delete updated[id]
  emit("update:evergreen", updated)
  await nextTick()
  if (next) {
    const picker = document.getElementById(`evergreen-playlist-${next[0]}`) as HTMLButtonElement | null
    const target = picker && !picker.disabled ? picker : document.getElementById(`evergreen-share-${next[0]}`)
    target?.focus()
    return
  }
  const addButton = document.getElementById("add-evergreen-playlist") as HTMLButtonElement | null
  const fallback = addButton && !addButton.disabled ? addButton : document.getElementById("setup-step-heading")
  fallback?.focus()
}
</script>

<template>
  <div class="flex flex-col gap-5">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex flex-wrap items-center gap-x-3 gap-y-1" aria-live="polite">
        <p class="text-sm text-muted-foreground">{{ copy.count(entries.length) }}</p>
        <p v-if="entries.length" class="text-sm font-medium">
          {{ copy.shareSummary(totalPercent, remainingPercent) }}
        </p>
      </div>
      <Button
        id="add-evergreen-playlist"
        variant="outline"
        :disabled="!canAdd"
        @click="addEntry"
      >
        <PlusIcon data-icon="inline-start" />
        {{ copy.add }}
      </Button>
    </div>

    <Progress v-if="entries.length" :model-value="Math.min(100, totalPercent)" />

    <p v-if="allPlaylistsAssigned && entries.length" class="text-xs text-muted-foreground">
      {{ copy.allAssigned }}
    </p>

    <Alert v-if="totalPercent === 100 && allSharesValid && hasScenes">
      <InfoIcon />
      <AlertDescription>{{ copy.shareFullNotice }}</AlertDescription>
    </Alert>

    <FieldError
      v-if="totalPercent > 100 || errors.length"
      :errors="[...(totalPercent > 100 ? [copy.shareExceeds(totalPercent)] : []), ...errors]"
    />

    <Empty v-if="!entries.length" class="py-12">
      <EmptyHeader>
        <EmptyTitle>{{ copy.emptyTitle }}</EmptyTitle>
        <EmptyDescription>{{ copy.emptyHelp }}</EmptyDescription>
      </EmptyHeader>
      <EmptyContent v-if="playlists.length">
        <Button variant="outline" @click="addEntry">
          <PlusIcon data-icon="inline-start" />
          {{ copy.add }}
        </Button>
      </EmptyContent>
    </Empty>

    <div v-else class="flex flex-col" :aria-label="copy.list">
      <EvergreenRow
        v-for="[id, entry] in entries"
        :key="id"
        :id="id"
        :locale="locale"
        :entry="entry"
        :playlists="playlists"
        :taken-playlists="takenByOthers(id)"
        :duplicate="Boolean(entry.playlist) && duplicates.has(entry.playlist)"
        :attempted="attempted"
        @playlist="updatePlaylist(id, $event)"
        @share="updateShare(id, $event)"
        @remove="removeEntry(id)"
      />
    </div>
  </div>
</template>
