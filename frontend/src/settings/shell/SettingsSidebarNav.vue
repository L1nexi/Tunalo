<script setup lang="ts">
import {
  AppWindowIcon,
  CloudSunIcon,
  LayersIcon,
  MonitorIcon,
  SettingsIcon,
  SlidersHorizontalIcon,
} from "@lucide/vue"
import { computed } from "vue"
import type { Component } from "vue"

import { cn } from "@/lib/utils"
import type { SettingsPageId } from "../store/useSettingsStore"
import { useSettingsContext } from "../store/useSettingsStore"

const emit = defineEmits<{ selected: [] }>()
const { copy, activePage, pageAttention } = useSettingsContext()

interface NavItem {
  id: SettingsPageId
  label: string
  icon: Component
  onboardingTarget?: string
}

const groups = computed<Array<{ id: string; title: string; items: NavItem[] }>>(() => [
  {
    id: "app",
    title: copy.value.nav.groups.app,
    items: [{ id: "general", label: copy.value.nav.general, icon: SettingsIcon }],
  },
  {
    id: "connection",
    title: copy.value.nav.groups.connection,
    items: [
      { id: "wallpaper", label: copy.value.nav.wallpaper, icon: MonitorIcon },
      { id: "weather", label: copy.value.nav.weather, icon: CloudSunIcon, onboardingTarget: "weather" },
    ],
  },
  {
    id: "scheduling",
    title: copy.value.nav.groups.scheduling,
    items: [
      { id: "scenes", label: copy.value.nav.scenes, icon: LayersIcon, onboardingTarget: "scenes" },
      { id: "scheduling", label: copy.value.nav.scheduling, icon: SlidersHorizontalIcon, onboardingTarget: "scheduling" },
      { id: "activity", label: copy.value.nav.activity, icon: AppWindowIcon },
    ],
  },
])

function selectPage(id: SettingsPageId): void {
  activePage.value = id
  emit("selected")
}
</script>

<template>
  <nav class="flex flex-col gap-4" :aria-label="copy.appName">
    <div v-for="group in groups" :key="group.id" class="flex flex-col gap-0.5">
      <p class="px-2.5 pb-1 text-[11px] font-medium tracking-wide text-muted-foreground/80">
        {{ group.title }}
      </p>
      <button
        v-for="item in group.items"
        :key="item.id"
        type="button"
        :data-onboarding-target="item.onboardingTarget"
        :aria-current="activePage === item.id ? 'page' : undefined"
        :class="cn(
          'flex h-8 w-full items-center gap-2.5 rounded-md px-2.5 text-left text-[13px] font-medium transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring',
          activePage === item.id
            ? 'bg-sidebar-accent text-sidebar-accent-foreground'
            : 'text-sidebar-foreground/78 hover:bg-sidebar-accent/60 hover:text-sidebar-foreground',
        )"
        @click="selectPage(item.id)"
      >
        <component
          :is="item.icon"
          :class="cn('size-4 shrink-0', activePage === item.id ? 'text-primary' : 'text-muted-foreground')"
        />
        <span class="min-w-0 flex-1 truncate">{{ item.label }}</span>
        <span
          v-if="pageAttention[item.id]"
          class="size-1.5 shrink-0 rounded-full bg-warning"
          aria-hidden="true"
        />
      </button>
    </div>
  </nav>
</template>
