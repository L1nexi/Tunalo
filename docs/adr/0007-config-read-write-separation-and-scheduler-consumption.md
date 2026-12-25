---
status: accepted
date: 2026-12-26
---

# ADR-0007：配置读写分离与调度器只读消费模型

## 状态

已接受（2026-12-26）。取代 [ADR-0001](0001-productization-server-and-profile-editor.md) 第 2 条中「`PUT /api/profile` 同步等待调度器应用结果」与第 3 条中「调度线程通过应用队列处理更新」的约定。

## 背景

沿用 ADR-0001 的设计时，Profile 写入必须借道调度线程执行，导致以下结构性问题：

- **双写路径与反向耦合**：原 `ProfileManager`（现重命名为 `ConfigStore`）同时维护首次创建（`compile → Engine.validate_config → persist`）与运行时更新（`Queue + Future` 等待 `Scheduler._run_loop` 调 `process_pending(engine)`）两套写管线；`ProfileManager` 反向依赖 `Engine`，`Scheduler` 反向开关 `accept_updates` / `reject_updates`。
- **多余的校验与跨层泄漏**：`Engine.validate_config` 实际仅补了 `os.path.isfile(we_path)` 这一个配置层缺口，其余约束已由 Pydantic 与编译器覆盖；`Engine.install_replacement` 内调用 `set_language`，使 `core/` 对 `ui/` 产生唯一一条反向依赖。
- **读侧透传与装配不对称**：为读取配置元数据（场景名、摘要），调用链被迫穿过 `TrayIcon → Scheduler → Engine → config`；`ActionEventWriter` 为复用 `Scheduler.get_scene_name` 而硬编码在 `Scheduler.__init__` 中。
- **测试成本高**：验证 HTTP `PUT /api/profile` 必须构造真实 `Engine` 并启动后台轮询线程。

## 决策

1. **轻量级读写分离（版本化快照）**：
   - 写侧由 `ConfigStore`（`src/core/runtime/config_store.py`）独占，在 `_write_lock` 内执行统一的同步两阶段管线 `compile → persist`（前置校验 Wallpaper Engine 可执行文件与配置存在性），成功后原子发布递增 `revision` 的不可变快照 `_PublishedProfile(revision, profile, config)`。
   - 读侧抽象为 `ConfigReader` 协议（`revision`、`get_config()`、`get_config_snapshot()`、`get_scene_name()`），仅持有 `_snapshot_lock` 读取快照，不被写侧磁盘 I/O 或探测阻塞。
   - 移除 `_commands` 队列、`Future`、`accept_updates` / `reject_updates`、`process_pending(engine)`、`ProfileApplyTimeout` 与 `ProfileApplyUnavailable`；`ProfileApplyFailed.stage` 收窄为 `compile | persist`。

2. **配置校验收归配置层**：
   - `ConfigStore._compile` 负责校验 Wallpaper Engine 可执行文件与 `config.json` 可读性；`ActivityMatcherConfig` 通过 Pydantic validator 校验正则模式。
   - 删除 `Engine.validate_config`，彻底切断 `ConfigStore → Engine` 依赖。

3. **Scheduler 退化为纯配置读者**：
   - `Scheduler` 只接收 `ConfigReader`，在 `initialize()` 时读取初始快照并记录 `_applied_revision`；在每轮 tick 开头对比 `revision`（快路径仅比较两个整数），仅在变更时执行 `prepare_replacement` / `install_replacement` 并写入 `profile_updated`。
   - 若未来某次状态迁移意外失败，`Scheduler` 记录错误并降级为按新配置重建 `Engine`，避免永久卡在旧版本。
   - `get_pause_remaining()` 保留在 `Scheduler` 并以 `_state_lock` 保护；新增只读属性 `stopping` 避免 UI 直接访问 `stop_event`。

4. **UI 副作用与观察者归位组合根**：
   - 从 `Engine` 和 `SchedulerConfig` 移除 `language` 及 `set_language` 调用，`core/` 对 `ui/` 零依赖。
   - `AppSession` 通过 `ConfigStore(..., on_profile_published=...)` 在锁外同步 `set_language(profile.language)`（监听异常仅记录日志，不回滚已提交快照），并统一装配 `ActionEventWriter`、`ScheduleHistoryStore`、`WeatherReminder` 与 `TrayIcon`（注入 `scene_name_resolver`）。

5. **HTTP 语义调整**：
   - `PUT /api/profile` 在编译、落盘并发布快照后即返回 `200`，不再等待调度线程应用完成，并移除 `503 profile_apply_timeout`、`503 profile_apply_unavailable` 与 `prepare` 错误阶段；未初始化时返回 `404 profile_not_found`。

## 考虑的替代方案

### 维持同步等待调度线程应用队列

- 优点：`PUT /api/profile` 返回时可保证 `Engine` 已完成切换。
- 缺点：保留双写路径、跨线程队列超时与 `ProfileManager ↔ Scheduler ↔ Engine` 循环依赖；任一 tick 抖动即导致保存报 `503`。
- 拒绝原因：所有影响合法性的检查在配置层即可完成，实测 `export_state` / `import_state` 仅为内存缓存拷贝，强同步队列付出的复杂度远大于收益。

### 恢复进程内事件总线（ADR-0006）

- 优点：发布者与消费者进一步解耦。
- 缺点：重新引入通道生命周期、批次时序与测试隔离成本。
- 拒绝原因：遵循 [ADR-0006](0006-in-process-events-and-scheduler-consumption.md) 的弃用结论，单调递增 `revision` + 显式观察者已足够简洁可靠。

### 将场景可读名写入 `TickTrace`

- 优点：托盘和日志无需查表。
- 缺点：场景改名后历史与托盘仍显示旧名，并在 7200 轮历史中冗余存储展示字段，污染核心模型。
- 拒绝原因：`scene_id → name` 属于展示元数据，应直接从 `ConfigReader` 读取最新值。

## 后果

### 积极方面

- 核心依赖收敛为单向无环图：`configurations/ ← ConfigStore(ConfigReader) ← Scheduler → Engine`，且 `core/` 对 `ui/` 零依赖。
- 首次创建与运行时替换共用同一条 `compile → persist → publish` 管线。
- 本地 API 测试不再需要构造 `Engine` 或启动后台轮询线程。
- 用户保存语言或场景名后立即生效，保存不再因 tick 耗时而超时失败。

### 消极方面

- `PUT /api/profile` 从强同步切换改为最终一致（≤ 1 个 tick，约 1 秒内收敛）。
- 存在极短收敛窗口：刚保存后 `GET /api/profile` 和托盘已读到 `rev+1`，而上一轮 `last_tick_trace` 仍来自 `rev`（已由 `scene_removed` 兜底）。

### 风险

- 1 秒内连续两次快速保存时，`Scheduler` 会直接跳至最新 `revision` 并只写一条 `profile_updated`；这符合最终状态收敛语义，但中间瞬态版本不会单独触发一次切换。

## 相关决策

- [ADR-0001](0001-productization-server-and-profile-editor.md)：本决策取代其第 2、3 条中关于同步等待应用结果与调度线程应用队列的条款。
- [ADR-0006](0006-in-process-events-and-scheduler-consumption.md)：延续显式接口与组合根装配、不引入共享事件总线的原则。
