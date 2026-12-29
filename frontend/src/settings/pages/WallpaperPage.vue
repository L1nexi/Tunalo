<script setup lang="ts">
import { FolderOpenIcon, RefreshCwIcon, TriangleAlertIcon } from "@lucide/vue"
import { computed } from "vue"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from "@/components/ui/input-group"
import { Spinner } from "@/components/ui/spinner"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { cn } from "@/lib/utils"
import SettingsGroup from "../components/SettingsGroup.vue"
import { useSettingsContext } from "../store/useSettingsStore"

const {
  wallpaperPathInput,
  copy,
  scanStatus,
  scanDetail,
  scanStale,
  playlists,
  usablePlaylists,
  hasNativeBridge,
  rescan,
  chooseWallpaperEngine,
} = useSettingsContext()

const summaryText = computed(() =>
  copy.value.wallpaper.foundSummary(usablePlaylists.value.length, playlists.value.length),
)
</script>

<template>
  <div class="flex flex-col gap-6">
    <SettingsGroup :title="copy.wallpaper.executableGroup">
      <div class="flex flex-col gap-2.5 px-4 py-4">
        <label for="wallpaper-engine-path" class="text-sm font-medium">
          {{ copy.wallpaper.pathLabel }}
        </label>
        <div class="flex flex-wrap items-center gap-2 sm:flex-nowrap">
          <InputGroup class="min-w-0 flex-1">
            <InputGroupInput
              id="wallpaper-engine-path"
              v-model="wallpaperPathInput"
              :title="wallpaperPathInput || undefined"
              :placeholder="copy.wallpaper.pathPlaceholder"
              @keydown.enter="rescan()"
            />
            <InputGroupAddon v-if="hasNativeBridge" align="inline-end">
              <InputGroupButton
                :aria-label="copy.wallpaper.chooseFile"
                @click="chooseWallpaperEngine"
              >
                <FolderOpenIcon />
                <span>{{ copy.wallpaper.chooseFile }}</span>
              </InputGroupButton>
            </InputGroupAddon>
          </InputGroup>
          <Button
            variant="outline"
            class="shrink-0"
            :disabled="scanStatus === 'loading'"
            @click="rescan()"
          >
            <Spinner v-if="scanStatus === 'loading'" data-icon="inline-start" />
            <RefreshCwIcon v-else data-icon="inline-start" />
            {{
              scanStatus === "loading"
                ? copy.wallpaper.scanning
                : wallpaperPathInput.trim()
                  ? copy.wallpaper.scan
                  : copy.wallpaper.detect
            }}
          </Button>
        </div>
        <p v-if="scanStale" class="text-xs text-warning" role="status">
          {{ copy.wallpaper.staleHint }}
        </p>
        <p v-else class="text-xs text-muted-foreground">
          {{ copy.wallpaper.pathDescription }}
        </p>
      </div>
    </SettingsGroup>

    <Alert v-if="scanStatus === 'error'" variant="destructive">
      <TriangleAlertIcon />
      <AlertDescription>{{ scanDetail }}</AlertDescription>
    </Alert>

    <SettingsGroup
      v-if="scanStatus === 'success' || scanStatus === 'empty' || playlists.length > 0"
      :title="copy.wallpaper.playlistsGroup"
      :description="playlists.length > 0 ? summaryText : undefined"
    >
      <template #action>
        <Button
          type="button"
          variant="ghost"
          size="icon-xs"
          :disabled="scanStatus === 'loading'"
          :aria-label="copy.wallpaper.refreshAria"
          :title="copy.wallpaper.refreshAria"
          @click="rescan()"
        >
          <RefreshCwIcon :class="cn(scanStatus === 'loading' && 'animate-spin')" />
        </Button>
      </template>

      <Empty v-if="playlists.length === 0" class="rounded-none border-0 py-10">
        <EmptyHeader>
          <EmptyTitle class="text-sm">{{ copy.wallpaper.emptyTitle }}</EmptyTitle>
          <EmptyDescription class="text-xs">{{ copy.wallpaper.emptyDescription }}</EmptyDescription>
        </EmptyHeader>
      </Empty>

      <template v-else>
        <Table class="table-fixed">
          <TableCaption class="sr-only">{{ copy.wallpaper.playlistsGroup }}</TableCaption>
          <TableHeader>
            <TableRow class="hover:bg-transparent">
              <TableHead class="h-9 px-4 text-xs">{{ copy.wallpaper.playlistColumn }}</TableHead>
              <TableHead class="h-9 w-28 px-4 text-right text-xs">{{ copy.wallpaper.countColumn }}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow v-for="playlist in playlists" :key="playlist.name" class="hover:bg-muted/40">
              <TableCell
                :class="cn(
                  'min-w-0 px-4 py-2.5 text-sm',
                  playlist.item_count > 0 ? 'font-medium text-foreground' : 'text-muted-foreground',
                )"
              >
                <span class="block truncate" :title="playlist.name">{{ playlist.name }}</span>
              </TableCell>
              <TableCell
                :class="cn(
                  'px-4 py-2.5 text-right text-sm tabular-nums',
                  playlist.item_count > 0 ? 'text-foreground' : 'text-muted-foreground',
                )"
              >
                {{
                  playlist.item_count > 0
                    ? copy.wallpaper.itemCount(playlist.item_count)
                    : copy.wallpaper.emptyItem
                }}
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>
        <p class="px-4 py-2.5 text-xs text-muted-foreground">{{ copy.wallpaper.englishHint }}</p>
      </template>
    </SettingsGroup>
  </div>
</template>
