<script setup lang="ts">
import {
  CheckIcon,
  MenuIcon,
  Redo2Icon,
  TriangleAlertIcon,
  Undo2Icon,
} from "@lucide/vue"
import { computed, ref } from "vue"

import type { Locale, Profile } from "@/api/profile"
import TunaloMark from "@/components/TunaloMark.vue"
import { Alert, AlertDescription } from "@/components/ui/alert"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Spinner } from "@/components/ui/spinner"
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"
import ActivityPage from "../pages/ActivityPage.vue"
import GeneralPage from "../pages/GeneralPage.vue"
import ScenesPage from "../pages/ScenesPage.vue"
import SchedulingPage from "../pages/SchedulingPage.vue"
import WallpaperPage from "../pages/WallpaperPage.vue"
import WeatherPage from "../pages/WeatherPage.vue"
import { provideSettingsStore, useSettingsStore } from "../store/useSettingsStore"
import OnboardingSpotlight from "./OnboardingSpotlight.vue"
import SettingsSidebarNav from "./SettingsSidebarNav.vue"

const props = defineProps<{
  initialProfile: Profile
  initialLocale: Locale
  initialOnboarding: boolean
}>()

const store = useSettingsStore(props.initialProfile, props.initialLocale, props.initialOnboarding)
provideSettingsStore(store)

const {
  copy,
  activePage,
  saveStatus,
  canUndo,
  canRedo,
  undoAction,
  redoAction,
  lastErrorMessage,
  closeDialogOpen,
  closeWindowNow,
  onboardingActive,
} = store

const drawerOpen = ref(false)

const pageMeta = computed(() => {
  switch (activePage.value) {
    case "general":
      return { title: copy.value.general.title, description: copy.value.general.description, component: GeneralPage }
    case "wallpaper":
      return { title: copy.value.wallpaper.title, description: copy.value.wallpaper.description, component: WallpaperPage }
    case "weather":
      return { title: copy.value.weather.title, description: copy.value.weather.description, component: WeatherPage }
    case "scenes":
      return { title: copy.value.scenes.title, description: copy.value.scenes.description, component: ScenesPage }
    case "scheduling":
      return { title: copy.value.scheduling.title, description: copy.value.scheduling.description, component: SchedulingPage }
    case "activity":
      return { title: copy.value.activity.title, description: copy.value.activity.description, component: ActivityPage }
  }
})
</script>

