# Docs Index

`docs/` 的规格文档按生命周期管理。代码、测试、运行配置和正在推进的活跃规格为一手依据。已完成规格进入归档后，保留为项目记忆和设计背景。进行中的设计讨论单独标明确认范围。

## 文档分工

| 文档                               | 内容                                                                       |
| ---------------------------------- | -------------------------------------------------------------------------- |
| 规格                               | 预期行为、边界条件与验收标准。                                             |
| ADR（`adr/`）                      | 模块边界、依赖方向、方案取舍及理由；修订既有决策时注明对应条款。           |
| [开发文档](DEVELOPMENT.md)         | 本地运行、测试、打包、发布与代码风格的操作入口。                           |
| [Agent 工作区](../agent/README.md) | 当前任务的进度同步、未决问题与 [工作交接](../agent/workspace/handoff.md)。 |

行为和验收变化时更新规格，架构决策变化时更新或新增 ADR。任务推进时，工作区引用相关文档并更新当前状态。

## 架构方案

调整模块划分、职责或依赖方向前，先说明模块职责、依赖方向和关键数据流，并列出涉及的关键接口。

ADR 记录已确定的架构选择及其理由。接口签名、执行步骤与接线细节写入规格或代码，由 ADR 引用。

## 生命周期

| 路径                  | 定位                                           | 管理规则                                                                                                                 |
| --------------------- | ---------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| `DEVELOPMENT.md`      | 常青开发文档：本地运行、测试、打包与代码风格   | 随命令和流程长期维护，不进入规格归档。                                                                                   |
| `docs/*.md`           | 当前规格、进行中的设计讨论与问题列表           | 规格完成后移入 `archived/done/`；废弃后移入 `archived/deprecated/` 或 `archived/outdated/`。问题列表持续更新。         |
| `half-finished/`      | 暂停的规格、研究记录、访谈和未来方向           | 想法仍有价值但不在当前实现路径上时保留在这里。                                                                           |
| `archived/done/`      | 已完成规格和实施记录                           | 完成态历史记录。                                                                                                         |
| `archived/reference/` | 事实参考、POC、外部行为记录                    | 作为参考材料按需引用。                                                                                                   |
| `archived/outdated/`  | 已与当前产品或实现脱节的文档                   | 仅作设计背景，不作为当前依据。                                                                                           |

## 问题列表

| 文档      | 作用                             |
| --------- | -------------------------------- |
| `TODO.md` | 后续小版本的体验与产品改进待办。 |

## Active Specs

当前无进行中的活跃规格。

## 暂停的研究与设计

- [应用内更新选型](half-finished/IN_APP_UPDATE_OPTIONS.md)：2026-11-17 按用户意见暂缓；保留方案比较和待验证范围，尚未确定实施方案。

## 已完成规格与记录

| 文档 | 内容 |
| --- | --- |
| [本地昼夜计算](archived/done/LOCAL_SUN_TIMES_SPEC.md) | 本地日出日落采集、时段输入与历史输出。 |
| [天气更新超时提醒](archived/done/WEATHER_REMINDER_SPEC.md) | WeatherData 采集元数据、tick listener 提醒策略和托盘通知。 |
| [v0.12.0 发布与界面验收](archived/done/V0_12_0_RELEASE.md) | 发布提交与标签、前端修复、构建产物及验证结果。 |
| [日志与历史记录](archived/done/LOGGING_AND_HISTORY_SPEC.md) | 记录职责、调度结果读取、事件字段与验证入口。 |
| [场景选择模型 v2（Evaluator/Signal Seam 与软级联）](archived/done/SELECTION_MODEL_V2_SPEC.md) | 落实 [ADR-0008](adr/0008-policy-signal-seam-and-soft-cascade-selection.md) 的 Seam 契约、零超参软级联 Selector、四类 Evaluator 原生信号与双机实测离线回放验收。 |

## Architecture Decisions

| 文档                                                                         | 作用                                                                 | 状态     |
| ---------------------------------------------------------------------------- | -------------------------------------------------------------------- | -------- |
| [ADR-0001](adr/0001-productization-server-and-profile-editor.md)             | 配置编辑的本地服务端、Profile 所有权、外部集成与桌面窗口边界。       | 部分过时 |
| [ADR-0002](adr/0002-scene-model-rethink-and-neutral-baseline.md)             | 旧匹配心智的溯源、整体模型重审与中立随机基准。                       | Accepted |
| [ADR-0003](adr/0003-scene-probability-budgets-and-preference-cascade.md)     | 同组最大值聚合、偏好级联、召回与排除、变量预算、场景概率及尽力选择。 | 被 ADR-0008 取代 |
| [ADR-0004](adr/0004-context-salience-and-observation-boundaries.md)          | 有符号显著度、有限活动轨迹、季节与时段锚点、天气共同推导及观测边界。 | 部分被 ADR-0008 取代 |
| [ADR-0005](adr/0005-distribution-driven-execution-and-control-boundaries.md) | 分布距离驱动的执行时机、时序与防打扰职责、成功历史和记录边界。       | Accepted |
| [ADR-0006](adr/0006-in-process-events-and-scheduler-consumption.md)          | 原进程内事件管线的决策与弃用原因；现采用显式接口与 tick listener。    | 已弃用 |
| [ADR-0007](adr/0007-config-read-write-separation-and-scheduler-consumption.md) | 配置读写分离、版本化快照读模型 `ConfigReader`、调度器只读消费及核心去 UI 耦合。 | Accepted |
| [ADR-0008](adr/0008-policy-signal-seam-and-soft-cascade-selection.md)        | 领域判断下沉 Policy、拆清贴合／排斥与舞台认领的 Seam，及无阈值两阶段软级联选择。 | Accepted |
| [ADR-0009](adr/0009-non-blocking-profile-and-autosave-settings.md)           | 放宽 Profile 完整性边界实现非阻塞首次启动，并将设置界面转为即时保存与会话撤销栈。 | Accepted |

## Archived: Outdated

这些文档已与当前产品或实现脱节，仅保留为设计背景：

- [PRODUCT_POSITIONING.md](archived/outdated/PRODUCT_POSITIONING.md)：早期产品定位、目标用户与体验判断准则；术语以根目录 `CONTEXT.md` 为准。

## Archived: Reference

这些文档记录背景事实、POC 和推迟的架构方向：

- [API_KEY_FREE_WEATHER_EVALUATION.md](archived/reference/API_KEY_FREE_WEATHER_EVALUATION.md)：免密钥天气服务评估、Open-Meteo 选型依据与本次替换范围。
- [OPENWEATHER_CURRENT_API.md](archived/reference/OPENWEATHER_CURRENT_API.md)：已移除的 OWM 接口及天气代码资料，保留为历史参考。
- [WE_CLI.md](archived/reference/WE_CLI.md)：WE CLI 官方文档快照
- [WE_CLI_POC.md](archived/reference/WE_CLI_POC.md)：WE CLI 实机 POC 验证结果
- [config.json](archived/reference/config.json)：WE 官方配置文件 schema 参考

## 维护规则

- `README.md` 面向用户和发布包读者；实现规格、产品规格和研究记录放在 `docs/`。
- 活跃规格完成后，移动到 `archived/done/` 并同步更新本索引。
- 已完成实现的决策进行文档整理后，可清理重复的讨论和实施中间文档；保留代码与行为验证入口，将尚未完成的工作迁入 TODO，并同步清除旧引用。
