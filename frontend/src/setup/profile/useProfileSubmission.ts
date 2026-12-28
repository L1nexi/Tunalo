import { computed, ref } from "vue"
import { toast } from "vue-sonner"

import { applyProfile, createInitialProfile } from "@/api/profile"
import { COPY } from "@/setup/copy"
import { buildProfile, evergreenTotalPercent } from "./model"
import type { ProfileEditor } from "./useProfileDraft"
import type { SetupFlow } from "@/setup/workflow/useSetupFlow"
import type { WeatherServices } from "@/setup/weather/useWeatherServices"

export interface SubmitProfileOptions {
  allowUnverifiedWeather?: boolean
  allowFullEvergreen?: boolean
}

/** 提交成功后才接受服务端返回的基线；只有首次设置在成功后关闭窗口。 */
export function useProfileSubmission(
  editor: ProfileEditor,
  flow: SetupFlow,
  weather: WeatherServices,
  closeWindow: () => Promise<void>,
) {
  const { submitting } = editor
  const evergreenFullDialogOpen = ref(false)
  const copy = computed(() => COPY[editor.locale.value])

  async function submitProfile(options: SubmitProfileOptions = {}): Promise<void> {
    const { allowUnverifiedWeather = false, allowFullEvergreen = false } = options
    if (submitting.value || weather.locating.value || !flow.prepareSubmission()) return
    const hasFullEvergreenConflict =
      Object.keys(editor.draft.scenes).length > 0 && evergreenTotalPercent(editor.draft.evergreen) === 100
    if (!allowFullEvergreen && hasFullEvergreenConflict) {
      evergreenFullDialogOpen.value = true
      return
    }
    evergreenFullDialogOpen.value = false
    const hasVerifiedLocation = weather.hasVerifiedLocation.value
    if (!allowUnverifiedWeather && !hasVerifiedLocation && weather.offerUnverifiedSave()) return

    submitting.value = true
    flow.clearSubmissionFailure()
    try {
      const profile = buildProfile(editor.draft)
      const skipWeatherValidation = allowUnverifiedWeather || hasVerifiedLocation
      const committed =
        editor.mode === "setup"
          ? await createInitialProfile(profile, skipWeatherValidation)
          : await applyProfile(profile, skipWeatherValidation)
      editor.commit(committed)
      flow.resetFeedback()
      weather.clearSaveFeedback()
      if (editor.mode === "setup") {
        toast.success(copy.value.review.setupSuccess)
        await closeWindow()
      } else {
        toast.success(copy.value.review.success)
      }
    } catch (error) {
      if (allowUnverifiedWeather || !weather.offerUnverifiedSave(error)) flow.reportSubmissionFailure(error)
    } finally {
      submitting.value = false
    }
  }

  return { submitting, evergreenFullDialogOpen, submitProfile }
}