<template>
  <div class="flex h-[100dvh] w-full flex-col overflow-hidden bg-background text-foreground md:flex-row">
    <!-- Narrow viewport top bar -->
    <header class="flex h-13 shrink-0 items-center justify-between gap-3 border-b border-sidebar-border bg-sidebar px-3 md:hidden">
      <div class="flex min-w-0 items-center gap-2">
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          :aria-label="copy.nav.openMenu"
          @click="drawerOpen = true"
        >
          <MenuIcon />
        </Button>
        <span class="truncate text-sm font-semibold">{{ pageMeta.title }}</span>
      </div>
      <div class="flex shrink-0 items-center gap-1.5 text-xs text-muted-foreground" role="status">
        <Spinner v-if="saveStatus === 'saving'" class="size-3.5" />
        <CheckIcon v-else class="size-3.5" />
        <span>{{ saveStatus === 'saving' ? copy.status.saving : copy.status.saved }}</span>
      </div>
    </header>

    <!-- Desktop sidebar (sibling of main, never nested inside main) -->
    <aside class="hidden w-60 shrink-0 flex-col border-r border-sidebar-border bg-sidebar px-3 py-4 text-sidebar-foreground md:flex">
      <div class="flex items-center gap-2.5 px-2 pb-4">
        <TunaloMark class="size-6 shrink-0 text-primary" />
        <span class="text-[15px] font-semibold tracking-tight">{{ copy.appName }}</span>
      </div>

      <div class="min-h-0 flex-1 overflow-y-auto pr-0.5">
        <SettingsSidebarNav />
      </div>

      <div class="mt-3 flex items-center justify-between gap-2 border-t border-sidebar-border pt-3 px-1">
        <div class="flex items-center gap-1.5 text-xs text-muted-foreground" role="status">
          <Spinner v-if="saveStatus === 'saving'" class="size-3.5" />
          <CheckIcon v-else class="size-3.5 text-muted-foreground" />
          <span>{{ saveStatus === 'saving' ? copy.status.saving : copy.status.saved }}</span>
        </div>
        <TooltipProvider>
          <div class="flex items-center gap-0.5">
            <Tooltip>
              <TooltipTrigger as-child>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-xs"
                  :disabled="!canUndo"
                  :aria-label="copy.status.undo"
                  @click="undoAction"
                >
                  <Undo2Icon />
                </Button>
              </TooltipTrigger>
              <TooltipContent side="top">{{ copy.status.undo }} (Ctrl+Z)</TooltipContent>
            </Tooltip>
            <Tooltip>
              <TooltipTrigger as-child>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-xs"
                  :disabled="!canRedo"
                  :aria-label="copy.status.redo"
                  @click="redoAction"
                >
                  <Redo2Icon />
                </Button>
              </TooltipTrigger>
              <TooltipContent side="top">{{ copy.status.redo }} (Ctrl+Shift+Z)</TooltipContent>
            </Tooltip>
          </div>
        </TooltipProvider>
      </div>
    </aside>

    <!-- Mobile navigation drawer -->
    <Sheet v-model:open="drawerOpen">
      <SheetContent side="left" :close-label="copy.nav.closeMenu" class="w-64 bg-sidebar p-4 text-sidebar-foreground">
        <SheetHeader class="mb-4 flex-row items-center gap-2.5 p-0">
          <TunaloMark class="size-6 shrink-0 text-primary" />
          <SheetTitle class="text-[15px] font-semibold">{{ copy.appName }}</SheetTitle>
          <SheetDescription class="sr-only">{{ pageMeta.description }}</SheetDescription>
        </SheetHeader>
        <SettingsSidebarNav @selected="drawerOpen = false" />
        <div class="mt-auto flex items-center gap-1 border-t border-sidebar-border pt-3">
          <Button
            type="button"
            variant="ghost"
            size="xs"
            :disabled="!canUndo"
            @click="undoAction"
          >
            <Undo2Icon data-icon="inline-start" />
            {{ copy.status.undo }}
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="xs"
            :disabled="!canRedo"
            @click="redoAction"
          >
            <Redo2Icon data-icon="inline-start" />
            {{ copy.status.redo }}
          </Button>
        </div>
      </SheetContent>
    </Sheet>

    <!-- Main centered settings pane -->
    <main class="min-w-0 flex-1 overflow-y-auto">
      <div class="mx-auto flex w-full max-w-[46rem] flex-col gap-6 px-5 py-7 sm:px-8 sm:py-9">
        <header class="flex flex-col gap-1">
          <h1
            id="settings-page-heading"
            tabindex="-1"
            class="text-xl leading-7 font-semibold tracking-tight outline-none"
          >
            {{ pageMeta.title }}
          </h1>
          <p class="text-[13px] leading-relaxed text-muted-foreground">{{ pageMeta.description }}</p>
        </header>

        <Alert v-if="lastErrorMessage" variant="destructive">
          <TriangleAlertIcon />
          <AlertDescription>{{ lastErrorMessage }}</AlertDescription>
        </Alert>

        <component :is="pageMeta.component" />
      </div>
    </main>

    <OnboardingSpotlight v-if="onboardingActive" />

    <AlertDialog v-model:open="closeDialogOpen">
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{{ copy.common.discardTitle }}</AlertDialogTitle>
          <AlertDialogDescription>{{ copy.common.discardDescription }}</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>{{ copy.common.keepEditing }}</AlertDialogCancel>
          <AlertDialogAction
            class="bg-destructive text-destructive-foreground hover:bg-destructive/90"
            @click="closeWindowNow"
          >
            {{ copy.common.discardChanges }}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  </div>
</template>
