<script setup lang="ts">
import {
  CheckCircle2Icon,
  CircleXIcon,
  RefreshCwIcon,
  TriangleAlertIcon,
} from "@lucide/vue"
import { computed, onBeforeUnmount, ref, watch } from "vue"

import { Button } from "@/components/ui/button"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { Spinner } from "@/components/ui/spinner"
import InfoHint from "../components/InfoHint.vue"
import SettingsGroup from "../components/SettingsGroup.vue"
import SettingsRow from "../components/SettingsRow.vue"
import { isLocationEmpty, isLocationPartial, isValidLatitude, isValidLongitude, parseNumberInput } from "../model"
import { useSettingsContext } from "../store/useSettingsStore"

const {
  draft,
  locale,
  copy,
  weatherState,
  registerFlush,
  commitChange,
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
const showStatusRow = computed(
  () => latOutOfRange.value || lonOutOfRange.value || partial.value || weatherState.value.status !== "idle",
)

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
</script>

<template>
  <div class="flex flex-col gap-4">
    <SettingsGroup :title="copy.weather.cardTitle">
      <template #title-meta>
        <InfoHint :text="copy.weather.infoHint" :label="copy.weather.infoAria" />
      </template>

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
          <RefreshCwIcon />
        </Button>
      </template>

      <SettingsRow :title="copy.weather.coordinatesTitle">
        <div class="flex flex-wrap items-center gap-2">
          <InputGroup class="h-8 w-36">
            <InputGroupAddon class="text-xs text-muted-foreground">
              {{ copy.weather.latitudeShort }}
            </InputGroupAddon>
            <InputGroupInput
              id="weather-latitude"
              v-model="latText"
              type="number"
              min="-90"
              max="90"
              step="0.0001"
              class="no-spinner text-right text-sm tabular-nums"
              :aria-label="copy.weather.latitude"
              :placeholder="copy.weather.latitudePlaceholder"
              :aria-invalid="latOutOfRange || (partial && latValue === null) || weatherState.status === 'rejected' || undefined"
              @blur="syncAndCommit"
              @keydown.enter.prevent="syncAndCommit"
            />
          </InputGroup>

          <InputGroup class="h-8 w-36">
            <InputGroupAddon class="text-xs text-muted-foreground">
              {{ copy.weather.longitudeShort }}
            </InputGroupAddon>
            <InputGroupInput
              id="weather-longitude"
              v-model="lonText"
              type="number"
              min="-180"
              max="180"
              step="0.0001"
              class="no-spinner text-right text-sm tabular-nums"
              :aria-label="copy.weather.longitude"
              :placeholder="copy.weather.longitudePlaceholder"
              :aria-invalid="lonOutOfRange || (partial && lonValue === null) || weatherState.status === 'rejected' || undefined"
              @blur="syncAndCommit"
              @keydown.enter.prevent="syncAndCommit"
            />
          </InputGroup>
        </div>
      </SettingsRow>

      <div v-if="showStatusRow" class="flex flex-col gap-2 px-4 py-3 text-xs" role="status">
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
          <span>{{ copy.weather.validating }}</span>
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
