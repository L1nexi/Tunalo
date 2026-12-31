<script setup lang="ts">
defineProps<{
  title?: string
  description?: string
}>()
</script>

<template>
  <section class="flex flex-col gap-2">
    <div v-if="title || $slots.action" class="flex items-center justify-between gap-3 px-0.5">
      <div class="flex min-w-0 flex-col gap-0.5">
        <div v-if="title" class="flex items-center gap-1.5">
          <h2 class="text-[13px] font-medium text-muted-foreground">{{ title }}</h2>
          <slot name="title-meta" />
        </div>
        <p v-if="description" class="text-xs leading-relaxed text-muted-foreground/85">{{ description }}</p>
      </div>
      <div v-if="$slots.action" class="flex shrink-0 items-center gap-1.5">
        <slot name="action" />
      </div>
    </div>
    <div class="divide-y divide-border overflow-hidden rounded-xl border border-border bg-card">
      <slot />
    </div>
  </section>
</template>
