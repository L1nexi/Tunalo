# 工作交接

更新时间：2026-12-26。分支：`dev`。阶段一已提交（`ca83a55`）；阶段二（可观测性 v2 与 `AppSession`）已实现，改动保留在工作区待审阅。

## 当前任务

基于 v0.14.0 双机约 10.5 天实测数据完成的两阶段改进：

- **阶段一（已提交 `ca83a55`）**：校准全部雨／雪降水显著度标尺、为活动感知新增非全屏 15 分钟离座自然衰减、将 `factual_playlist` 收口为去重排序的 `playlists` 并补充 `layout` 与 `display_count`。
- **阶段二（工作区待审阅）**：抽取 `app/session.py:AppSession` 统一接线 `session_id`；`ProfileManager` 缓存已编译 `SchedulerConfig` 并提供 `get_config()`；新增独立观察者 `core/state/deferral.py:DeferralTracker` 记录防打扰推迟汇总与 RLE 游程；`TrayIcon` 注册 `WM_QUERYENDSESSION`/`WM_ENDSESSION` 响应关机并写出带 `reason` 的 `stop` 事件，`WEExecutor` 将关机中止码降级为警告；精简并消歧 Schedule History（紧凑 JSON、顶层 `config` 含 `season.peaks` 与 `scenes`、`active_scenes_before`/`after`、容量扩至 `7200` 轮、导出后弹窗提醒隐私）；`profile_updated` 补 `tick_id` 与工作／休闲规则数；`Tunalo.Actions` 日志仅输出正概率与可读场景名。

## 改动入口

- 会话与入口：[session.py](../../src/app/session.py)、[main.py](../../src/app/main.py)、[event_logger.py](../../src/app/event_logger.py)
- 配置缓存与摘要：[profile_manager.py](../../src/core/runtime/profile_manager.py)、[runtime_models.py](../../src/configurations/runtime_models.py)、[profile.py](../../src/configurations/profile.py)、[scene.py](../../src/core/models/scene.py)
- 停机与执行：[scheduler.py](../../src/core/runtime/scheduler.py)、[executor.py](../../src/core/runtime/executor.py)、[tray.py](../../src/ui/tray.py)、[i18n.py](../../src/ui/i18n.py)
- 推迟与记录：[deferral.py](../../src/core/state/deferral.py)、[action_events.py](../../src/core/state/action_events.py)、[schedule_history.py (state)](../../src/core/state/schedule_history.py)、[schedule_history.py (ui)](../../src/ui/schedule_history.py)
- 决策记录：[ADR-0004](../../docs/adr/0004-context-salience-and-observation-boundaries.md)、[ADR-0005](../../docs/adr/0005-distribution-driven-execution-and-control-boundaries.md)

## 测试与验证

本轮结果见本会话最后一次 `pytest` / `ruff` 执行输出。未在真实 Windows 注销／关机与 Wallpaper Engine 多屏环境下实机触发 `WM_ENDSESSION` 与弹窗。

## 后续事项

- 审阅并提交阶段二改动。
- 视后续观察决定是否推进「多显示器支持」专项调研。

