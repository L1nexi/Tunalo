import type { EvergreenProfile } from "@/api/profile"
import { playlistBindingStatus } from "./scenes"

export interface EvergreenDraft {
  playlist: string
  sharePercent: number | null
}

export function isValidSharePercent(value: number | null): value is number {
  return value !== null && Number.isInteger(value) && value >= 1 && value <= 100
}

export function evergreenTotalPercent(evergreen: Record<string, EvergreenDraft>): number {
  const total = Object.values(evergreen).reduce(
    (sum, entry) =>
      entry.sharePercent !== null && Number.isFinite(entry.sharePercent) && entry.sharePercent > 0
        ? sum + entry.sharePercent
        : sum,
    0,
  )
  return Math.round(total * 100) / 100
}

export function hasValidEvergreenShares(evergreen: Record<string, EvergreenDraft>): boolean {
  return (
    Object.values(evergreen).every((entry) => isValidSharePercent(entry.sharePercent)) &&
    evergreenTotalPercent(evergreen) <= 100
  )
}

export function duplicateEvergreenPlaylists(evergreen: Record<string, EvergreenDraft>): Set<string> {
  const seen = new Set<string>()
  const duplicates = new Set<string>()
  for (const entry of Object.values(evergreen)) {
    if (!entry.playlist) continue
    if (seen.has(entry.playlist)) duplicates.add(entry.playlist)
    seen.add(entry.playlist)
  }
  return duplicates
}

export function evergreenFromProfile(
  evergreen: Record<string, EvergreenProfile> | undefined,
): Record<string, EvergreenDraft> {
  if (!evergreen) return {}
  return Object.fromEntries(
    Object.entries(evergreen).map(([id, entry]) => [
      id,
      { playlist: entry.playlist, sharePercent: Math.round(entry.share * 100) },
    ]),
  )
}

export function buildEvergreen(evergreen: Record<string, EvergreenDraft>): Record<string, EvergreenProfile> {
  const entries = Object.entries(evergreen)
  if (duplicateEvergreenPlaylists(evergreen).size > 0) throw new Error("duplicate_evergreen_playlist")
  const total = entries.reduce((sum, [, entry]) => {
    if (!isValidSharePercent(entry.sharePercent)) throw new Error("invalid_evergreen_share")
    return sum + entry.sharePercent
  }, 0)
  if (total > 100) throw new Error("evergreen_share_exceeds_limit")
  return Object.fromEntries(
    entries.map(([id, entry]) => [id, { playlist: entry.playlist, share: Math.round(entry.sharePercent!) / 100 }]),
  )
}

export function sortedEvergreen(evergreen: Record<string, EvergreenDraft>): Record<string, EvergreenDraft> {
  return Object.fromEntries(
    Object.entries(evergreen)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([id, entry]) => [id, { playlist: entry.playlist, sharePercent: entry.sharePercent }]),
  )
}

export function evergreenFingerprint(evergreen: Record<string, EvergreenDraft>): string {
  return JSON.stringify(sortedEvergreen(evergreen))
}

export function hasValidEvergreen(
  evergreen: Record<string, EvergreenDraft>,
  available: ReadonlySet<string>,
): boolean {
  const entries = Object.values(evergreen)
  if (!entries.length) return true
  if (duplicateEvergreenPlaylists(evergreen).size > 0) return false
  if (!entries.every((entry) => playlistBindingStatus(entry.playlist, available) === "bound")) return false
  return hasValidEvergreenShares(evergreen)
}
