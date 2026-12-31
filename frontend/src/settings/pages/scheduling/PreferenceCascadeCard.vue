<script setup lang="ts">
import {
  ChevronLeftIcon,
  ChevronRightIcon,
  PlusIcon,
  XIcon,
} from "@lucide/vue"
import { computed, ref } from "vue"

import { DIMENSIONS } from "@/api/profile"
import type { Dimension } from "@/api/profile"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import SettingsGroup from "../../components/SettingsGroup.vue"
import { normalizePreferenceTiers } from "../../model"
import { useSettingsContext } from "../../store/useSettingsStore"
import CascadeDimensionChip from "./CascadeDimensionChip.vue"
import type { CascadeDropTarget } from "./CascadeDimensionChip.vue"

function parseDropTarget(raw: string | undefined): CascadeDropTarget | null {
  if (!raw) return null
  if (raw === "unassigned") return { kind: "unassigned" }
  if (raw === "new") return { kind: "new" }
  const index = Number(raw)
  if (Number.isInteger(index) && index >= 0) {
    return { kind: "tier", index }
  }
  return null
}

function dropZoneKey(target: CascadeDropTarget): string {
  return target.kind === "tier" ? `tier:${target.index}` : target.kind
}

const { draft, copy, commitChange } = useSettingsContext()

const tiers = computed(() => draft.matching.preference_tiers)
const unassigned = computed(() =>
  DIMENSIONS.filter((dim) => !tiers.value.some((tier) => tier.includes(dim))),
)
const canAddTier = computed(() => tiers.value.length < DIMENSIONS.length)

const draggedDim = ref<Dimension | null>(null)
const dragOverZone = ref<CascadeDropTarget | null>(null)
const dragPos = ref({ x: 0, y: 0 })
const openMenuDim = ref<Dimension | null>(null)
let pointerStart: { x: number; y: number; dim: Dimension } | null = null
let suppressNextMenuOpen = false

function applyTiers(nextTiers: Dimension[][]): void {
  draft.matching.preference_tiers = normalizePreferenceTiers(nextTiers)
  commitChange(copy.value.scheduling.undoPreferences)
}

function moveDimensionTo(dim: Dimension, target: CascadeDropTarget): void {
  openMenuDim.value = null
  const cleaned = tiers.value
    .map((tier) => tier.filter((item) => item !== dim))
    .filter((tier) => tier.length > 0)

  if (target.kind === "unassigned") {
    applyTiers(cleaned)
    return
  }
  if (target.kind === "new") {
    applyTiers([...cleaned, [dim]])
    return
  }
  if (target.index < 0 || target.index >= tiers.value.length) return

  const next = tiers.value.map((tier, idx) => {
    const filtered = tier.filter((item) => item !== dim)
    return idx === target.index ? [...filtered, dim] : filtered
  })
  applyTiers(next)
}

function swapTier(index: number, offset: number): void {
  const target = index + offset
  if (target < 0 || target >= tiers.value.length) return
  const next = [...tiers.value]
  const [moved] = next.splice(index, 1)
  next.splice(target, 0, moved!)
  applyTiers(next)
}

function removeTier(index: number): void {
  const next = tiers.value.filter((_, idx) => idx !== index)
  applyTiers(next)
}

function addFirstUnassignedAsTier(): void {
  const first = unassigned.value[0]
  if (!first) return
  applyTiers([...tiers.value, [first]])
}

function setMenuOpen(dim: Dimension, nextOpen: boolean): void {
  if (nextOpen && (suppressNextMenuOpen || draggedDim.value !== null)) {
    return
  }
  openMenuDim.value = nextOpen ? dim : openMenuDim.value === dim ? null : openMenuDim.value
}

function onChipPointerDown(event: PointerEvent, dim: Dimension): void {
  if (event.button !== 0) return
  pointerStart = { x: event.clientX, y: event.clientY, dim }
  const el = event.currentTarget as HTMLElement
  el.setPointerCapture(event.pointerId)
}

function onChipPointerMove(event: PointerEvent): void {
  if (!pointerStart) return
  if (!draggedDim.value && Math.hypot(event.clientX - pointerStart.x, event.clientY - pointerStart.y) < 5) {
    return
  }
  if (!draggedDim.value) {
    openMenuDim.value = null
  }
  draggedDim.value = pointerStart.dim
  suppressNextMenuOpen = true
  dragPos.value = { x: event.clientX + 12, y: event.clientY + 12 }
  const zoneEl = document.elementFromPoint(event.clientX, event.clientY)?.closest<HTMLElement>("[data-cascade-zone]")
  dragOverZone.value = parseDropTarget(zoneEl?.dataset.cascadeZone)
}

function finishDrag(): void {
  draggedDim.value = null
  dragOverZone.value = null
  pointerStart = null
}

function onChipPointerUp(): void {
  const dim = draggedDim.value
  const dest = dragOverZone.value
  finishDrag()
  if (dim && dest) {
    moveDimensionTo(dim, dest)
  }
  window.setTimeout(() => {
    suppressNextMenuOpen = false
  }, 50)
}

function isZoneHovered(target: CascadeDropTarget): boolean {
  return dragOverZone.value !== null && dropZoneKey(dragOverZone.value) === dropZoneKey(target)
}

function dimLabel(dim: Dimension): string {
  return copy.value.scheduling.dimensionLabels[dim]
}
</script>

