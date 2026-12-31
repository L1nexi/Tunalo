import type { ProfileDraft } from "./draft"

export const DEFAULT_DISTURBANCE = {
  startup_grace_seconds: 15,
  idle_before_switch_seconds: 20,
  cycle_interval_minutes: 15,
} as const

export const DISTURBANCE_SUGGESTIONS = {
  startup_grace_seconds: [0, 15, 60, 180, 300],
  idle_before_switch_seconds: [0, 10, 20, 60, 180, 600],
  cycle_interval_minutes: [5, 15, 30, 60, 120, 240],
} as const

export function parseNumberInput(value: string | number): number | null {
  if (typeof value === "string" && value.trim() === "") return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

export function hasValidTiming(disturbance: ProfileDraft["disturbance"]): boolean {
  return Object.values(disturbance).every(isNonNegativeInteger)
}

export function isNonNegativeInteger(value: number | null): value is number {
  return value !== null && Number.isInteger(value) && value >= 0
}

export function requireNonNegativeInteger(value: number | null): number {
  if (!isNonNegativeInteger(value)) throw new Error("non_negative_integer_required")
  return value
}
