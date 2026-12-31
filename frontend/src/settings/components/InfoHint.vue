<script setup lang="ts">
import { InfoIcon } from "@lucide/vue"

import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"

defineProps<{
  text: string
  label: string
}>()
</script>

<template>
  <TooltipProvider :delay-duration="120">
    <Tooltip>
      <TooltipTrigger as-child>
        <button
          type="button"
          class="inline-flex size-5 items-center justify-center rounded-full text-muted-foreground/80 transition-colors outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
          :aria-label="label"
        >
          <InfoIcon class="size-3.5" />
        </button>
      </TooltipTrigger>
      <TooltipContent side="top" :side-offset="6" class="max-w-64 leading-relaxed">
        {{ text }}
      </TooltipContent>
    </Tooltip>
  </TooltipProvider>
</template>
