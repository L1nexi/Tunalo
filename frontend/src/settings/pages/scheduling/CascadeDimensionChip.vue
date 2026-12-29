<script setup lang="ts">
import { GripVerticalIcon } from "@lucide/vue"

import type { Dimension } from "@/api/profile"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { useSettingsContext } from "../../store/useSettingsStore"

export type CascadeDropTarget =
  | { kind: "tier"; index: number }
  | { kind: "new" }
  | { kind: "unassigned" }

const props = defineProps<{
  dim: Dimension
  align: "start" | "end"
  menuOpen: boolean
  tierCount: number
  currentTierIndex: number | null
  canMoveToNewTier: boolean
}>()

const emit = defineEmits<{
  "update:menuOpen": [open: boolean]
  move: [target: CascadeDropTarget]
  pointerdown: [event: PointerEvent]
  pointermove: [event: PointerEvent]
  pointerup: []
  pointercancel: []
}>()

const { copy } = useSettingsContext()
</script>

<template>
  <DropdownMenu :open="props.menuOpen" @update:open="emit('update:menuOpen', $event)">
    <DropdownMenuTrigger as-child>
      <Button
        :id="`cascade-chip-${props.dim}`"
        type="button"
        variant="outline"
        size="xs"
        class="h-7 cursor-grab touch-none gap-1 px-2 font-medium active:cursor-grabbing"
        :aria-label="copy.scheduling.moveDimension(copy.scheduling.dimensionLabels[props.dim])"
        @pointerdown="emit('pointerdown', $event)"
        @pointermove="emit('pointermove', $event)"
        @pointerup="emit('pointerup')"
        @pointercancel="emit('pointercancel')"
        @lostpointercapture="emit('pointercancel')"
      >
        <GripVerticalIcon class="size-3 text-muted-foreground" />
        <span>{{ copy.scheduling.dimensionLabels[props.dim] }}</span>
      </Button>
    </DropdownMenuTrigger>
    <DropdownMenuContent :align="props.align" class="w-40">
      <DropdownMenuGroup>
        <DropdownMenuItem
          v-for="targetIdx in props.tierCount"
          :key="`move-${props.dim}-${targetIdx - 1}`"
          :disabled="props.currentTierIndex === targetIdx - 1"
          @select="emit('move', { kind: 'tier', index: targetIdx - 1 })"
        >
          {{ copy.scheduling.moveToTier(targetIdx) }}
        </DropdownMenuItem>
        <DropdownMenuItem
          v-if="props.canMoveToNewTier"
          @select="emit('move', { kind: 'new' })"
        >
          {{ copy.scheduling.moveToNewTier }}
        </DropdownMenuItem>
      </DropdownMenuGroup>
      <template v-if="props.currentTierIndex !== null">
        <DropdownMenuSeparator />
        <DropdownMenuItem @select="emit('move', { kind: 'unassigned' })">
          {{ copy.scheduling.moveToUnassigned }}
        </DropdownMenuItem>
      </template>
    </DropdownMenuContent>
  </DropdownMenu>
</template>
