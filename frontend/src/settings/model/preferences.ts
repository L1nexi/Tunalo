import { DIMENSIONS, type Dimension } from "@/api/profile"
import type { ProfileDraft } from "./draft"

export function normalizePreferenceTiers(tiers: Dimension[][]): Dimension[][] {
  return tiers
    .filter((tier) => tier.length > 0)
    .map((tier) => [...tier].sort((a, b) => DIMENSIONS.indexOf(a) - DIMENSIONS.indexOf(b)))
}

export function hasValidPreferences(matching: ProfileDraft["matching"]): boolean {
  const dimensions = matching.preference_tiers.flat()
  return (
    matching.preference_tiers.every((tier) => tier.length > 0) &&
    dimensions.every((dimension) => DIMENSIONS.includes(dimension)) &&
    new Set(dimensions).size === dimensions.length
  )
}
