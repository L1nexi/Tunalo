# 工作交接

更新时间：2026-12-13。分支：`dev`。可观测性补强按三个 commit 交付，随后一个 commit 移除了遗留的本地接口，每个都经用户审阅后提交。之后两个 commit 完成用户审阅时提出的整理，同样经用户审阅后提交。

## 当前任务

可观测性补强。对本机 v0.13.0 在 2026 年 12 月的运行日志诊断后，发现若干调度行为缺少解释所需的记录字段。本轮先补齐记录，后续再推进调度阈值与模型调参。记录字段已全部补齐。

审阅时提出的整理正在推进：托盘导出的接线重构已完成，随包含本文件的提交交付；Tick History 契约的去接口化是下一步，范围已与用户确认。

对应提交：`3b456ef` 补核心模型与运行事实，`fb09853` 补 Event Log 与运行日志，`733f983` 补 Tick History 契约与导出，`54929a3` 移除遗留的本地接口。

## 本轮完成

- 调度结果（`3b456ef`）：[scheduling.py](../../src/core/models/scheduling.py) 的 `ScheduleResult` 以 `mode_evaluation` 取代 `mode`，同时携带 Wallpaper Engine 实际播放状态；`ActionResult` 带失败错误码，`Selection` 带各上下文变量的预算份额，`ActivityDetails` 带活动窗口内各类别的观测槽数。
- Event Log 与运行日志（`fb09853`）：`start` 事件带版本号和脱敏后的运行配置，配置热更新后写 `profile_updated` 事件；场景应用的成功与失败事件共用一组字段，带场景池、选择依据、择时、防打扰、天气和实际播放状态，失败时带错误码。启动日志带版本号，天气更新超时发出通知时写一条警告。入口见 [action_events.py](../../src/core/state/action_events.py)、[scheduler.py](../../src/core/runtime/scheduler.py) 和 [runtime_models.py](../../src/configurations/runtime_models.py)。
- Tick History（`733f983`）：托盘导出带版本号和场景目录，每轮补充实际播放状态、失败原因、变量预算份额、活动观测计数、天气最近成功时间和定时暂停截止时间。入口见 [tick_history.py](../../src/ui/tick_history.py) 和 [tick_history_export.py](../../src/ui/tick_history_export.py)。
- 本地接口（`54929a3`）：`GET /api/tick-history` 已移除。它是早期 GUI 结构的遗留，前端和托盘都不调用，请求它现在返回 404。`build_api_app` 只接收 `ProfileManager`，`TickHistoryStore.read_window()` 不再接受条数。
- 托盘导出接线（本提交）：导出由 `TickHistoryExporter` 承担，应用入口只构造它并把 `export` 交给托盘，不再用 lambda 拼导出目录和取场景目录。场景目录改由 `Profile.scene_catalog()` 给出，条目是 `core/models/scene.py` 的 `SceneCatalogEntry`，导出契约直接使用这个类型；UI 契约模块不再解构 Profile 的场景字段。导出文件的位置、文件名和内容不变。入口见 [tick_history_export.py](../../src/ui/tick_history_export.py) 和 [profile.py](../../src/configurations/profile.py)。

三类记录都不写入本机 Wallpaper Engine 配置路径、经纬度和天气来源指纹。本轮按用户意见不新增规格；归档的[日志与历史记录规格](../../docs/archived/done/LOGGING_AND_HISTORY_SPEC.md) 没有随本轮更新，其中事件字段以代码和测试为准。

## 测试与验证

- `.\scripts\test.ps1 -q`：457 项通过，14 项调参集成测试默认不选入。
- `.\.venv\Scripts\python.exe -m ruff check .`：通过。
- `.\.venv\Scripts\python.exe -m ruff format --check .`：105 个 Python 文件已格式化。

未在真实 Wallpaper Engine 上运行，也未启动完整应用。执行错误码、事件写入、新字段和托盘导出只在测试里经过真实调度循环、事件文件、真实的 `ProfileManager` 和导出文件验证；应用入口里把 `export` 接到托盘的那一行和 `main()` 的启动日志一行没有测试覆盖。

## 后续事项

- Tick History 契约去接口化，范围已确认，单独一个 commit：键名改为下划线并去掉别名机制，场景和播单的引用包装改为字符串，显著度和场景概率改为字典，删除 `live_tick_id`、无调用方的 `build_tick_snapshot()` 和不再起作用的脱敏函数。
- 用新字段重新诊断 2026 年 12 月的调度行为，再推进调度阈值与模型调参。
- Tick History 的场景目录取自当前 Profile。配置变更后，历史轮次里已删除的场景 ID 没有目录项。
