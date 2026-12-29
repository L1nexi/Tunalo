import { ApiError } from "@/api/profile"
import type { Locale } from "@/api/profile"
import { SETTINGS_COPY } from "./copy"

export function describeNetworkFailure(error: ApiError, locale: Locale): string {
  const copy = SETTINGS_COPY[locale].errors
  const { reason, http_status: status } = error.payload
  if (reason === "http_status" && status !== undefined) {
    if (status === 429) return copy.httpRateLimited
    if (status === 403) return copy.httpForbidden
    if (status >= 500) return copy.httpServerError
    return copy.httpOther(status)
  }
  return reason ? (copy.networkReasons[reason] ?? "") : ""
}

export function describeError(error: unknown, locale: Locale): string {
  const copy = SETTINGS_COPY[locale].errors
  if (!(error instanceof ApiError)) return copy.generic
  if (error.payload.error === "profile_already_exists") return copy.profileAlreadyExists
  if (error.payload.error === "weather_validation_unavailable") {
    return `${copy.weatherValidationUnavailable} ${describeNetworkFailure(error, locale)}`.trim()
  }
  if (error.payload.stage) {
    const stage = copy.stages[error.payload.stage]
    return `${stage}: ${error.payload.detail || error.payload.error}`
  }
  return error.message
}

export function describeScanError(error: unknown, locale: Locale): string {
  const copy = SETTINGS_COPY[locale].errors
  if (!(error instanceof ApiError)) return copy.generic
  return copy.scanCodes[error.payload.error] ?? error.message
}

export function describeWeatherError(error: unknown, locale: Locale): string {
  const copy = SETTINGS_COPY[locale].errors
  if (!(error instanceof ApiError)) return copy.generic
  const issue = error.payload.issues?.[0]
  if (issue) {
    return copy.issueCodes[issue.code] ?? copy.generic
  }
  if (error.payload.error === "weather_validation_unavailable") {
    return describeNetworkFailure(error, locale) || copy.weatherValidationUnavailable
  }
  return copy.generic
}