<template>
  <SettingsGroup
    :title="copy.scheduling.preferencesTitle"
    :description="copy.scheduling.preferencesDescription"
  >
    <div class="flex flex-col gap-3 px-4 py-4">
      <div
        v-if="tiers.length > 0"
        class="flex items-center justify-between text-[11px] font-medium text-muted-foreground"
      >
        <span>{{ copy.scheduling.highPriority }}</span>
        <span class="mx-3 h-px flex-1 bg-border" aria-hidden="true" />
        <span>{{ copy.scheduling.fallbackPriority }}</span>
      </div>

      <div class="flex flex-wrap items-stretch gap-2">
        <template v-for="(tier, index) in tiers" :key="`tier-${index}`">
          <ChevronRightIcon
            v-if="index > 0"
            class="size-4 shrink-0 self-center text-muted-foreground/70"
            aria-hidden="true"
          />

          <div
            :data-cascade-zone="String(index)"
            role="group"
            :aria-label="copy.scheduling.tierLabel(index + 1)"
            :class="cn(
              'flex min-w-28 flex-col gap-2 rounded-lg border bg-muted/40 p-2.5 transition-colors',
              draggedDim !== null
                ? isZoneHovered({ kind: 'tier', index })
                  ? 'border-primary bg-primary/10'
                  : 'border-dashed border-control-border/70'
                : 'border-border',
            )"
          >
            <div class="flex items-center justify-between gap-2">
              <span class="text-[11px] font-medium text-muted-foreground">
                {{ copy.scheduling.tierLabel(index + 1) }}
              </span>
              <div class="flex items-center gap-0.5">
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-xs"
                  class="size-5 text-muted-foreground"
                  :disabled="index === 0"
                  :aria-label="copy.scheduling.moveTierLeft(index + 1)"
                  :title="copy.scheduling.moveTierLeft(index + 1)"
                  @click="swapTier(index, -1)"
                >
                  <ChevronLeftIcon class="size-3" />
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-xs"
                  class="size-5 text-muted-foreground"
                  :disabled="index === tiers.length - 1"
                  :aria-label="copy.scheduling.moveTierRight(index + 1)"
                  :title="copy.scheduling.moveTierRight(index + 1)"
                  @click="swapTier(index, 1)"
                >
                  <ChevronRightIcon class="size-3" />
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-xs"
                  class="size-5 text-muted-foreground hover:text-destructive"
                  :aria-label="copy.scheduling.removeTier(index + 1)"
                  :title="copy.scheduling.removeTier(index + 1)"
                  @click="removeTier(index)"
                >
                  <XIcon class="size-3" />
                </Button>
              </div>
            </div>

            <div class="flex flex-wrap items-center gap-1.5">
              <CascadeDimensionChip
                v-for="dim in tier"
                :key="dim"
                :dim="dim"
                align="start"
                :menu-open="openMenuDim === dim"
                :tier-count="tiers.length"
                :current-tier-index="index"
                :can-move-to-new-tier="canAddTier && tier.length > 1"
                @update:menu-open="setMenuOpen(dim, $event)"
                @move="moveDimensionTo(dim, $event)"
                @pointerdown="onChipPointerDown($event, dim)"
                @pointermove="onChipPointerMove"
                @pointerup="onChipPointerUp"
                @pointercancel="finishDrag"
              />
            </div>
          </div>
        </template>

        <ChevronRightIcon
          v-if="tiers.length > 0 && canAddTier && unassigned.length > 0"
          class="size-4 shrink-0 self-center text-muted-foreground/70"
          aria-hidden="true"
        />

        <button
          v-if="canAddTier && (unassigned.length > 0 || draggedDim !== null)"
          id="cascade-add-tier"
          type="button"
          data-cascade-zone="new"
          :class="cn(
            'flex min-h-14 min-w-28 items-center justify-center gap-1 rounded-lg border border-dashed px-3 py-2 text-xs font-medium text-muted-foreground transition-colors outline-none focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/35',
            draggedDim !== null && isZoneHovered({ kind: 'new' })
              ? 'border-primary bg-primary/10 text-foreground'
              : 'border-control-border/70 hover:border-foreground/50 hover:text-foreground',
          )"
          @click="addFirstUnassignedAsTier"
        >
          <PlusIcon class="size-3.5" />
          <span>{{ copy.scheduling.addTier }}</span>
        </button>
      </div>
    </div>

    <div
      data-cascade-zone="unassigned"
      role="group"
      :aria-label="copy.scheduling.unassignedLabel"
      :class="cn(
        'flex flex-col gap-2 px-4 py-3 transition-colors sm:flex-row sm:items-center sm:justify-between sm:gap-4',
        draggedDim !== null && isZoneHovered({ kind: 'unassigned' }) && 'bg-primary/10',
      )"
    >
      <span class="shrink-0 text-xs text-muted-foreground">
        {{ copy.scheduling.unassignedLabel }}
      </span>
      <div class="flex flex-wrap items-center gap-1.5 sm:justify-end">
        <CascadeDimensionChip
          v-for="dim in unassigned"
          :key="dim"
          :dim="dim"
          align="end"
          :menu-open="openMenuDim === dim"
          :tier-count="tiers.length"
          :current-tier-index="null"
          :can-move-to-new-tier="canAddTier"
          @update:menu-open="setMenuOpen(dim, $event)"
          @move="moveDimensionTo(dim, $event)"
          @pointerdown="onChipPointerDown($event, dim)"
          @pointermove="onChipPointerMove"
          @pointerup="onChipPointerUp"
          @pointercancel="finishDrag"
        />
        <span v-if="!unassigned.length" class="text-xs text-muted-foreground/70">
          —
        </span>
      </div>
    </div>

    <Teleport to="body">
      <Badge
        v-if="draggedDim !== null"
        class="pointer-events-none fixed z-50 shadow-md"
        :style="{ left: `${dragPos.x}px`, top: `${dragPos.y}px` }"
        aria-hidden="true"
      >
        {{ dimLabel(draggedDim) }}
      </Badge>
    </Teleport>
  </SettingsGroup>
</template>
