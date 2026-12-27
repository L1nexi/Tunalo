import type { Cue, Dimension, Locale, SceneSituation } from "@/api/profile";
import { SCENE_CUES, SCENE_DIMENSIONS } from "@/setup/scenes/situation";
import { DIMENSION_LABELS } from "./context-labels";
import { PREFERENCES_COPY } from "./preferences";
import { SCENE_LABELS } from "./scene-labels";

export function preferenceSummary(tiers: Dimension[][], locale: Locale): string {
  const labels = DIMENSION_LABELS[locale];
  return (
    tiers
      .map((tier) => tier.map((dimension) => labels[dimension]).join(locale === "zh" ? "、" : ", "))
      .join(" > ") || PREFERENCES_COPY[locale].unassigned
  );
}

export function situationSummary(situation: SceneSituation, locale: Locale): string {
  return SCENE_DIMENSIONS.filter((dimension) => situation[dimension]?.length)
    .map((dimension) => {
      const selected: readonly Cue[] = situation[dimension]!;
      const ordered: readonly Cue[] = SCENE_CUES[dimension];
      return ordered
        .filter((cue) => selected.includes(cue))
        .map((cue) => SCENE_LABELS[locale].semanticLabels[cue])
        .join(locale === "zh" ? "或" : " or ");
    })
    .join(" · ");
}
