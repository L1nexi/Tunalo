<script setup lang="ts">
import { CheckIcon, ChevronDownIcon } from "@lucide/vue"
import { computed, ref } from "vue"

import type { PlaylistScanResult } from "@/api/profile"
import { Button } from "@/components/ui/button"
import {
  Combobox,
  ComboboxAnchor,
  ComboboxEmpty,
  ComboboxGroup,
  ComboboxInput,
  ComboboxItem,
  ComboboxItemIndicator,
  ComboboxList,
  ComboboxTrigger,
  ComboboxViewport,
} from "@/components/ui/combobox"
import { cn } from "@/lib/utils"

const props = defineProps<{
  id?: string
  modelValue: string
  playlists: PlaylistScanResult["playlists"]
  placeholder: string
  searchPlaceholder: string
  emptyLabel: string
  label: string
  invalid?: boolean
  describedby?: string
}>()

const emit = defineEmits<{ "update:modelValue": [value: string] }>()
const open = ref(false)
const searchTerm = ref("")

const filteredPlaylists = computed(() => {
  const query = searchTerm.value.trim().toLocaleLowerCase()
  if (!query) return props.playlists
  return props.playlists.filter((item) => item.name.toLocaleLowerCase().includes(query))
})

function onSelect(value: unknown): void {
  if (typeof value === "string") {
    emit("update:modelValue", value)
    searchTerm.value = ""
    open.value = false
  }
}

function onSearchKeydown(event: KeyboardEvent): void {
  if (event.key !== "Tab" || !open.value) return
  const query = searchTerm.value.trim()
  const firstMatch = filteredPlaylists.value[0]
  if (query && firstMatch) {
    event.preventDefault()
    onSelect(firstMatch.name)
  }
}

function onOpenChange(nextOpen: boolean): void {
  open.value = nextOpen
  if (!nextOpen) searchTerm.value = ""
}
</script>

<template>
  <Combobox
    :model-value="modelValue"
    :open="open"
    :reset-search-term-on-blur="true"
    @update:open="onOpenChange"
    @update:model-value="onSelect"
  >
    <ComboboxAnchor as-child>
      <ComboboxTrigger as-child>
        <Button
          :id="id"
          variant="outline"
          size="sm"
          :class="cn(
            'w-full min-w-0 justify-between font-normal',
            !modelValue && 'text-muted-foreground',
            invalid && 'border-warning text-foreground aria-invalid:border-warning aria-invalid:ring-warning/25 dark:aria-invalid:border-warning dark:aria-invalid:ring-warning/30 focus-visible:border-warning focus-visible:ring-warning/30',
          )"
          :aria-label="label"
          :aria-invalid="invalid || undefined"
          :aria-describedby="describedby"
          :disabled="!playlists.length"
        >
          <span class="min-w-0 truncate" :title="modelValue || undefined">
            {{ modelValue || placeholder }}
          </span>
          <ChevronDownIcon data-icon="inline-end" class="text-muted-foreground" />
        </Button>
      </ComboboxTrigger>
    </ComboboxAnchor>
    <ComboboxList align="end" class="min-w-52">
      <ComboboxInput
        v-model="searchTerm"
        :placeholder="searchPlaceholder"
        :display-value="() => ''"
        @keydown="onSearchKeydown"
      />
      <ComboboxEmpty>{{ emptyLabel }}</ComboboxEmpty>
      <ComboboxViewport class="max-h-56 p-1">
        <ComboboxGroup>
          <ComboboxItem v-for="playlist in playlists" :key="playlist.name" :value="playlist.name">
            <span class="min-w-0 flex-1 truncate" :title="playlist.name">{{ playlist.name }}</span>
            <ComboboxItemIndicator class="ml-auto">
              <CheckIcon class="size-3.5 text-primary" />
            </ComboboxItemIndicator>
          </ComboboxItem>
        </ComboboxGroup>
      </ComboboxViewport>
    </ComboboxList>
  </Combobox>
</template>
