<script setup lang="ts">
import {
  CheckCircle2Icon,
  CheckIcon,
  FolderOpenIcon,
  RefreshCwIcon,
  SearchIcon,
  TriangleAlertIcon,
} from "@lucide/vue"
import { computed } from "vue"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { cn } from "@/lib/utils"
import SettingsGroup from "../components/SettingsGroup.vue"
import { useSettingsContext } from "../store/useSettingsStore"

const {
  draft,
  wallpaperPathInput,
  copy,
  scanStatus,
  scanAction,
  scanDetail,
  lastScanFeedback,
  scanStale,
  playlists,
  usablePlaylists,
  hasNativeBridge,
  rescan,
  detectWallpaperEnginePath,
  chooseWallpaperEngine,
} = useSettingsContext()

const summaryText = computed(() =>
  copy.value.wallpaper.foundSummary(usablePlaylists.value.length, playlists.value.length),
)
</script>

<template>
  <div class="flex flex-col gap-6">
    <SettingsGroup :title="copy.wallpaper.executableGroup">
      <div class="flex flex-col gap-2 px-4 py-4">
        <label for="wallpaper-engine-path" class="text-sm font-medium">
          {{ copy.wallpaper.pathLabel }}
        </label>
        <Input
          id="wallpaper-engine-path"
          v-model="wallpaperPathInput"
          class="h-9 text-sm"
          :title="wallpaperPathInput || undefined"
          :placeholder="copy.wallpaper.pathPlaceholder"
          @keydown.enter.prevent="rescan(undefined, { source: 'validate' })"
        />
      </div>

      <div class="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
        <p v-if="scanStale && scanStatus !== 'error'" class="text-xs text-warning" role="status">
          {{ copy.wallpaper.staleHint }}
        </p>
        <p
          v-else-if="lastScanFeedback && scanStatus !== 'error'"
          class="flex items-center gap-1.5 text-xs text-foreground"
          role="status"
        >
          <CheckCircle2Icon class="size-3.5 shrink-0 text-success" />
          <span>{{ copy.wallpaper.verifiedStatus(lastScanFeedback) }}</span>
        </p>
        <span v-else />

        <div class="flex shrink-0 flex-wrap items-center gap-2">
          <Button
            v-if="hasNativeBridge"
            type="button"
            variant="outline"
            size="sm"
            :disabled="scanStatus === 'loading'"
            @click="chooseWallpaperEngine"
          >
            <FolderOpenIcon data-icon="inline-start" />
            {{ copy.wallpaper.chooseFile }}
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            :disabled="scanStatus === 'loading'"
            @click="detectWallpaperEnginePath()"
          >
            <Spinner v-if="scanAction === 'detect'" data-icon="inline-start" />
            <SearchIcon v-else data-icon="inline-start" />
            {{ copy.wallpaper.detect }}
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            :disabled="!wallpaperPathInput.trim() || scanStatus === 'loading'"
            @click="rescan(undefined, { source: 'validate' })"
          >
            <Spinner v-if="scanAction === 'validate'" data-icon="inline-start" />
            <CheckIcon v-else data-icon="inline-start" />
            {{ copy.wallpaper.validate }}
          </Button>
        </div>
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
          @click="rescan(draft.wallpaper_engine_path, { source: 'refresh' })"
        >
          <RefreshCwIcon :class="cn(scanAction === 'refresh' && 'animate-spin')" />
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
