<script setup lang="ts">
import { InfoIcon, PlusIcon, Trash2Icon, TriangleAlertIcon } from "@lucide/vue"
import { computed, nextTick, onBeforeUnmount } from "vue"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { cn } from "@/lib/utils"
import PlaylistCombobox from "../../components/PlaylistCombobox.vue"
import SettingsGroup from "../../components/SettingsGroup.vue"
import {
  duplicateEvergreenPlaylists,
  evergreenTotalPercent,
  isValidSharePercent,
  parseNumberInput,
  playlistBindingStatus,
  scaleEvergreenTo100,
} from "../../model"
import { useSettingsContext } from "../../store/useSettingsStore"

const SLICE_COLORS = [
  "bg-chart-1",
  "bg-chart-2",
  "bg-chart-3",
  "bg-chart-4",
  "bg-chart-5",
]

const {
  coordinator,
  draft,
  copy,
  usablePlaylists,
  availablePlaylistNames,
  registerFlush,
  commitChange,
} = useSettingsContext()

const entries = computed(() => Object.entries(draft.evergreen))
const totalPercent = computed(() => evergreenTotalPercent(draft.evergreen))
const remainingPercent = computed(() => Math.max(0, 100 - totalPercent.value))
const overLimit = computed(() => totalPercent.value > 100)
const duplicates = computed(() => duplicateEvergreenPlaylists(draft.evergreen))
const hasScenes = computed(() => Object.keys(draft.scenes).length > 0)

const takenPlaylists = computed(
  () => new Set(entries.value.map(([, entry]) => entry.playlist).filter(Boolean)),
)
const canAdd = computed(
  () => usablePlaylists.value.length > 0 && entries.value.length < usablePlaylists.value.length,
)

function selectablePlaylists(currentPlaylist: string) {
  return usablePlaylists.value.filter(
    (item) => item.name === currentPlaylist || !takenPlaylists.value.has(item.name),
  )
}

function rowPlaylistStatus(playlist: string): "bound" | "unbound" | "unavailable" {
  return playlistBindingStatus(playlist, availablePlaylistNames.value)
}

function addEntry(): void {
  if (!canAdd.value) return
  const id = crypto.randomUUID()
  const suggested = totalPercent.value < 100 ? Math.min(20, Math.max(1, 100 - totalPercent.value)) : 10
  draft.evergreen = {
    ...draft.evergreen,
    [id]: { playlist: "", sharePercent: suggested },
  }
  commitChange(copy.value.scenes.evergreen.undoAdd)
  void nextTick(() => document.getElementById(`evergreen-playlist-${id}`)?.focus())
}

function updatePlaylist(id: string, playlist: string): void {
  const current = draft.evergreen[id]
  if (!current || current.playlist === playlist) return
  draft.evergreen = { ...draft.evergreen, [id]: { ...current, playlist } }
  commitChange(copy.value.scenes.evergreen.undoEdit)
}

function updateShare(id: string, value: string | number): void {
  const current = draft.evergreen[id]
  if (!current) return
  const sharePercent = parseNumberInput(value)
  draft.evergreen = { ...draft.evergreen, [id]: { ...current, sharePercent } }
  coordinator.markLocalDraft(true)
}

function commitShare(): void {
  commitChange(copy.value.scenes.evergreen.undoEdit)
}

const unregisterFlush = registerFlush(commitShare)
onBeforeUnmount(unregisterFlush)

function removeEntry(id: string): void {
  if (!draft.evergreen[id]) return
  const updated = { ...draft.evergreen }
  delete updated[id]
  draft.evergreen = updated
  commitChange(copy.value.scenes.evergreen.undoRemove)
}

function scaleTo100(): void {
  draft.evergreen = scaleEvergreenTo100(draft.evergreen)
  commitChange(copy.value.scenes.evergreen.undoScale)
}

