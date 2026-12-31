<script setup lang="ts">
import { CheckIcon, ChevronDownIcon } from "@lucide/vue"

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from "@/components/ui/input-group"
import { parseNumberInput } from "../model"

export interface NumberSuggestion {
  value: number
  label: string
}

defineProps<{
  id: string
  modelValue: number | null
  unit: string
  label: string
  suggestionsLabel: string
  suggestions: ReadonlyArray<NumberSuggestion>
  invalid?: boolean
}>()

const emit = defineEmits<{
  "update:modelValue": [value: number | null]
  commit: []
}>()

function onInput(value: string | number): void {
  emit("update:modelValue", parseNumberInput(value))
}

function selectSuggestion(value: number): void {
  emit("update:modelValue", value)
  emit("commit")
}
</script>

<template>
  <InputGroup class="h-8 w-36">
    <InputGroupInput
      :id="id"
      type="number"
      min="0"
      step="1"
      class="no-spinner text-right text-sm tabular-nums"
      :aria-label="label"
      :model-value="modelValue ?? ''"
      :aria-invalid="invalid || undefined"
      @update:model-value="onInput"
      @blur="emit('commit')"
      @keydown.enter.prevent="emit('commit')"
    />
    <InputGroupAddon align="inline-end" class="gap-1 pr-1 text-xs text-muted-foreground">
      <span>{{ unit }}</span>
      <DropdownMenu>
        <DropdownMenuTrigger as-child>
          <InputGroupButton
            size="icon-xs"
            :aria-label="suggestionsLabel"
            :title="suggestionsLabel"
          >
            <ChevronDownIcon class="size-3.5" />
          </InputGroupButton>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" class="min-w-36">
          <DropdownMenuItem
            v-for="item in suggestions"
            :key="item.value"
            @select="selectSuggestion(item.value)"
          >
            <span class="min-w-0 flex-1 tabular-nums">{{ item.label }}</span>
            <CheckIcon v-if="modelValue === item.value" class="ml-auto size-3.5 text-primary" />
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </InputGroupAddon>
  </InputGroup>
</template>
