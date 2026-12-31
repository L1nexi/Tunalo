<script setup lang="ts">
import {
  CheckIcon,
  PencilIcon,
  PlusIcon,
  SearchIcon,
  Trash2Icon,
  TriangleAlertIcon,
} from "@lucide/vue"
import { computed, nextTick, ref } from "vue"
import { toast } from "vue-sonner"

import type { SceneProfile } from "@/api/profile"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { cn } from "@/lib/utils"
import PlaylistCombobox from "../../components/PlaylistCombobox.vue"
import SettingsGroup from "../../components/SettingsGroup.vue"
import { formatSituationSummary } from "../../copy"
import {
  copyScene,
  listSituationCues,
  playlistBindingStatus,
  PRESET_GROUPS,
  SCENE_PRESETS,
  situationKey,
} from "../../model"
import type { ScenePreset, ScenePresetGroup } from "../../model"
import { useSettingsContext } from "../../store/useSettingsStore"
import SceneInlineEditor from "./SceneInlineEditor.vue"

const {
  draft,
  locale,
  copy,
  usablePlaylists,
  availablePlaylistNames,
  activePage,
  commitChange,
} = useSettingsContext()

const search = ref("")
const filterMode = ref<"all" | "unbound">("all")
const editingId = ref<string | null>(null)
const creatingCustom = ref(false)
const menuOpen = ref(false)
let ctrlPressedForSelect = false

const entries = computed(() => Object.entries(draft.scenes))
const existingKeys = computed(() => new Set(entries.value.map(([, scene]) => situationKey(scene.situation))))

const unboundCount = computed(
  () =>
    entries.value.filter(
      ([, scene]) => playlistBindingStatus(scene.playlist, availablePlaylistNames.value) !== "bound",
    ).length,
)

const visibleEntries = computed(() => {
  const query = search.value.trim().toLocaleLowerCase()
  return entries.value.filter(([, scene]) => {
    const status = playlistBindingStatus(scene.playlist, availablePlaylistNames.value)
    if (filterMode.value === "unbound" && status === "bound") return false
    if (!query) return true
    const haystack = `${scene.name} ${scene.playlist} ${formatSituationSummary(scene.situation, locale.value)}`
      .toLocaleLowerCase()
    return haystack.includes(query)
  })
})

function isPresetAdded(preset: ScenePreset): boolean {
  return existingKeys.value.has(situationKey(preset.situation))
}

function addSinglePreset(preset: ScenePreset, focusNewRow: boolean): void {
  if (isPresetAdded(preset)) return
  const id = crypto.randomUUID()
  const name = copy.value.scenes.presetNames[preset.id]
  draft.scenes = {
    ...draft.scenes,
    [id]: copyScene({ name, situation: preset.situation, playlist: "" }),
  }
  commitChange(copy.value.scenes.undoAdd(name))
  toast(copy.value.scenes.presetAdded(name))
  if (focusNewRow) {
    void nextTick(() => document.getElementById(`scene-playlist-${id}`)?.focus())
  }
}

function onPresetPointerDown(event: PointerEvent): void {
  ctrlPressedForSelect = event.ctrlKey || event.metaKey
}

function onSelectPreset(event: Event, preset: ScenePreset): void {
  const original = (event as CustomEvent<{ originalEvent?: MouseEvent | KeyboardEvent }>).detail?.originalEvent
  const keepOpen = Boolean(original?.ctrlKey || original?.metaKey || ctrlPressedForSelect)
  ctrlPressedForSelect = false
  if (keepOpen) {
    event.preventDefault()
  }
  addSinglePreset(preset, !keepOpen)
}

function addPresetGroup(group: ScenePresetGroup): void {
  const missing = SCENE_PRESETS[group].filter((preset) => !isPresetAdded(preset))
  if (!missing.length) return
  const additions = Object.fromEntries(
    missing.map((preset) => [
      crypto.randomUUID(),
      copyScene({
        name: copy.value.scenes.presetNames[preset.id],
        situation: preset.situation,
        playlist: "",
      }),
    ]),
  )
  draft.scenes = { ...draft.scenes, ...additions }
  commitChange(copy.value.scenes.presetGroupAdded(missing.length))
  toast(copy.value.scenes.presetGroupAdded(missing.length))
}

function openCustomCreator(): void {
  menuOpen.value = false
  editingId.value = null
  creatingCustom.value = true
}

