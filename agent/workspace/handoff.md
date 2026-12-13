# 工作交接

更新时间：2026-12-13。分支：`dev`。可观测性补强按三个 commit 交付，随后一个 commit 移除了遗留的本地接口，之后三个 commit 完成用户审阅时提出的整理，每个都经用户审阅后提交。

## 当前任务

可观测性补强。对本机 v0.13.0 在 2026 年 12 月的运行日志诊断后，发现若干调度行为缺少解释所需的记录字段。本轮先补齐记录，后续再推进调度阈值与模型调参。记录字段已全部补齐，审阅时提出的整理也已完成，没有仍在推进的工作，没有未提交改动。

对应提交：`3b456ef` 补核心模型与运行事实，`fb09853` 补 Event Log 与运行日志，`733f983` 补调度历史（当时称 Tick History）的契约与导出，`54929a3` 移除遗留的本地接口，`4f2b3cf` 托盘导出接线重构，`b9d8447` 调度历史契约去接口化；调度历史模块的合并与改名随包含本文件的提交交付。

## 本轮完成

- 调度结果（`3b456ef`）：[scheduling.py](../../src/core/models/scheduling.py) 的 `ScheduleResult` 以 `mode_evaluation` 取代 `mode`，同时携带 Wallpaper Engine 实际播放状态；`ActionResult` 带失败错误码，`Selection` 带各上下文变量的预算份额，`ActivityDetails` 带活动窗口内各类别的观测槽数。
- Event Log 与运行日志（`fb09853`）：`start` 事件带版本号和脱敏后的运行配置，配置热更新后写 `profile_updated` 事件；场景应用的成功与失败事件共用一组字段，带场景池、选择依据、择时、防打扰、天气和实际播放状态，失败时带错误码。启动日志带版本号，天气更新超时发出通知时写一条警告。入口见 [action_events.py](../../src/core/state/action_events.py)、[scheduler.py](../../src/core/runtime/scheduler.py) 和 [runtime_models.py](../../src/configurations/runtime_models.py)。
- 调度历史（`733f983`）：托盘导出带版本号和场景目录，每轮补充实际播放状态、失败原因、变量预算份额、活动观测计数、天气最近成功时间和定时暂停截止时间。入口见 [schedule_history.py](../../src/ui/schedule_history.py)。
- 本地接口（`54929a3`）：`GET /api/tick-history` 已移除。它是早期 GUI 结构的遗留，前端和托盘都不调用，请求它现在返回 404。`build_api_app` 只接收 `ProfileManager`。
- 托盘导出接线（`4f2b3cf`）：导出由 `ScheduleHistoryExporter` 承担，应用入口只构造它并把 `export` 交给托盘，不再用 lambda 拼导出目录和取场景目录。场景目录改由 `Profile.scene_catalog()` 给出，条目是 `core/models/scene.py` 的 `SceneCatalogEntry`，导出契约直接使用这个类型；导出模块不再解构 Profile 的场景字段。入口见 [schedule_history.py](../../src/ui/schedule_history.py) 和 [profile.py](../../src/configurations/profile.py)。
- 调度历史契约去接口化（`b9d8447`）：本地接口删除后，导出文件是这份契约的唯一产物，于是去掉只为接口和前端存在的东西。键名由 camelCase 改为下划线，与 `profile.json` 和 Event Log 一致；场景和播单的引用包装改为字符串，显著度和场景概率由对象列表改为按大小排列的字典，扁平形式与 Event Log 相同（Event Log 不排序，概率的键名仍是 `probabilities`）；删除恒等于最后一轮编号的 `live_tick_id`、无调用方的 `build_tick_snapshot()` 和不再起作用的脱敏函数；HTTP 接口时期的类名改掉。每轮内容的组织没有改：`summary` 块、`has_event` 和 `summary`、`sense`、`think`、`act` 四个分块保留。入口见 [schedule_history.py](../../src/ui/schedule_history.py)。
- 调度历史模块合并与改名（本提交）：“按 tick 记录”是实时 dashboard 时期的需求，现在调度历史只用于导出诊断，名字不再绑定 tick，改用用户可见措辞里已经在用的 Schedule History。`ui/tick_history.py` 和 `ui/tick_history_export.py` 合并为 [schedule_history.py](../../src/ui/schedule_history.py)，文档构造并入 `ScheduleHistoryExporter.export()`；`core/state/tick_history.py` 改为 [schedule_history.py](../../src/core/state/schedule_history.py)，类名 `ScheduleHistoryStore`；托盘钩子和文案键随之改名，文案不变。导出位置改为 `<data_dir>/schedule-history/schedule-history-<UTC 时间戳>.json`，已导出的旧文件不迁移。仍带 tick 的名字（`TickTrace`、`tick_id`、`TickSnapshotDto`、`map_tick_snapshot`、`add_tick_listener`、导出里的 `ticks` 键）指调度器的一轮，予以保留。

三类记录都不写入本机 Wallpaper Engine 配置路径、经纬度和天气来源指纹。调度历史靠导出模型的字段选择做到这一点，没有另行脱敏的步骤。[ADR-0005](../../docs/adr/0005-distribution-driven-execution-and-control-boundaries.md) 原先把归档的[日志与历史记录规格](../../docs/archived/done/LOGGING_AND_HISTORY_SPEC.md) 指为记录字段与接口的出处，现已改为指向代码。本轮按用户意见不新增规格，归档规格本身没有更新；其中事件字段和导出入口以代码和测试为准。术语 Schedule History 见 [CONTEXT.md](../../CONTEXT.md)。

## 测试与验证

- `.\.venv\Scripts\python.exe -m pytest -q`：457 项通过，14 项调参集成测试默认不选入。
- `.\.venv\Scripts\python.exe -m ruff check .`：通过。
- `.\.venv\Scripts\python.exe -m ruff format --check .`：104 个 Python 文件已格式化。

未在真实 Wallpaper Engine 上运行，也未启动完整应用。执行错误码、事件写入、新字段和托盘导出只在测试里经过真实调度循环、事件文件、真实的 `ProfileManager` 和导出文件验证；应用入口里把 `export` 接到托盘的那一行和 `main()` 的启动日志一行没有测试覆盖。

## 后续事项

- 用新字段重新诊断 2026 年 12 月的调度行为，再推进调度阈值与模型调参。诊断要用去接口化之后导出的文件，旧文件与新文件的键名和形状不同。
- 调度历史的场景目录取自当前 Profile。配置变更后，历史轮次里已删除的场景 ID 没有目录项。
- 调度历史每轮内容的组织是否调整，等拿真实导出文件做过诊断后再定。
