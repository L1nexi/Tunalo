<script setup lang="ts">
import {
  CheckCircle2Icon,
  CircleXIcon,
  ExternalLinkIcon,
  MapPinSearchIcon,
  RefreshCwIcon,
  TriangleAlertIcon,
} from "@lucide/vue"
import { computed, onBeforeUnmount, ref, watch } from "vue"

import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { cn } from "@/lib/utils"
import SettingsGroup from "../components/SettingsGroup.vue"
import SettingsRow from "../components/SettingsRow.vue"
import { isLocationEmpty, isLocationPartial, isValidLatitude, isValidLongitude, parseNumberInput } from "../model"
import { useSettingsContext } from "../store/useSettingsStore"

const {
  draft,
  locale,
  copy,
  weatherState,
  estimatingLocation,
  locationEstimateMessage,
  locationEstimateError,
  registerFlush,
  commitChange,
  estimateCoordinates,
  testWeather,
  saveWeatherAnyway,
  clearWeatherLocation,
  weatherStateMessage,
  openExternal,
} = useSettingsContext()

const latText = ref<string | number>(draft.weather.location.latitude === null ? "" : String(draft.weather.location.latitude))
const lonText = ref<string | number>(draft.weather.location.longitude === null ? "" : String(draft.weather.location.longitude))

watch(
  () => [draft.weather.location.latitude, draft.weather.location.longitude] as const,
  ([lat, lon]) => {
    latText.value = lat === null ? "" : String(lat)
    lonText.value = lon === null ? "" : String(lon)
  },
)

const latValue = computed(() => parseNumberInput(latText.value))
const lonValue = computed(() => parseNumberInput(lonText.value))
const latOutOfRange = computed(() => latValue.value !== null && !isValidLatitude(latValue.value))
const lonOutOfRange = computed(() => lonValue.value !== null && !isValidLongitude(lonValue.value))
const partial = computed(() => isLocationPartial({ latitude: latValue.value, longitude: lonValue.value }))
const empty = computed(() => isLocationEmpty({ latitude: latValue.value, longitude: lonValue.value }))
const canTest = computed(() => !empty.value && !partial.value && !latOutOfRange.value && !lonOutOfRange.value)

const verifiedAtText = computed(() => {
  if (!weatherState.value.testedAt) return ""
  const formatted = new Date(weatherState.value.testedAt).toLocaleString(locale.value === "zh" ? "zh-CN" : "en-US")
  return copy.value.weather.verifiedAt(formatted)
})

function syncAndCommit(): void {
  const rawLat = String(latText.value ?? "").trim()
  const rawLon = String(lonText.value ?? "").trim()
  const nextLat = rawLat === "" ? null : parseNumberInput(rawLat)
  const nextLon = rawLon === "" ? null : parseNumberInput(rawLon)
  const changed =
    draft.weather.location.latitude !== nextLat || draft.weather.location.longitude !== nextLon
  if (changed) {
    draft.weather.location.name = ""
  }
  draft.weather.location.latitude = nextLat
  draft.weather.location.longitude = nextLon
  if (!changed && weatherState.value.status !== "rejected" && weatherState.value.status !== "unreachable") {
    return
  }
  if (nextLat === null && nextLon === null) {
    clearWeatherLocation()
    return
  }
  commitChange(copy.value.weather.undoSet)
}

const unregisterFlush = registerFlush(syncAndCommit)
onBeforeUnmount(unregisterFlush)

