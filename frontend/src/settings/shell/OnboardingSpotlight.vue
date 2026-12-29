<script setup lang="ts">
import { useEventListener } from "@vueuse/core"
import { computed, nextTick, onMounted, ref, watch } from "vue"

import { Button } from "@/components/ui/button"
import { useSettingsContext } from "../store/useSettingsStore"

const { copy, activePage, dismissOnboarding } = useSettingsContext()

const steps = computed(() => [
  { id: "scenes" as const, ...copy.value.onboarding.steps.scenes },
  { id: "weather" as const, ...copy.value.onboarding.steps.weather },
  { id: "scheduling" as const, ...copy.value.onboarding.steps.scheduling },
])

const stepIndex = ref(0)
const currentStep = computed(() => steps.value[stepIndex.value]!)
const targetRect = ref<{ top: number; left: number; width: number; height: number } | null>(null)

function measureTarget(): void {
  const selector = `aside [data-onboarding-target="${currentStep.value.id}"]`
  const el = document.querySelector<HTMLElement>(selector)
  if (!el) {
    targetRect.value = null
    return
  }
  const rect = el.getBoundingClientRect()
  if (rect.width === 0 || rect.height === 0) {
    targetRect.value = null
    return
  }
  const pad = 4
  targetRect.value = {
    top: Math.max(0, rect.top - pad),
    left: Math.max(0, rect.left - pad),
    width: rect.width + pad * 2,
    height: rect.height + pad * 2,
  }
}

const popoverStyle = computed(() => {
  const rect = targetRect.value
  if (!rect) {
    return {
      top: "50%",
      left: "50%",
      transform: "translate(-50%, -50%)",
    }
  }
  const clampedTop = Math.min(Math.max(16, rect.top - 12), window.innerHeight - 210)
  return {
    top: `${clampedTop}px`,
    left: `${rect.left + rect.width + 18}px`,
  }
})

function next(): void {
  if (stepIndex.value < steps.value.length - 1) {
    stepIndex.value++
  } else {
    activePage.value = "scenes"
    dismissOnboarding()
  }
}

function skip(): void {
  dismissOnboarding()
}

watch(stepIndex, async () => {
  await nextTick()
  measureTarget()
})

useEventListener(window, "resize", measureTarget)
useEventListener(window, "keydown", (event: KeyboardEvent) => {
  if (event.key === "Escape") skip()
})

onMounted(() => {
  void nextTick(measureTarget)
})
</script>

<template>
  <div class="fixed inset-0 z-50" role="dialog" aria-modal="true" :aria-label="currentStep.title">
    <div
      v-if="targetRect"
      class="pointer-events-auto fixed inset-0"
      @click="skip"
    >
      <div
        class="pointer-events-none fixed rounded-lg ring-2 ring-primary transition-all duration-200 ease-out"
        :style="{
          top: `${targetRect.top}px`,
          left: `${targetRect.left}px`,
          width: `${targetRect.width}px`,
          height: `${targetRect.height}px`,
          boxShadow: '0 0 0 9999px var(--overlay)',
        }"
      />
    </div>
    <div
      v-else
      class="fixed inset-0 bg-overlay"
      @click="skip"
    />

    <div
      class="fixed z-10 flex w-[19rem] max-w-[calc(100vw-2rem)] flex-col gap-3 rounded-xl border border-border bg-popover p-4 text-popover-foreground shadow-xl transition-all duration-200 ease-out"
      :style="popoverStyle"
      @click.stop
    >
      <div class="flex items-center justify-between gap-2">
        <p class="text-sm font-semibold">{{ currentStep.title }}</p>
        <span class="text-xs tabular-nums text-muted-foreground">
          {{ copy.onboarding.stepOf(stepIndex + 1, steps.length) }}
        </span>
      </div>
      <p class="text-xs leading-relaxed text-muted-foreground">{{ currentStep.body }}</p>
      <div class="flex items-center justify-between gap-2 pt-1">
        <Button type="button" variant="ghost" size="xs" @click="skip">
          {{ copy.onboarding.skip }}
        </Button>
        <Button type="button" size="xs" @click="next">
          {{ stepIndex < steps.length - 1 ? copy.onboarding.next : copy.onboarding.finish }}
        </Button>
      </div>
    </div>
  </div>
</template>
