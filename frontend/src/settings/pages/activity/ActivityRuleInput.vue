<script setup lang="ts">
import { PlusIcon, XIcon } from "@lucide/vue"
import { nextTick, ref } from "vue"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from "@/components/ui/input-group"

const props = defineProps<{
  id: string
  label: string
  values: string[]
  otherValues: string[]
  normalize: (value: string) => string
  placeholder: string
  addLabel: string
  removeLabel: string
  clearLabel: string
  duplicateHint: string
}>()

const emit = defineEmits<{
  change: [values: string[]]
}>()

const input = ref("")
const duplicateWarning = ref(false)

function addValue(): void {
  const raw = input.value.trim()
  if (!raw) return
  const key = props.normalize(raw)
  const existingKeys = new Set([...props.values, ...props.otherValues].map(props.normalize))
  if (existingKeys.has(key)) {
    duplicateWarning.value = true
    return
  }
  duplicateWarning.value = false
  emit("change", [...props.values, raw])
  input.value = ""
}

async function removeValue(index: number): Promise<void> {
  const next = props.values.filter((_, i) => i !== index)
  emit("change", next)
  await nextTick()
  if (next.length > 0) {
    const focusIdx = Math.min(index, next.length - 1)
    document.getElementById(`${props.id}-remove-${focusIdx}`)?.focus()
  } else {
    document.getElementById(props.id)?.focus()
  }
}

function clearAll(): void {
  if (!props.values.length) return
  emit("change", [])
  void nextTick(() => document.getElementById(props.id)?.focus())
}
</script>

<template>
  <div class="flex flex-col gap-2.5 px-4 py-3.5">
    <div class="flex items-center justify-between gap-2">
      <label :for="id" class="text-xs font-medium text-muted-foreground">{{ label }}</label>
      <Button
        v-if="values.length > 0"
        type="button"
        variant="ghost"
        size="xs"
        class="h-6 px-1.5 text-[11px] text-muted-foreground hover:text-destructive"
        @click="clearAll"
      >
        {{ clearLabel }}
      </Button>
    </div>

    <InputGroup class="h-8">
      <InputGroupInput
        :id="id"
        v-model="input"
        class="text-sm"
        :placeholder="placeholder"
        @input="duplicateWarning = false"
        @keydown.enter="(event: KeyboardEvent) => { if (!event.isComposing) { event.preventDefault(); addValue() } }"
      />
      <InputGroupAddon align="inline-end">
        <InputGroupButton
          size="xs"
          :disabled="!input.trim()"
          :aria-label="addLabel"
          @click="addValue"
        >
          <PlusIcon class="size-3.5" />
          <span>{{ addLabel }}</span>
        </InputGroupButton>
      </InputGroupAddon>
    </InputGroup>

    <p v-if="duplicateWarning" class="text-[11px] text-warning" role="status">
      {{ duplicateHint }}
    </p>

    <div v-if="values.length > 0" class="flex flex-wrap gap-1.5 pt-0.5">
      <Badge
        v-for="(value, index) in values"
        :key="value"
        variant="secondary"
        class="h-6 gap-1 pr-1 pl-2 text-xs font-normal"
      >
        <span class="max-w-44 truncate" :title="value">{{ value }}</span>
        <button
          :id="`${id}-remove-${index}`"
          type="button"
          class="inline-flex size-4 items-center justify-center rounded-full text-muted-foreground transition-colors outline-none hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
          :aria-label="`${removeLabel}: ${value}`"
          @click="removeValue(index)"
        >
          <XIcon class="size-3" />
        </button>
      </Badge>
    </div>
  </div>
</template>
