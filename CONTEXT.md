# 上下文感知壁纸调度

本上下文描述 Scheduler 如何根据用户处境形成场景选择，并通过 Wallpaper Engine 播单呈现。这里只记录本项目特有且容易混淆的概念；代码组件和架构见 `AGENTS.md`。

## 调度

**Scheduler**:
持续推进 Tick、决定何时切换到哪个场景池的主体。
_可接受别名_: 调度器
_避免使用_: Engine

**Tick**:
Scheduler 的逻辑时间单位，表示一个调度时间间隔。
_避免使用_: TickTrace、Action

**Cached Distribution**:
最近一次成功执行所采用的完整场景选择分布，是衡量当前推荐变化的跨 Tick 参照。
_可接受别名_: 成功分布缓存、Scheduler Memory
_避免使用_: 上个 Tick 的分布、已抽中的场景

**Active Scenes**:
Cached Distribution 中具有正选择概率的场景池，即当前生效的场景池。
_可接受别名_: 活跃场景、`active_scenes`
_避免使用_: Cached Scenes、当前播单、已抽中的场景

## 语义

**Context**:
一个 Tick 中用于形成壁纸语义和控制判断的观测集合。

**Policy**:
从当前观测与必要近期轨迹推出各语义项有符号显著度的证据来源，表达支持或违和；它独立于用户偏好和场景目录。
_避免使用_: Blocker、Control Directive

**Salience**:
当前观测与必要近期轨迹对某个语义项的支持或违和程度。正向表示支持，零表示中性或不存在，负向表示反向。
_可接受别名_: 显著度
_避免使用_: Intensity

**Context Variable**:
承载一类上下文信息的粗变量，例如天气、活动、时段、季节。用户可以表达这些变量之间的响应偏好。
_可接受别名_: 上下文变量、粗变量

**Semantic Item**:
上下文变量下可以被支持或反向的具体语义，例如雨、工作（`work`）、娱乐（`leisure`）、白天、夏季。
_可接受别名_: 语义项
_避免使用_: Context Variable

**Preference Tier**:
用户显式指定、具有同等偏好地位的上下文变量集合。多个层级按偏好程度排列，用于级联寻找可响应的上下文。
_可接受别名_: 偏好层级

**Variable Budget**:
用于响应某个上下文变量的选择机会份额，适用于显式偏好和尽力选择。它描述概率的来源；一个场景可以承接多个来源，因此来源预算不等于最终场景覆盖。
_可接受别名_: 变量预算、来源预算
_避免使用_: 场景概率、Policy 权重

**OTHER**:
未识别或未观察到明确方向的活动。它是活动轨迹中的零方向，不是场景可关联的语义项。
_可接受别名_: 游移
_避免使用_: Idle、空闲、娱乐

## 场景

**Scene**:
用户定义的壁纸语义角色，拥有独立身份、名称和语义关联，可由预设创建。
_可接受别名_: 场景
_避免使用_: Playlist

**Scene Preset**:
产品提供的场景创建模板，按情境分组；添加后成为可独立编辑的 Scene。
_可接受别名_: 场景预设

**Scene Semantic Association**:
Scene 与一个或多个语义项的关联，表达该场景适合响应的情境。
_可接受别名_: 场景语义关联、语义关联
_避免使用_: SceneBinding、播单标签

**Scenes**:
由零个或多个 Scene 身份组成的场景池，是调度判断和对外呈现的基本单位。
_可接受别名_: 场景集合、场景池
_避免使用_: Playlists

**Selection**:
当前上下文下各 Scene 的完整选择概率分布，以及本次选择所依据的显著度和来源。它表达选择机会，尚未抽取具体 Scene。
_可接受别名_: 场景选择结果
_避免使用_: Similarity、相似度、采样结果

## Wallpaper Engine 边界

以下概念位于对接 Wallpaper Engine 的翻译层。调度内部只以 Scenes 推理，Playlist 只在执行和观测边界出现。

**SceneBinding**:
一个已启用 Scene 与一个具名 Playlist 的绑定，表达用户希望该场景呈现的画面。多个 Scene 可以绑定同一个 Playlist；未绑定的 Scene 不参与调度。
_可接受别名_: 场景播单绑定
_避免使用_: Scene、Playlist

**Scene Lowering**:
执行时按本次 Selection 的概率抽取一个 Scene，再找到其绑定 Playlist 的过程。同播单的不同 Scene 保留身份和概率，播单大小不改变选择机会。
_可接受别名_: lowering
_避免使用_: matching

**Playlist**:
Wallpaper Engine 中的单个具名播单，是外部观测结果或 lowering 目标。
_可接受别名_: 播单
_避免使用_: Scene、Scenes

**Factual Playlist Status**:
从 Wallpaper Engine 读到的实际播放状态：正在播放某个播单、未播放任何播单、无法读取，或同时存在多个播单。未播放任何播单时，Scheduler 进入恢复流程。
_可接受别名_: 实际播单状态、`FactualPlaylistStatus`
_避免使用_: Active Scenes

## 诊断记录

**Schedule History**:
近期、仅在内存中有界保留的逐 Tick 调度记录，通过托盘导出，用于解释 Scheduler 的近期判断。
_可接受别名_: 调度记录、近期调度记录
_避免使用_: Event Log、Tick History

**Event Log**:
持久化保存启动、暂停、播单变化和执行失败等稀疏运行事件的记录，不包含每个 Tick 的完整过程。
_避免使用_: Schedule History
