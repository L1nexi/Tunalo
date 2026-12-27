import type { Dimension, Locale } from "@/api/profile";

export const DIMENSION_LABELS: Record<Locale, Record<Dimension, string>> = {
  zh: { weather: "天气", activity: "活动", time: "时段", season: "季节" },
  en: { weather: "Weather", activity: "Activity", time: "Time", season: "Season" },
};