const slices = computed(() => {
  if (totalPercent.value <= 0) return []
  const denom = Math.max(100, totalPercent.value)
  return entries.value.map(([id, entry], index) => ({
    id,
    width: `${((entry.sharePercent ?? 0) / denom) * 100}%`,
    color: overLimit.value ? "bg-destructive" : SLICE_COLORS[index % SLICE_COLORS.length]!,
  }))
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <p class="max-w-lg text-xs leading-relaxed text-muted-foreground">
        {{ copy.scenes.evergreen.description }}
      </p>
      <Button
        id="add-evergreen-button"
        type="button"
        size="sm"
        :disabled="!canAdd"
        @click="addEntry"
      >
        <PlusIcon data-icon="inline-start" />
        {{ copy.scenes.evergreen.add }}
      </Button>
    </div>

    <!-- Segmented share allocation bar -->
    <div v-if="entries.length > 0" class="flex flex-col gap-2 rounded-xl border border-border bg-card p-3.5">
      <div class="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span :class="cn('font-medium tabular-nums', overLimit ? 'text-destructive' : 'text-foreground')">
          {{ copy.scenes.evergreen.summary(totalPercent, remainingPercent) }}
        </span>
        <span v-if="remainingPercent > 0 && !overLimit" class="text-muted-foreground tabular-nums">
          {{ copy.scenes.evergreen.remainingLabel(remainingPercent) }}
        </span>
      </div>

      <div class="flex h-2.5 w-full overflow-hidden rounded-full bg-muted" aria-hidden="true">
        <div
          v-for="slice in slices"
          :key="slice.id"
          :class="cn('h-full transition-all duration-200 first:rounded-l-full last:rounded-r-full', slice.color)"
          :style="{ width: slice.width }"
        />
      </div>

      <div v-if="overLimit" class="flex flex-wrap items-center justify-between gap-2 pt-0.5 text-xs">
        <span class="flex items-center gap-1.5 text-destructive" role="alert">
          <TriangleAlertIcon class="size-3.5 shrink-0" />
          {{ copy.scenes.evergreen.exceeds(totalPercent) }}
        </span>
        <Button type="button" variant="outline" size="xs" @click="scaleTo100">
          {{ copy.scenes.evergreen.scaleTo100 }}
        </Button>
      </div>
    </div>

    <Alert v-if="totalPercent === 100 && hasScenes" variant="warning">
      <InfoIcon />
      <AlertDescription>{{ copy.scenes.evergreen.fullNotice }}</AlertDescription>
    </Alert>

    <Empty v-if="!entries.length" class="bg-card py-12">
      <EmptyHeader>
        <EmptyTitle class="text-sm">{{ copy.scenes.evergreen.emptyTitle }}</EmptyTitle>
        <EmptyDescription class="max-w-sm text-xs">
          {{ copy.scenes.evergreen.emptyDescription }}
        </EmptyDescription>
      </EmptyHeader>
      <EmptyContent v-if="canAdd">
        <Button type="button" variant="outline" size="sm" @click="addEntry">
          <PlusIcon data-icon="inline-start" />
          {{ copy.scenes.evergreen.add }}
        </Button>
      </EmptyContent>
    </Empty>

    <SettingsGroup v-else>
      <div class="hidden grid-cols-[minmax(0,1fr)_8.5rem_2rem] items-center gap-3 px-4 py-2 text-xs text-muted-foreground sm:grid">
        <span>{{ copy.scenes.evergreen.playlistHeader }}</span>
        <span class="text-right">{{ copy.scenes.evergreen.shareHeader }}</span>
        <span />
      </div>
      <div
        v-for="[id, entry] in entries"
        :key="id"
        class="grid grid-cols-[minmax(0,1fr)_7.5rem_auto] items-start gap-2.5 px-4 py-3 sm:grid-cols-[minmax(0,1fr)_8.5rem_2rem]"
      >
        <div class="flex min-w-0 flex-col gap-1">
          <PlaylistCombobox
            :id="`evergreen-playlist-${id}`"
            :model-value="entry.playlist"
            :playlists="selectablePlaylists(entry.playlist)"
            :placeholder="copy.scenes.playlistPlaceholder"
            :search-placeholder="copy.scenes.searchPlaylist"
            :empty-label="copy.scenes.noPlaylistMatch"
            :label="entry.playlist || copy.scenes.evergreen.add"
            :invalid="rowPlaylistStatus(entry.playlist) !== 'bound' || duplicates.has(entry.playlist)"
            @update:model-value="updatePlaylist(id, $event)"
          />
          <p v-if="duplicates.has(entry.playlist)" class="text-[11px] text-destructive">
            {{ copy.scenes.evergreen.duplicatePlaylist }}
          </p>
          <p v-else-if="rowPlaylistStatus(entry.playlist) === 'unbound'" class="text-[11px] text-warning">
            {{ copy.scenes.evergreen.bindingRequired }}
          </p>
          <p v-else-if="rowPlaylistStatus(entry.playlist) === 'unavailable'" class="text-[11px] text-warning">
            {{ copy.scenes.evergreen.unavailablePlaylist }}
          </p>
        </div>

        <div class="flex flex-col gap-1">
          <InputGroup class="h-8">
            <InputGroupInput
              :id="`evergreen-share-${id}`"
              type="number"
              min="1"
              max="100"
              step="1"
              inputmode="numeric"
              class="no-spinner text-right text-sm tabular-nums"
              :model-value="entry.sharePercent ?? ''"
              :aria-label="`${entry.playlist || copy.scenes.evergreen.add}: ${copy.scenes.evergreen.shareHeader}`"
              :aria-invalid="!isValidSharePercent(entry.sharePercent) || overLimit || undefined"
              @update:model-value="updateShare(id, $event)"
              @blur="commitShare"
              @keydown.enter.prevent="commitShare"
            />
            <InputGroupAddon align="inline-end" class="text-xs text-muted-foreground">%</InputGroupAddon>
          </InputGroup>
          <p v-if="!isValidSharePercent(entry.sharePercent)" class="text-right text-[11px] text-destructive">
            {{ copy.scenes.evergreen.invalidShare }}
          </p>
        </div>

        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          class="text-muted-foreground hover:text-destructive"
          :aria-label="`${copy.common.remove}: ${entry.playlist || copy.scenes.evergreen.add}`"
          :title="copy.common.remove"
          @click="removeEntry(id)"
        >
          <Trash2Icon />
        </Button>
      </div>
    </SettingsGroup>
  </div>
</template>
