from __future__ import annotations

from configurations.profile import ActivityProfile, Profile
from configurations.runtime_models import (
    ActivityEvaluatorConfig,
    ActivityMatcherConfig,
    DisturbanceConfig,
    EvaluatorsConfig,
    EvergreenConfig,
    MatchingConfig,
    SceneConfig,
    SchedulerConfig,
    TimingConfig,
    WeatherEvaluatorConfig,
)
from core.models.situation import Situation


class ProfileCompiler:
    @classmethod
    def compile(cls, profile: Profile) -> SchedulerConfig:
        """Compile a validated Profile into product parameters and runtime inputs."""
        location = profile.weather.location
        disturbance = profile.disturbance
        return SchedulerConfig(
            wallpaper_engine_path=profile.wallpaper_engine_path,
            scenes={
                scene_id: SceneConfig(
                    name=scene.name,
                    playlist=scene.playlist,
                    situation=Situation(
                        season=scene.situation.season,
                        time=scene.situation.time,
                        weather=scene.situation.weather,
                        activity=scene.situation.activity,
                    ),
                )
                for scene_id, scene in profile.scenes.items()
            },
            evergreen={
                evergreen_id: EvergreenConfig(
                    playlist=entry.playlist,
                    share=entry.share,
                )
                for evergreen_id, entry in profile.evergreen.items()
            },
            matching=MatchingConfig(preference_tiers=profile.matching.preference_tiers),
            evaluators=EvaluatorsConfig(
                activity=ActivityEvaluatorConfig(matchers=cls._compile_activity_matchers(profile.activity)),
                weather=WeatherEvaluatorConfig(
                    lat=location.latitude if location is not None else None,
                    lon=location.longitude if location is not None else None,
                    fetch_interval=600,
                    request_timeout=10,
                ),
            ),
            timing=TimingConfig(
                startup_delay=disturbance.startup_grace_seconds,
                cycle_interval=disturbance.cycle_interval_minutes * 60,
            ),
            disturbance=DisturbanceConfig(
                idle_threshold=disturbance.idle_before_switch_seconds,
                cpu_threshold=85,
                cpu_sample_window=10,
            ),
        )

    @staticmethod
    def _compile_activity_matchers(activity: ActivityProfile | None) -> list[ActivityMatcherConfig]:
        """Compile only the rules explicitly supplied by the user."""
        if activity is None:
            return []
        groups = (
            ("process", "work", activity.work_processes),
            ("process", "leisure", activity.leisure_processes),
            ("title", "work", activity.work_title_keywords),
            ("title", "leisure", activity.leisure_title_keywords),
        )
        return [ActivityMatcherConfig(source=source, pattern=pattern, tag=tag) for source, tag, patterns in groups for pattern in patterns]
