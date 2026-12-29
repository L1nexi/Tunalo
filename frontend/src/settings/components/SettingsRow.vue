<script setup lang="ts">
defineProps<{
  title: string
  description?: string
}>()
</script>

<template>
  <div class="flex flex-col gap-3 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between sm:gap-6">
    <div class="flex min-w-0 flex-col gap-0.5">
      <p class="text-sm leading-5 font-medium text-card-foreground">{{ title }}</p>
      <p v-if="description" class="text-xs leading-relaxed text-muted-foreground">{{ description }}</p>
      <slot name="meta" />
    </div>
    <div class="flex shrink-0 items-center gap-2 sm:justify-end">
      <slot />
    </div>
  </div>
</template>