function saveNewScene(scene: SceneProfile): void {
  const id = crypto.randomUUID()
  draft.scenes = { ...draft.scenes, [id]: scene }
  creatingCustom.value = false
  commitChange(copy.value.scenes.undoAdd(scene.name))
  void nextTick(() => document.getElementById(`scene-playlist-${id}`)?.focus())
}

function saveEditedScene(id: string, scene: SceneProfile): void {
  draft.scenes = { ...draft.scenes, [id]: scene }
  editingId.value = null
  commitChange(copy.value.scenes.undoEdit(scene.name))
}

function bindPlaylist(id: string, playlist: string): void {
  const current = draft.scenes[id]
  if (!current || current.playlist === playlist) return
  draft.scenes = { ...draft.scenes, [id]: { ...current, playlist } }
  commitChange(copy.value.scenes.undoBind(current.name))
}

function removeScene(id: string): void {
  const current = draft.scenes[id]
  if (!current) return
  const updated = { ...draft.scenes }
  delete updated[id]
  draft.scenes = updated
  if (editingId.value === id) editingId.value = null
  commitChange(copy.value.scenes.undoRemove(current.name))
}

function setFilter(value: unknown): void {
  if (value === "all" || value === "unbound") {
    filterMode.value = value
  }
}

function rowStatus(playlist: string): "bound" | "unbound" | "unavailable" {
  return playlistBindingStatus(playlist, availablePlaylistNames.value)
}

