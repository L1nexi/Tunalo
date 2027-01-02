# Repository Guidelines

## 工作意见

本项目大版本号为 0，即允许破坏性变更。若旧接口或旧心智影响新功能实现，以经过确认的目标和设计为主。旧产物是经过认真设计后的成果，在与新功能不冲突时应作为参考。

## 变更记录

用户可感知的行为变化（启动行为、托盘菜单、配置格式、API）记入 `CHANGELOG.md` 的 `[Unreleased]`，用一句话说明用户可见的变化，内部重构、测试和格式化不记。

## 项目结构与模块组织

本项目是面向 Wallpaper Engine 的调度增强用 Windows-only 桌面应用，含核心调度模块、系统托盘入口、本地 API 服务和前端界面。

- `src/app/`：提供应用入口、会话组合根（`session.py:AppSession`）、初始化、日志和版本记录。
- `src/configurations/` 提供用户配置、配置编译、配置持久化和 运行时配置
- `src/core/` 提供调度器核心模块。
- `src/server/` 提供本地 API 服务。
- `src/integrations/` 含 Open-Meteo 天气查询的外部集成
- `src/ui/` 提供系统托盘包装、前端 WebView 窗口，附带国际化、图标资源和历史导出。
- `frontend/` 前端页面，现提供初始配置和运行时设置。
- `config/` 是本机真实运行配置目录，其中的 `profile.json`，可用于真实运行。
- `tests/` 放 pytest 测试。
- `docs/` 的规格按生命周期管理，索引见 `docs/index.md`；本地开发、测试与打包命令见 `docs/DEVELOPMENT.md`。
- `agent/` 保存任务同步和交接信息，入口见 `agent/README.md`。

### 核心架构概述与阅读入口（`engine.schedule()`）

```
Sense:    ContextManager.sense()       # 获取原始上下文信息，并写入统一 Context 对象
Select:   Selector.select()            # 各 Evaluator 根据 Context 产出各维度 Cue 的 Signal，Selector 基于信号、情境（Situation）、匹配配置给出概率分布
Decide:   Controller.decide_action()   # 根据执行模式、场景概率、防打扰条件决定该 tick 行动
Execute:  Actuator.act()               # 根据 Decision 执行 Controller 决策，从场景概率得到目标 Playlist，并调用 WE CLI 进行实际切换
Commit:   SchedulerState.commit()      # 提交当前 tick。
```

`Engine.schedule()` 提供完整的调度流程：sense、select、decide、execute，并返回 `ScheduleResult`。`ConfigStore` 独占 Profile 加载、编译、持久化与版本化只读快照发布；`AppSession` 创建 `ConfigStore`，将其交给 Bottle API、首次启动流程，并以 `ConfigReader` / `scene_name_resolver` 的形式交给 `Scheduler`、历史导出、动作日志与托盘，同时统一装配 `on_profile_published` 语言同步和各类 tick listener。`Scheduler` 只读消费 `ConfigReader` 的快照版本号，并在两个 tick 之间按需将新配置同步到活动 `engine`，编排生命周期、tick、暂停恢复、keep_alive、状态提交和 tick listener 通知。`Actuator` 是纯执行器：接收 `Decision` 做 target selection + CLI 调用。

## 关键模块

以下对 src 目录的关键模块的职责做简要说明。

### configurations/

configurations 处理用户配置 `profile.json` 到运行时模型的编译、配置的持久化存储。

- `profile` 系列文件：定义 Profile Schema 、Store、Compiler。
- `runtime_models.py`：定义调度器的运行时配置 Schema。

### core/

`core/` 是调度器的核心模块，它定义绝大多数调度器运行逻辑。

1. `models`

定义运行时数据模型及契约。

- `scene.py`：定义场景集合 Scenes 和播单绑定 SceneBinding。
- `situation.py`：定义按维度分组的不可变情境 `Situation`。
- `context.py`：定义调度器采集的上下文 `Context` 与相关值对象。
- `selection.py`：定义选择模型，即 Evaluator 和 Select 阶段的数据模型，定义维度（`Dimension`）、四类线索（`Cue`）、信号（`Signal`）和维度评估（`DimensionEvaluation`）。
- `scheduling.py`：定义 Controller 和 Actuator 的数据模型，包括调度器动作、执行模式、时序状态和完整的 `ScheduleResult`。
- `trace.py`：定义 TickTrace，为 ScheduleResult 扩展时间、编号和暂停信息。

2. `evaluators/` 以及 `sensors/`

各自定义 Evaluator 和 Sensor 的协议／基类及具体实现。

3. `runtime/`

最核心的运行时模块，绝大部分业务逻辑都在这里实现。任何对于调度器业务逻辑的讨论、设计、开发和测试都必须在理解 `runtime/` 的基础上进行。具体而言，必须先阅读任务涉及的真实调用链、数据契约和数据流向。

- `config_store.py`：提供 `ConfigStore`、`ConfigSnapshot` 与只读协议 `ConfigReader`，统一管理 Profile 校验、编译、持久化与版本化快照发布。
- `context_manager.py`：提供 `ContextManager`，管理传感器注册、状态导出／恢复与单 tick 上下文采集。
- `selector.py`：提供 `Selector`，负责推动 Evaluator 计算各维度信号并计算场景概率分布。
- `controller.py`：提供 `Controller`，根据执行模式、场景概率、防打扰约束确定本 tick 的 Decision。
- `timing.py`：由 Controller 持有，根据前后两次场景分布的差异度、轮换冷却间隔进行择时评估。
- `disturbance.py`：由 Controller 持有，根据空闲、CPU 和全屏状态评估防打扰条件。
- `actuator.py`：将高层决策 Decision 转换为实际 WE CLI 调用
- `executor.py`： WE CLI 封装，内置 keep_alive 保活
- `engine.py`：持有上述子模块，编排为完整的单次调度流水线。提供原子化配置变更接口，提供 WE 保活的便利方法。
- `scheduler.py`：持有 `Engine`、只读 `ConfigReader` 和 `SchedulerState`。其中，`Engine` 管理具体调度逻辑，并提供初始化和热替换接口；`ConfigReader` 提供版本化运行时配置与场景名查询；`SchedulerState` 用于管理调度器状态。`Scheduler` 协调三者，定义生命周期方法、运行时锁、主循环（tick 间按 `revision` 同步配置）、暂停恢复，以及调度提交后的 tick listener 通知。

1. `state/`

负责调度器运行时状态和持久化输出的管理

- `scheduler.py`：定义调度器的运行时状态，提供状态流转方法。
- `persisted.py`：定义需跨进程持久化的调度器状态。
- `schedule_history.py`：定义最近窗口的调度历史，用于导出分析。
- `deferral.py`：独立观察者 `DeferralTracker`，统计并合并防打扰推迟轮次与阻断游程。
- `action_events.py`：按事件类型记录并导出调度器动作。

### server/

- `app.py`： Bottle 应用组合根与健康检查
- `routes/profile.py|profile_support.py`：业务逻辑路由

## 编码风格与命名约定

src/ 下的生产代码使用完整类型注解。模块、类、函数职责清晰，函数名、变量名自解释，非必要不使用注释。业务异常的函数用 docstring 说明异常类型和触发条件。

产品界面使用 `frontend/` 的 shadcn-vue 组件和语义 token，保持 Vite `base: './'`、URL query locale 和 pywebview 本地加载；引入路由时使用 hash router。

## 补充材料

- `CONTEXT.md`：领域术语，用于校准用词规范
- `docs/DEVELOPMENT.md`：本地运行、测试、打包与代码风格的操作入口
