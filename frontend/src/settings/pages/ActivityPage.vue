<script setup lang="ts">
import { ChevronRightIcon, PlusIcon, TriangleAlertIcon } from "@lucide/vue"
import { computed, ref } from "vue"
import { toast } from "vue-sonner"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import { cn } from "@/lib/utils"
import SettingsGroup from "../components/SettingsGroup.vue"
import { formatList } from "../copy"
import {
  ACTIVITY_RULE_PACKS,
  activityConflicts,
  countMissingPackRules,
  importActivityRulePack,
  normalizeProcess,
  normalizeTitle,
} from "../model"
import type { ActivityField, ActivityRulePack } from "../model"
import { useSettingsContext } from "../store/useSettingsStore"
import ActivityRuleInput from "./activity/ActivityRuleInput.vue"

const { draft, locale, copy, commitChange } = useSettingsContext()

const packsOpen = ref(false)
const helpOpen = ref(false)
const conflicts = computed(() => activityConflicts(draft))

function updateField(field: ActivityField, values: string[]): void {
  draft.activity = { ...draft.activity, [field]: values }
  commitChange(copy.value.activity.undoUpdate)
}

function importPack(pack: ActivityRulePack, target: "work" | "leisure"): void {
  const result = importActivityRulePack(draft.activity, pack, target)
  if (result.added > 0) {
    draft.activity = result.activity
    commitChange(copy.value.activity.undoUpdate)
  }
  toast(copy.value.activity.imported(result.added, result.skipped))
}

function isPackComplete(pack: ActivityRulePack): boolean {
  return countMissingPackRules(draft.activity, pack) === 0
}
</script>

<template>
  <div class="flex flex-col gap-5">
    <Alert v-if="conflicts.length > 0" variant="destructive">
      <TriangleAlertIcon />
      <AlertTitle>{{ copy.activity.conflictTitle }}</AlertTitle>
      <AlertDescription>
        {{ copy.activity.conflictDescription(formatList(conflicts, locale)) }}
      </AlertDescription>
    </Alert>

    <div class="grid gap-5 lg:grid-cols-2">
      <SettingsGroup :title="copy.activity.workTitle">
        <ActivityRuleInput
          id="work-processes"
          :label="copy.activity.processLabel"
          :values="draft.activity.work_processes"
          :other-values="draft.activity.leisure_processes"
          :normalize="normalizeProcess"
          :placeholder="copy.activity.workProcessPlaceholder"
          :add-label="copy.activity.add"
          :remove-label="copy.common.remove"
          :clear-label="copy.common.clear"
          :duplicate-hint="copy.activity.duplicateHint"
          :conflict-hint="copy.activity.conflictHint"
          @change="updateField('work_processes', $event)"
        />
        <ActivityRuleInput
          id="work-title-keywords"
          :label="copy.activity.keywordLabel"
          :values="draft.activity.work_title_keywords"
          :other-values="draft.activity.leisure_title_keywords"
          :normalize="normalizeTitle"
          :placeholder="copy.activity.workKeywordPlaceholder"
          :add-label="copy.activity.add"
          :remove-label="copy.common.remove"
          :clear-label="copy.common.clear"
          :duplicate-hint="copy.activity.duplicateHint"
          :conflict-hint="copy.activity.conflictHint"
          @change="updateField('work_title_keywords', $event)"
        />
      </SettingsGroup>

      <SettingsGroup :title="copy.activity.leisureTitle">
        <ActivityRuleInput
          id="leisure-processes"
          :label="copy.activity.processLabel"
          :values="draft.activity.leisure_processes"
          :other-values="draft.activity.work_processes"
          :normalize="normalizeProcess"
          :placeholder="copy.activity.leisureProcessPlaceholder"
          :add-label="copy.activity.add"
          :remove-label="copy.common.remove"
          :clear-label="copy.common.clear"
          :duplicate-hint="copy.activity.duplicateHint"
          :conflict-hint="copy.activity.conflictHint"
          @change="updateField('leisure_processes', $event)"
        />
        <ActivityRuleInput
          id="leisure-title-keywords"
          :label="copy.activity.keywordLabel"
          :values="draft.activity.leisure_title_keywords"
          :other-values="draft.activity.work_title_keywords"
          :normalize="normalizeTitle"
          :placeholder="copy.activity.leisureKeywordPlaceholder"
          :add-label="copy.activity.add"
          :remove-label="copy.common.remove"
          :clear-label="copy.common.clear"
          :duplicate-hint="copy.activity.duplicateHint"
          :conflict-hint="copy.activity.conflictHint"
          @change="updateField('leisure_title_keywords', $event)"
        />
      </SettingsGroup>
    </div>

    <SettingsGroup>
      <Collapsible v-model:open="packsOpen">
        <CollapsibleTrigger as-child>
          <button
            type="button"
            class="flex w-full items-center justify-between gap-2 px-4 py-3 text-left text-sm font-medium transition-colors outline-none hover:bg-muted/40 focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
          >
            <span>{{ copy.activity.importTitle }}</span>
            <ChevronRightIcon :class="cn('size-4 text-muted-foreground transition-transform duration-150', packsOpen && 'rotate-90')" />
          </button>
        </CollapsibleTrigger>
        <CollapsibleContent class="divide-y divide-border border-t border-border">
          <div
            v-for="pack in ACTIVITY_RULE_PACKS"
            :key="pack.id"
            class="flex flex-col gap-2.5 px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-4"
          >
            <div class="flex min-w-0 flex-col gap-0.5">
              <p class="text-sm font-medium">{{ copy.activity.packLabels[pack.id] }}</p>
              <p class="text-xs leading-relaxed text-muted-foreground">
                {{ formatList(pack.apps.map((app) => (locale === 'en' ? app.nameEn ?? app.name : app.name)), locale) }}
              </p>
            </div>
            <div class="flex shrink-0 items-center gap-1.5">
              <template v-if="isPackComplete(pack)">
                <span class="px-2 text-xs text-muted-foreground">{{ copy.activity.alreadyImported }}</span>
              </template>
              <template v-else>
                <Button type="button" variant="outline" size="xs" @click="importPack(pack, 'work')">
                  <PlusIcon data-icon="inline-start" />
                  {{ copy.activity.importWork }}
                </Button>
                <Button type="button" variant="outline" size="xs" @click="importPack(pack, 'leisure')">
                  <PlusIcon data-icon="inline-start" />
                  {{ copy.activity.importLeisure }}
                </Button>
              </template>
            </div>
          </div>
        </CollapsibleContent>
      </Collapsible>

      <Collapsible v-model:open="helpOpen">
        <CollapsibleTrigger as-child>
          <button
            type="button"
            class="flex w-full items-center justify-between gap-2 px-4 py-3 text-left text-xs font-medium text-muted-foreground transition-colors outline-none hover:bg-muted/40 hover:text-foreground focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
          >
            <span>{{ copy.activity.rulesHelpTitle }}</span>
            <ChevronRightIcon :class="cn('size-3.5 transition-transform duration-150', helpOpen && 'rotate-90')" />
          </button>
        </CollapsibleTrigger>
        <CollapsibleContent class="border-t border-border bg-muted/25 px-4 py-3.5">
          <div class="flex flex-col gap-1.5 text-xs leading-relaxed text-muted-foreground">
            <p>{{ copy.activity.recognitionHelp }}</p>
            <p>{{ copy.activity.matchingHelp }}</p>
          </div>
        </CollapsibleContent>
      </Collapsible>
    </SettingsGroup>
  </div>
</template>