function cueBadges(scene: SceneProfile): string[] {
  return listSituationCues(scene.situation).map((cue) => copy.value.scenes.cueLabels[cue])
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <Alert v-if="!usablePlaylists.length" variant="warning">
      <TriangleAlertIcon />
      <AlertDescription class="flex flex-wrap items-center justify-between gap-2">
        <span>{{ copy.scenes.noPlaylistsWarning }}</span>
        <Button type="button" variant="outline" size="xs" @click="activePage = 'wallpaper'">
          {{ copy.scenes.openWallpaper }}
        </Button>
      </AlertDescription>
    </Alert>

    <div class="flex flex-wrap items-center gap-2">
      <InputGroup class="h-8 min-w-44 flex-1">
        <InputGroupAddon>
          <SearchIcon class="size-3.5 text-muted-foreground" />
        </InputGroupAddon>
        <InputGroupInput
          v-model="search"
          class="text-sm"
          :aria-label="copy.scenes.search"
          :placeholder="copy.scenes.search"
        />
      </InputGroup>

      <ToggleGroup
        v-if="entries.length > 0"
        type="single"
        size="sm"
        :spacing="1"
        class="rounded-md border border-border bg-muted p-0.5"
        :model-value="filterMode"
        :aria-label="copy.scenes.filterAll"
        @update:model-value="setFilter"
      >
        <ToggleGroupItem value="all" class="h-7 px-2.5 text-xs">
          {{ copy.scenes.filterAll }}
        </ToggleGroupItem>
        <ToggleGroupItem
          value="unbound"
          :class="cn('h-7 px-2.5 text-xs', unboundCount > 0 && 'text-warning')"
        >
          {{ copy.scenes.filterUnbound(unboundCount) }}
        </ToggleGroupItem>
      </ToggleGroup>

      <DropdownMenu v-model:open="menuOpen">
        <DropdownMenuTrigger as-child>
          <Button id="add-scene-button" size="sm" class="shrink-0">
            <PlusIcon data-icon="inline-start" />
            {{ copy.scenes.addScene }}
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" class="w-48">
          <DropdownMenuGroup>
            <DropdownMenuSub v-for="group in PRESET_GROUPS" :key="group">
              <DropdownMenuSubTrigger>
                <span>{{ copy.scenes.presetGroups[group] }}</span>
              </DropdownMenuSubTrigger>
              <DropdownMenuSubContent class="w-44">
                <DropdownMenuGroup>
                  <DropdownMenuItem
                    v-for="preset in SCENE_PRESETS[group]"
                    :key="preset.id"
                    :disabled="isPresetAdded(preset)"
                    @pointerdown="onPresetPointerDown"
                    @select="onSelectPreset($event, preset)"
                  >
                    <span class="min-w-0 flex-1 truncate">{{ copy.scenes.presetNames[preset.id] }}</span>
                    <CheckIcon v-if="isPresetAdded(preset)" class="size-3.5 text-primary" />
                  </DropdownMenuItem>
                </DropdownMenuGroup>
                <DropdownMenuSeparator />
                <DropdownMenuItem
                  :disabled="SCENE_PRESETS[group].every(isPresetAdded)"
                  @select="addPresetGroup(group)"
                >
                  <PlusIcon class="size-3.5" />
                  <span>{{ copy.scenes.addGroup }}</span>
                </DropdownMenuItem>
              </DropdownMenuSubContent>
            </DropdownMenuSub>
          </DropdownMenuGroup>
          <DropdownMenuSeparator />
          <DropdownMenuItem @select="openCustomCreator">
            <PlusIcon class="size-3.5" />
            <span>{{ copy.scenes.customScene }}</span>
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>

    <SettingsGroup v-if="creatingCustom">
      <SceneInlineEditor
        :scene="null"
        @save="saveNewScene"
        @cancel="creatingCustom = false"
      />
    </SettingsGroup>

    <Empty v-if="!entries.length && !creatingCustom" class="bg-card py-12">
      <EmptyHeader>
        <EmptyTitle class="text-sm">{{ copy.scenes.emptyTitle }}</EmptyTitle>
        <EmptyDescription class="max-w-sm text-xs">{{ copy.scenes.emptyDescription }}</EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Button type="button" variant="outline" size="sm" @click="openCustomCreator">
          <PlusIcon data-icon="inline-start" />
          {{ copy.scenes.customScene }}
        </Button>
      </EmptyContent>
    </Empty>

    <SettingsGroup v-else-if="visibleEntries.length > 0">
      <div
        v-for="[id, scene] in visibleEntries"
        :key="id"
        class="flex flex-col"
      >
        <SceneInlineEditor
          v-if="editingId === id"
          :scene="scene"
          @save="saveEditedScene(id, $event)"
          @cancel="editingId = null"
        />
        <div
          v-else
          class="flex flex-col gap-2.5 px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-4"
        >
          <div class="flex min-w-0 flex-1 flex-col gap-1">
            <p class="truncate text-sm font-medium" :title="scene.name">{{ scene.name }}</p>
            <div class="flex flex-wrap items-center gap-1">
              <Badge
                v-for="label in cueBadges(scene)"
                :key="label"
                variant="secondary"
                class="h-4.5 px-1.5 text-[11px] font-normal text-muted-foreground"
              >
                {{ label }}
              </Badge>
              <span
                v-if="rowStatus(scene.playlist) !== 'bound'"
                class="ml-1 text-[11px] text-warning"
              >
                {{
                  rowStatus(scene.playlist) === "unavailable"
                    ? copy.scenes.unavailableHint
                    : copy.scenes.unboundHint
                }}
              </span>
            </div>
          </div>

          <div class="flex shrink-0 items-center gap-1.5">
            <div class="w-44 sm:w-48">
              <PlaylistCombobox
                :id="`scene-playlist-${id}`"
                :model-value="scene.playlist"
                :playlists="usablePlaylists"
                :placeholder="copy.scenes.playlistPlaceholder"
                :search-placeholder="copy.scenes.searchPlaylist"
                :empty-label="copy.scenes.noPlaylistMatch"
                :label="scene.name"
                :invalid="rowStatus(scene.playlist) !== 'bound'"
                @update:model-value="bindPlaylist(id, $event)"
              />
            </div>
            <Button
              :id="`edit-scene-${id}`"
              type="button"
              variant="ghost"
              size="icon-sm"
              :aria-label="`${copy.common.edit}: ${scene.name}`"
              :title="copy.common.edit"
              @click="editingId = id; creatingCustom = false"
            >
              <PencilIcon />
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              class="text-muted-foreground hover:text-destructive"
              :aria-label="`${copy.common.remove}: ${scene.name}`"
              :title="copy.common.remove"
              @click="removeScene(id)"
            >
              <Trash2Icon />
            </Button>
          </div>
        </div>
      </div>
    </SettingsGroup>

    <Empty v-else-if="!creatingCustom" class="bg-card py-10">
      <EmptyHeader>
        <EmptyTitle class="text-sm">{{ copy.scenes.noMatch }}</EmptyTitle>
      </EmptyHeader>
      <EmptyContent>
        <Button type="button" variant="outline" size="xs" @click="search = ''; filterMode = 'all'">
          {{ copy.scenes.clearFilter }}
        </Button>
      </EmptyContent>
    </Empty>
  </div>
</template>