function onClear(): void {
  latText.value = ""
  lonText.value = ""
  clearWeatherLocation()
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <SettingsGroup :title="copy.weather.cardTitle">
      <template #action>
        <Button
          id="weather-test-button"
          type="button"
          variant="ghost"
          size="icon-xs"
          :disabled="!canTest || weatherState.status === 'validating'"
          :aria-label="copy.weather.testAria"
          :title="copy.weather.testAria"
          @click="testWeather"
        >
          <RefreshCwIcon :class="cn(weatherState.status === 'validating' && 'animate-spin')" />
        </Button>
      </template>

      <SettingsRow
        :title="copy.weather.estimateTitle"
        :description="copy.weather.estimateDescription"
      >
        <Button
          type="button"
          variant="outline"
          size="sm"
          :disabled="estimatingLocation"
          @click="estimateCoordinates"
        >
          <Spinner v-if="estimatingLocation" data-icon="inline-start" />
          <MapPinSearchIcon v-else data-icon="inline-start" />
          {{ estimatingLocation ? copy.weather.estimating : copy.weather.estimate }}
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          @click="openExternal('https://www.openstreetmap.org')"
        >
          <ExternalLinkIcon data-icon="inline-start" />
          {{ copy.weather.openMap }}
        </Button>
      </SettingsRow>

      <SettingsRow
        :title="copy.weather.coordinatesTitle"
        :description="copy.weather.coordinatesDescription"
      >
        <div class="flex flex-wrap items-center gap-2">
          <div class="flex flex-col gap-1">
            <label for="weather-latitude" class="sr-only">{{ copy.weather.latitude }}</label>
            <Input
              id="weather-latitude"
              v-model="latText"
              type="number"
              min="-90"
              max="90"
              step="0.0001"
              class="no-spinner h-8 w-32 text-sm tabular-nums"
              :placeholder="`${copy.weather.latitude} (${copy.weather.latitudePlaceholder})`"
              :aria-invalid="latOutOfRange || (partial && latValue === null) || weatherState.status === 'rejected' || undefined"
              @blur="syncAndCommit"
              @keydown.enter.prevent="syncAndCommit"
            />
          </div>
          <div class="flex flex-col gap-1">
            <label for="weather-longitude" class="sr-only">{{ copy.weather.longitude }}</label>
            <Input
              id="weather-longitude"
              v-model="lonText"
              type="number"
              min="-180"
              max="180"
              step="0.0001"
              class="no-spinner h-8 w-32 text-sm tabular-nums"
              :placeholder="`${copy.weather.longitude} (${copy.weather.longitudePlaceholder})`"
              :aria-invalid="lonOutOfRange || (partial && lonValue === null) || weatherState.status === 'rejected' || undefined"
              @blur="syncAndCommit"
              @keydown.enter.prevent="syncAndCommit"
            />
          </div>
          <Button
            v-if="!empty"
            type="button"
            variant="ghost"
            size="sm"
            @click="onClear"
          >
            {{ copy.weather.clearLocation }}
          </Button>
        </div>
      </SettingsRow>

      <!-- Inline validation / connection status row (always local to this card) -->
      <div class="flex flex-col gap-2 px-4 py-3 text-xs" role="status">
        <p v-if="locationEstimateError" class="flex items-center gap-2 text-destructive">
          <CircleXIcon class="size-4 shrink-0" />
          <span>{{ locationEstimateError }}</span>
        </p>

        <p v-if="latOutOfRange" class="flex items-center gap-2 text-destructive">
          <CircleXIcon class="size-4 shrink-0" />
          <span>{{ copy.weather.invalidLatitude }}</span>
        </p>
        <p v-else-if="lonOutOfRange" class="flex items-center gap-2 text-destructive">
          <CircleXIcon class="size-4 shrink-0" />
          <span>{{ copy.weather.invalidLongitude }}</span>
        </p>
        <p v-else-if="partial" class="flex items-center gap-2 text-warning">
          <TriangleAlertIcon class="size-4 shrink-0" />
          <span>{{ copy.weather.partialHint }}</span>
        </p>
        <p v-else-if="weatherState.status === 'validating'" class="flex items-center gap-2 text-muted-foreground">
          <Spinner class="size-4 shrink-0" />
          <span>{{ locationEstimateMessage || copy.weather.validating }}</span>
        </p>
        <div v-else-if="weatherState.status === 'valid'" class="flex flex-wrap items-center justify-between gap-2">
          <span class="flex items-center gap-2 text-foreground">
            <CheckCircle2Icon class="size-4 shrink-0 text-success" />
            <span>{{ weatherStateMessage() }}</span>
          </span>
          <span v-if="verifiedAtText" class="text-muted-foreground">{{ verifiedAtText }}</span>
        </div>
        <p v-else-if="weatherState.status === 'rejected'" class="flex items-center gap-2 text-destructive">
          <CircleXIcon class="size-4 shrink-0" />
          <span>{{ weatherStateMessage() }}</span>
        </p>
        <div v-else-if="weatherState.status === 'unreachable'" class="flex flex-wrap items-center justify-between gap-3">
          <span class="flex min-w-0 items-center gap-2 text-warning">
            <TriangleAlertIcon class="size-4 shrink-0" />
            <span>{{ weatherStateMessage() }}</span>
          </span>
          <div class="flex shrink-0 items-center gap-2">
            <Button type="button" variant="outline" size="xs" @click="testWeather">
              {{ copy.common.retry }}
            </Button>
            <Button type="button" variant="secondary" size="xs" @click="saveWeatherAnyway">
              {{ copy.weather.saveAnyway }}
            </Button>
          </div>
        </div>
        <p v-else-if="weatherState.status === 'unverified'" class="flex items-center gap-2 text-warning">
          <TriangleAlertIcon class="size-4 shrink-0" />
          <span>{{ copy.weather.savedUnverified }}</span>
        </p>
        <p v-else-if="empty" class="text-muted-foreground">
          {{ copy.weather.emptyHint }}
        </p>
        <p v-else class="text-muted-foreground">
          {{ copy.weather.configuredHint }}
        </p>
      </div>
    </SettingsGroup>

    <Button
      type="button"
      variant="link"
      size="xs"
      class="h-auto self-start p-0 text-muted-foreground hover:text-foreground"
      @click="openExternal('https://open-meteo.com/')"
    >
      {{ copy.weather.attribution }}
    </Button>
  </div>
</template>
