<script setup lang="ts">
import DisturbanceCard from "./scheduling/DisturbanceCard.vue"
import PreferenceCascadeCard from "./scheduling/PreferenceCascadeCard.vue"
</script>

<template>
  <div class="flex flex-col gap-6">
    <PreferenceCascadeCard />
    <DisturbanceCard />
  </div>
</template>
