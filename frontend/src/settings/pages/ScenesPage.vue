<script setup lang="ts">
import { InfoIcon } from "@lucide/vue"
import { computed } from "vue"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useSettingsContext } from "../store/useSettingsStore"
import type { ScenesTab } from "../store/useSettingsStore"
import ContextualScenesPanel from "./scenes/ContextualScenesPanel.vue"
import EvergreenPanel from "./scenes/EvergreenPanel.vue"

const { draft, copy, scenesTab } = useSettingsContext()

const sceneCount = computed(() => Object.keys(draft.scenes).length)
const evergreenCount = computed(() => Object.keys(draft.evergreen).length)
const hasNoTargets = computed(() => sceneCount.value === 0 && evergreenCount.value === 0)

function setTab(value: string | number): void {
  if (value === "contextual" || value === "evergreen") {
    scenesTab.value = value as ScenesTab
  }
}
</script>

<template>
  <div class="flex flex-col gap-5">
    <Alert v-if="hasNoTargets">
      <InfoIcon />
      <AlertDescription class="text-xs text-muted-foreground">
        {{ copy.scenes.emptyBanner }}
      </AlertDescription>
    </Alert>

    <Tabs :model-value="scenesTab" class="gap-4" @update:model-value="setTab">
      <TabsList>
        <TabsTrigger value="contextual">
          {{ copy.scenes.tabs.contextual }} ({{ sceneCount }})
        </TabsTrigger>
        <TabsTrigger value="evergreen">
          {{ copy.scenes.tabs.evergreen }} ({{ evergreenCount }})
        </TabsTrigger>
      </TabsList>
      <TabsContent value="contextual">
        <ContextualScenesPanel />
      </TabsContent>
      <TabsContent value="evergreen">
        <EvergreenPanel />
      </TabsContent>
    </Tabs>
  </div>
</template>
