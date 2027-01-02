# Changelog

All notable changes to Tunalo are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

`v0.9.0` 至 `v0.11.0` 按开发里程碑补记，日期对应各阶段收尾提交的作者日期。

---

## [Unreleased]

### Changed

- 外部配置与本地 HTTP API 的经纬度校验统一拒绝布尔值与字符串，仅接受数值；本地 API 的 `Content-Type` 检查改为按媒体类型匹配 `application/json`（兼容 `; charset=utf-8` 等参数）。

### Fixed

- 修复设置窗口标题未随 `--locale` 参数切换语言的问题。

## [0.16.0] - 2027-01-01

### Changed

- **现代桌面设置界面与即时保存（Catppuccin Latte / Mocha）**：整体重写设置前端，采用微冷紫石板灰的 Catppuccin 明暗双主题、紧凑分组侧栏、居中水平分组设置行与统一细描边控件；移除日常设置中的「查看配置草稿」页面与底部常驻「保存并应用」栏，常规改动即时生效，坐标与等待时间失焦或按 `Ctrl+S` 验证生效，支持输入框外 `Ctrl+Z` / `Ctrl+Shift+Z`（`Ctrl+Y`）30 步撤销与重做，并清理各页面重复状态提示与冗余 Toast。
- **非阻塞首次启动与聚光灯引导（破坏性变更）**：放宽 Profile v5 校验允许空场景／空常驻与空天气坐标，并移除无用的 `weather.location.name` 字段（旧 `profile.json` 若含该字段需删除）；首次启动自动探测 `wallpaper64.exe` 成功即直接入驻托盘并打开带 3 步可跳过聚光灯的设置窗口，仅在探测失败时停在最小路径选择界面。
- **场景级联菜单、水平行内编辑与偏好流**：「添加场景」改为悬停级联子菜单（单点收起、按住 `Ctrl` 连续多选）与 4 行水平原地编辑并附实时条件预览，取消常驻复选框并升级播单选择器为打字 + `Enter`/`Tab` 补全；常驻页新增分段占比条与一键「缩放到 100%」；情境偏好改为从左到右水平级联槽位并支持拖拽与点击菜单调整；防打扰移除总预设行，改为 3 行带常用建议值的直接输入。
- **连接设置与活动识别优化**：移除 IP 估算经纬度（`/api/location-estimates`）与「打开地图」外链，改为 `ⓘ` 用途说明；拆分 `POST /api/wallpaper-engine/detections` 与 `POST /api/wallpaper-engine/playlist-scans`，显式区分「验证」与「从 Steam 检测」；活动识别改为单列水平布局，重构应用组快速导入为 6 组（开发工具、AI 与 Agent、办公工具、社交沟通、多媒体、游戏平台）并移除带进程名应用的冗余窗口标题关键词。
- **领域术语统一**：全站中英文文案对齐 `CONTEXT.md`（`leisure` 统一为「休闲」，统一使用「时段」「播单」「情境」「线索」）。

## [0.15.1] - 2026-12-28

### Added

- **常驻播单（Evergreen）**：在「场景绑定」页新增独立的常驻播单页签，可为任意播单指定 1%–100% 的固定占比，支持与情境场景共存或单独使用；情境层无可用场景时由常驻播单按比例平滑接管。

## [0.15.0] - 2026-12-28

### Changed

- **场景匹配与偏好模型**：改为无全局阈值的软级联选择，高优偏好按情境明显程度柔和承接桌面份额，不再非零即百锁死下层场景；明显违和场景继续严格排除。
- **降水感知与跨重启延续**：毛毛雨与小雪等轻降水即可温和参与桌面切换，连续多日降水时随持续时长温和回落并在雨势明显增强时恢复鲜活，降水持续状态跨重启保留。
- **活动惯性与离座衰减**：工作与休闲识别改为二阶惯性平滑，短时切窗不再引起频繁反复且工作期严格排除休闲；非全屏且连续 15 分钟无键鼠输入时自然衰减回中性，全屏观影不受影响。
- **配置格式与调度记录（破坏性变更）**：Profile 升为第 5 版，场景字段 `associations` 改为 `situation`（不自动迁移旧版 v4 配置）；事件日志与近期调度记录同步输出 `signals`、`dimension_budgets` 与 `situation`，移除原 `salience`、`selected_tier` 与 `sources`。
- **实际播单探测记录（破坏性变更）**：事件日志与近期调度记录的 `factual_playlist` 以去重排序列表 `playlists` 取代原单值字段 `playlist`，并新增 `layout` 与 `display_count` 字段，便于在多播单冲突时查看完整探测结果。
- **关机／注销停机记录**：响应 Windows 会话结束消息，避免托盘阻塞关机并补记带退出原因（`user_quit` / `os_shutdown` / `app_exit`）的 `stop` 事件；关机阶段被系统中止的 Wallpaper Engine 命令降级为警告日志。
- **事件日志与运行日志（破坏性变更）**：每次启动生成统一 `session_id` 写入运行日志、事件日志每条记录顶层和近期调度记录顶层；`profile_updated` 补充 `tick_id` 与工作／休闲规则数；配置摘要补充 `season.peaks`；动作事件的 `disturbance` 新增推迟汇总与阻断游程 `deferral`；运行日志中的场景执行结果仅输出正概率场景与可读场景名。
- **近期调度记录（破坏性变更）**：内存保留容量扩至 `7200` 轮（约 2 小时）；导出改为紧凑 JSON，顶层以 `config` 统一承载配置摘要与场景目录（并含 `session_id` 与 `exported_at`）；单轮去除 `summary`、`policies` 与 `controller` 嵌套及重复／零概率字段，将两处同名 `active_scenes` 消歧为 `active_scenes_before` 与 `active_scenes_after`；导出成功后先弹窗提示文件包含前台窗口标题与进程名，再打开文件。
- **配置保存语义（破坏性变更）**：`PUT /api/profile` 改为在编译、校验与落盘完成后立即返回并发布新配置，调度器于下一轮 tick（约 1 秒内）自动收敛；移除 `profile_apply_timeout`、`profile_apply_unavailable` 与 `prepare` 错误阶段，语言变更在保存后立即生效。

### Removed

- **旧调参工具**：移除面向旧版匹配模型的网格扫描与热力图脚本（`tools/tuning/`）及对应开发期绘图依赖。

## [0.14.0] - 2026-12-14

### Changed

- **托盘菜单**：「当前活跃」「当前匹配」按概率从高到低列出最多三个场景，超出部分显示为 `+N`（如「工作 · 冬季 · 夜晚 +2」），过长的场景名会截断；「应用匹配」改为「应用当前匹配」，不再重复场景列表。
- **事件日志（破坏性变更）**：启动事件带版本号和脱敏后的运行配置，配置热更新后新增 `profile_updated` 事件；场景应用的成功与失败事件改用同一组字段，补充活跃与候选场景池、选择依据、择时、防打扰、天气和 Wallpaper Engine 实际播放状态，失败时带错误码；`scenes_from`、`scenes_to`、`matched_scenes` 字段移除。
- **近期调度记录（破坏性变更）**：托盘导出新增版本号和场景目录，每轮补充 Wallpaper Engine 实际播放状态、失败原因、各上下文变量的预算份额、活动窗口观测计数、天气最近成功时间和定时暂停截止时间；本地接口 `GET /api/tick-history` 已移除，近期调度记录只通过托盘导出读取；导出文件的键名改为下划线写法，场景和播单直接写出 ID 与名称，显著度与场景概率写成按大小排列的字典，扁平形式与事件日志相同；顶层字段 `liveTickId` 移除；导出文件改存到 `data/schedule-history/`。
- **运行日志**：启动时记录版本号，天气更新超时发出通知时写入一条警告。

### Fixed

- **天气更新提醒**：系统休眠或进程被挂起期间不再计入连续未更新时长，回到电脑后不会因为这段时间收到误报的天气更新超时提醒；通知文案固定为两小时。

## [0.13.1] - 2026-11-17

### Added

- **开机启动**：设置窗口新增「应用设置」页，可即时开启或关闭当前用户的 Windows 登录启动，启动后静默进入托盘。

### Changed

- **天气连接测试**：测试成功后显示本次获取的天气类型，天气服务页与配置检查页同步展示。
- **设置页导航**：从应用设置进入配置检查后，「返回设置」回到实际来源页面。
- **应用设置**：首次设置期间也能打开「应用设置」页修改开机启动，不再只在保存过配置后出现；该页在首次设置中保留「查看配置草稿」入口。

## [0.13.0] - 2026-11-16

### Changed

- **调度记录**：动作事件与近期调度记录补充执行模式，动作事件附带对应轮次、失败时的选中场景与目标播单，运行日志统一记录场景应用的执行结果。
- **天气服务**：完全改用 Open-Meteo，填写或估算坐标后即可测试连接，移除 API Key 配置和申请指引。天气强度沿用既有标尺；Open-Meteo 集成把 WMO 天气码归类为天气类型，`WeatherPolicy` 只按天气类型解释显著度。
- **配置格式（破坏性变更）**：Profile 升为第 4 版，天气配置只保留地点。旧版配置直接拒绝读取，不提供格式转换。
- **单实例运行**：按当前 Windows 登录会话只允许一个托盘实例，重复启动时直接退出，避免两个调度器同时驱动 Wallpaper Engine 并互相覆盖配置。

## [0.12.0] - 2026-11-09

感知补全与发布收尾。

### Added

- **本地昼夜计算**：按配置地点和本地日期计算日出日落，启动及离线时均可判断昼夜。
- **天气更新超时提醒**：天气连续两小时未成功更新时通过托盘提醒；恢复更新后重置提醒状态。

### Changed

- **设置页布局**：收紧场景绑定与防打扰选项的布局，统一展开控件和选中状态；底栏仅在正文溢出时显示分隔线，并补齐中英文帮助说明。
- **预设分类与底栏按钮**：预设分类间距统一，“时间与活动”改为“时间 x 活动”；底部取消和关闭按钮改为描边样式。
- **配置检查与优先级**：检查页优先显示待处理事项；优先级排序与未指定情境分区呈现，保留拖动、菜单和键盘调整方式。
- **发布包构建**：附带 CHANGELOG，支持 `--no-pause` 免按键构建；依赖安装、前端构建、清理、打包或附带文件复制失败时返回非零退出码。打包时排除调参专用的 NumPy 和 Matplotlib。

### Fixed

- 调度退出时等待当前执行与通知完成后再保存状态；重复恢复操作不再写入重复事件。
- 原生窗口关闭、Esc 和场景弹窗关闭共用草稿保护，正确处理主页面与弹窗同时修改的情况，并在继续编辑时恢复焦点。
- 播单改名、删除或清空后，检查页准确标出失效绑定，并可定位对应场景；全部播单不可用时仍可定位。
- 天气密钥实际编辑并离开输入框后提供必填提示；切换设置项保留反馈，补全密钥后即时清除。

### Removed

- 移除“季节与天气”分类及其四个预设。已经添加的场景仍可编辑和使用。

## [0.11.0] - 2026-10-24

自定义场景与外观偏好保存。

### Added

- **自定义场景**：支持创建和编辑场景名称、情境关联及播单；添加后的预设也可独立修改。
- **同组多选关联**：同一场景可关联某个情境变量的多个语义项，例如同时适用于雨天或雪天；不同变量仍可组合表达场景。
- **场景编辑工作区**：提供分组预设、批量添加、搜索、批量绑定播单和移除撤销；自定义场景与预设共用编辑、校验和保存流程。
- **概率日志**：记录随机种子和场景选择概率，便于分析一次运行中的选择结果。

### Changed

- **场景定义随配置保存**：每个场景以稳定标识保存名称、关联和播单，配置可直接定义可用场景集合。
- **独立保存外观**：通过原生桥接将外观偏好保存到 `data/appearance.json`，选择后即时生效；放弃 Profile 修改仍保留外观选择，关闭窗口前等待保存完成。读写失败时提供提示并允许重试。
- **源码组织**：应用源码迁入 `src/`，测试按对应模块分组，设置前端按功能目录组织并拆分编辑流程。

### Fixed

- 从托盘聚焦已有设置窗口时只还原最小化窗口，保留最大化状态。

### Breaking Changes

- Profile 从第 2 版升至第 3 版。`scenes` 从“内置场景标识到播单名”的映射改为“稳定标识到场景对象”的映射，对象包含名称、分组语义关联和播单。
- 第 2 版配置不会自动迁移，升级前需备份原配置并重新建立 Profile。

## [0.10.0] - 2026-10-19

场景选择与执行模型重建。

### Added

- **情境优先级**：可将天气、活动、时段和季节分层排序，同层并列；空偏好和显式偏好穷尽时均可尽力选择。
- **活动规则导入**：提供常用应用组，可选择归入工作或休闲，导入后仍可逐项编辑进程与窗口标题规则。
- **配置版本提示**：加载不兼容的 Profile 时，启动错误明确显示当前版本、支持版本和配置路径。
- **天气代理配置**：启动时加载应用目录的 `.env`，可通过其中的代理环境变量配置天气请求；发布包附带 `.env.example`。

### Changed

- **场景概率模型**：各策略独立计算情境的支持或反对程度，形成有正负号的显著度。选择时先排除明显违和的场景，再沿用户偏好寻找可响应的层级；先给有效情境来源分配概率，再分给各来源关联的场景。
- **近期活动判断**：根据最近约十分钟的前台应用与窗口标题轨迹判断工作或休闲，逐步降低旧观测的影响；未识别的活动按中性处理。
- **时段与季节**：调整显著度曲线及阈值，保留正负对称和周期连续；白天、夜晚覆盖较宽，黎明、夕阳覆盖较短。
- **天气语义**：统一构建晴朗、阴天、雨和雪的支持与反向关系，按雨势校准强度，并由雨语义承接雷暴情境。
- **执行时机**：按前后完整场景概率分布的变化决定等待时间，变化较大时更快响应，变化较小时沿用轮换间隔；普通自动切换统一遵守空闲、CPU 和全屏防打扰条件。
- **运行时职责与记录**：拆分场景选择、时序、防打扰和目标执行，集中共用数学函数；近期调度记录同步提供场景概率、选择来源、等待时间及防打扰判断。

### Fixed

- 修正空偏好和偏好穷尽后的尽力选择，使其沿用先分配情境来源概率、再分配场景概率的规则。

### Removed

- 移除旧余弦匹配器、标签回退和五档响应风格，改用场景语义关联与分层情境偏好。
- 移除最大推迟时间及超时后绕过空闲条件的强制切换。

### Breaking Changes

- Profile 从第 1 版升至第 2 版。`matching.response_style` 改为 `matching.preference_tiers`，移除 `disturbance.maximum_deferral_minutes`。
- 第 1 版配置不会自动迁移，升级前需备份原配置并重新建立 Profile。

## [0.9.1] - 2026-10-02

Tunalo 品牌与设置体验收尾。

### Added

- **调参工具**：新增基于实际匹配入口的网格扫描和热力图，用于观察场景分布及调整参数。

### Changed

- **产品名称**：统一改名为 Tunalo，更新程序、界面和日志名称；发布程序改为 `Tunalo.exe`，开发环境变量改为 `TUNALO_API_PORT` 与 `TUNALO_LOG_LEVEL`。
- **品牌与图标**：确定应用及暂停图标，引入品牌强调色，调整设置页的导航、场景绑定布局和天气密钥状态反馈。

### Fixed

- 补齐标题栏关闭时的未保存修改确认。
- 初始自动回填和恢复原播单绑定后，正确判断草稿是否发生修改。
- 保存成功后保留天气测试失败的具体原因。
- 坐标缺失或越界时就近提示；检查页如实列出待添加的活动文字，并在跳转修正时展开、聚焦对应字段。
- 限制长播单名的菜单宽度，改善浅色警告文字和未启用场景的可读性，并清除空的待修改列表。

## [0.9.0] - 2026-09-25

Profile 配置与统一设置工作区。

### Added

- **统一设置工作区**：首次启动与运行时共用设置界面，可连接 Wallpaper Engine、配置天气与地点、为内置场景绑定播单、选择响应风格和防打扰参数，并编辑活动识别规则。
- **天气与地点校验**：天气密钥可手动测试，临时联网失败时可确认继续保存；通过公网 IP 估算经纬度，并显示城市供核对。
- **近期调度记录导出**：从托盘导出包含调度依据和执行结果的 JSON，裁剪敏感字段后直接打开文件。
- **语言与外观**：支持中英文，以及深色、浅色和跟随系统三种外观。

### Changed

- **配置改为 Profile**：通过 `config/profile.json` 第 1 版保存用户设置，再编译为完整运行时配置。
- **运行中保存设置**：配置由调度线程在两次调度之间应用；编译、运行时准备或持久化失败时，保留现有配置、运行状态和前端草稿。
- **本地资源接口**：统一提供 Profile 创建、读取与完整替换，以及固定场景目录、Wallpaper Engine 路径探测和播单扫描；天气与 IP 地点查询拆为独立集成模块。
- **设置窗口复用**：托盘入口聚焦已有窗口，关闭后再次打开会创建新窗口。

### Removed

- 移除六文件 YAML 配置、旧配置命令行入口和示例配置目录。
- 移除持续轮询的 Diagnostics 页面及旧前端工作区，近期排错改用调度记录导出。

### Breaking Changes

- `0.8.x` 的六份 YAML 配置不会自动迁移。升级前需备份旧配置，首次运行时在设置窗口重新建立第 1 版 Profile。

## [0.8.3] - 2026-07-26

**新的调度流水线范式**

### Added

- **托盘版本信息**：可从“关于”查看当前版本，便于反馈试用问题。

### Changed

- **调度流程梳理**：让上下文感知、匹配、决策与实际切换的职责更清晰，诊断信息也更容易理解。
- **试用包构建流程**：发布包会一并带上诊断界面与应用图标。

### Fixed

- **Wallpaper Engine 启动与空闲判断**：改善异常启动后的恢复行为，并提高空闲状态判断的可靠性。

## [0.8.2] - 2026-06-06

**运行稳定性与诊断体验优化**

### Changed

- **诊断界面体验**：精简展示内容，改善主题、语言与时间线的可读性。
- **天气感知**：支持沿用系统代理设置，便于在更多网络环境下获取天气信息。

### Fixed

- **切换执行稳定性**：减少 Wallpaper Engine 启动与发送切换命令互相冲突的情况。

## [0.8.0] - 2026-06-02

**播单池调度**

### Added

- **播单池匹配**：相近的候选播单可共同参与当前场景，减少在语义接近时的生硬跳转。

### Changed

- **更贴合实际状态的切换**：调度器会结合 Wallpaper Engine 当前播单状态，选择切换、保持或在播单内轮播。

## [0.7.2] - 2026-06-01

### Fixed

- **运行时稳定性**：改善 Wallpaper Engine 启动与执行命令时的竞态和超时处理。

## [0.7.1] - 2026-05-18

### Fixed

- **配置恢复与托盘状态**：配置更新失败时可更稳定地保留已有运行状态，并改善托盘中的状态反馈。

## [0.7.0] - 2026-05-15

配置工作流完成

此版本完成配置系统主线重构：运行时配置从旧 JSON / GUI 编辑器路线切换为固定 6 文件 YAML 文本配置工作流，并补齐配置校验、Wallpaper Engine 路径检测、播放列表扫描、validate-before-swap 热重载和托盘手动调度入口。Dashboard 也正式收敛为 Diagnostics，不再承担通用管理后台或配置编辑职责。

### Added

- **固定 6 文件 YAML 配置目录**：`scheduler.yaml`、`playlists.yaml`、`tags.yaml`、`activity.yaml`、`context.yaml`、`scheduling.yaml` 成为唯一运行时配置入口。
- **Release example 配置**：发布包包含外部 `config/` 示例目录，用户可直接复制修改。
- **文本配置辅助工具**：新增 `Config Tools.bat` / `WEScheduler.exe config`，支持配置校验、Wallpaper Engine 路径检测和播放列表扫描。
- **Activity matcher 新模型**：支持 process / title 简写规则，以及 `exact` / `regex` / `contains` matcher；process exact 支持 `.exe` 等价匹配。
- **Validate-before-swap 热重载**：配置变更会先完整校验并构建运行时模型，失败时保留上一份有效运行配置。
- **托盘手动调度入口**：新增 `Schedule From Current Context Now`，可按当前上下文立即执行一次调度。
- **Diagnostics tick 模型**：基于 `SchedulerTickTrace` 展示 Sense / Think / Act、policy contribution、fallback、controller decision 和 actuation outcome。

### Changed

- **运行时配置模型重构**：`playlists` 改为 map，playlist key 直接对应 Wallpaper Engine 播放列表名。
- **tag 语义收紧**：tag 不再使用 `#` 前缀；所有引用 tag 必须在 `tags.yaml` 声明。
- **策略权重字段统一**：配置中的 `weight_scale` 收敛为 `weight`。
- **Wallpaper Engine 路径处理收紧**：启动 / reload 前解析路径；显式无效路径不再 fallback 自动检测；执行失败不再被隐藏为 no-op。
- **Dashboard 收敛为 Diagnostics**：前端主线聚焦诊断解释，不再扩展完整 Config Editor 或完整 History 页面。
- **Dashboard API 收口**：HTTP 层保留健康检查与 diagnostics analysis window，不再暴露配置编辑或 History 产品 API。
- **构建产物布局更新**：`dist/` 中包含 `WEScheduler.exe`、`Config Tools.bat`、`README.md` 和外部 `config/` 示例目录。

### Removed

- 移除旧 `scheduler_config.example.json` 配置路线。
- 移除 Dashboard 中的完整 Config Editor 页面与完整 History 页面。
- 移除 `dashboard-v2/` 旧工作区残留。
- 归档已完成、冻结或过时的历史设计文档。

### Breaking Changes

- 旧 `scheduler_config.json` 不再是运行时配置入口。
- 旧 `#tag` 写法不再兼容。
- 旧 playlist list 模型不再兼容。
- Dashboard 不再提供配置编辑器或完整历史分析页面。

---

## [0.6.2] - 2026-05-02

**Config 可视化编辑器**

首个完整的 GUI 配置编辑界面，用户无需再手动编辑 JSON 文件。所有配置块均支持可视化编辑、前端校验与保存，并与后端热重载机制无缝衔接。

### Added

- **策略编辑器**（PolicyEditor）：四类策略（活动/时间/季节/天气）的完整可视化配置。每项策略含启用开关、权重比例及专属参数——进程-标签映射规则、昼/夜起始时间、四季峰值日、天气 API 密钥与坐标。
- **标签回退图编辑器**（TagEditor）：选择标签 → 添加回退边（目标标签 + 权重），构建 fallback 层级图。标签名以 `#` 前缀自动校验。
- **播放列表编辑器增强**：批量添加标签（支持多选 + 统一权重），从预设标签库自动补全。
- **未保存变更保护**：`isDirty` 脏状态追踪 + 关闭窗口前 `beforeunload` 确认提示 + 保存栏黄色指示器。
- **WE 路径自动检测**：一键扫描本机 Wallpaper Engine 安装路径，无需手动查找。

### Changed

- **ConfigView 重构**：旧 "高级（即将推出）" 占位标签页替换为可用的策略与标签编辑标签页。总标签页：播放列表 / 策略 / 标签 / 调度参数。每页附说明文字。
- **WebView 图标设置优化**：从 50 次轮询改为 `webview.start(func=...)` 回调，启动更快且无竞态。
- **i18n 扩展**：60+ 条新翻译键覆盖全部新 UI（zh/en），含字段级校验错误信息。

### Fixed

- 历史查询在目标月份无事件文件时抛出 `FileNotFoundError` 导致崩溃。

## [0.6.0] — 2026-04-29

**History 日志与 Dashboard 完善**

此版本引入了完整的历史事件日志系统与 Dashboard History 标签页，用户可回溯任意时段的壁纸切换记录。同时对核心架构进行了依赖注入清理。

### Added

- **事件日志系统**：六种事件类型（启动/停止/暂停/恢复/切换播放列表/轮播壁纸），按月分片为 `history-{YYYY}-{MM}.jsonl`，UTC 时间戳、线程安全。
- **Dashboard History 标签页**：ECharts Gantt 时间线 + 事件列表，支持预设时长过滤（1h/6h/24h/7d）与自定义日期范围。
- **Confidence 趋势 sparkline**：基于 tick 历史数据的 48px 迷你趋势线，直观展示匹配置信度变化。
- **`/api/history` + `/api/ticks`** 端点：分别提供分段历史事件与环形缓冲区快照查询。
- **`EventLogger` Protocol** + **`EventType` 枚举**：统一事件写入接口与事件类型定义，消除全链路字符串重复。
- **播放列表显示名 (`display`)**：支持为播放列表配置单独的展示名称（如 CJK 友好名），与内部 key 解耦。

### Changed

- **依赖注入重构**：`WEScheduler` 构造器接受 `EventLogger`，消除 "先 set 再 initialize" 的时序耦合。`Actuator` 同步接受 `history_logger` 注入。
- **注册表内聚**：`POLICY_REGISTRY` / `SENSOR_REGISTRY` 移入各自所属模块，scheduler 不再持有。
- **前端工程化**：ECharts 注册集中管理；`StateStore` 支持环形缓冲区读取；Vue 重渲染优化。

### Fixed

- Gantt 图坐标提取与标签数据类型错误。
- 跨月历史查询数据丢失（UTC 月份计算修正）。
- 自动刷新时的骨架屏闪烁与 HTTP 错误后加载状态残留。

---

## [0.5.1] — 2026-04-28

**Dashboard R1 完成**

首个实时监控仪表盘，可从系统托盘一键打开独立窗口查看调度状态、匹配详情与环境数据。

### Added

- **Dashboard HTTP 服务 + Vue 3 SPA**：Bottle 后端 + TypeScript/Element Plus 前端，1s 状态轮询与僵尸检测自动关闭。
- **独立 pywebview 窗口**：WebView2 渲染，从托盘子进程启动，与调度主进程隔离。
- **实时状态推送**：`on_tick` hook + `StateStore`（线程安全），每 tick 推送 17 字段快照至前端。
- **`last_event_id` 自动刷新**：TickState 携带单调递增事件计数器，前端据此检测新事件并自动更新。

### Changed

- **Tray 集成**：`on_show_dashboard` 回调通过属性赋值挂载，菜单新增 "Show Dashboard" 入口。

---

## [0.5.0] - 2026-04-26

**数值语义化重构 (Semantic Value Decomposition)**

此版本对 `tag: value` 中的 `value` 进行了全面的语义分解。此前，强度、显著性、方向权重三个不同维度的信息被混淆在单一浮点数中，导致隐式归一化契约、开发者认知负担高、以及信号强度信息在余弦相似度匹配中被丢弃等问题。

核心设计：将每个策略输出拆分为三个正交语义维度：

| 维度        | 类型               | 范围        | 含义                             |
| ----------- | ------------------ | ----------- | -------------------------------- |
| `direction` | `Dict[str, float]` | L2 范数 = 1 | 信号的**种类**（是什么）         |
| `salience`  | `float`            | [0, 1]      | 类别归属的**清晰程度**（确定吗） |
| `intensity` | `float`            | [0, 1]      | 现象的**强烈程度**（有多强）     |

策略对环境向量的贡献：`direction × salience × intensity × weight_scale`

### Added

- **`PolicyOutput` 数据类** (`core/policies.py`): 封装 direction / salience / intensity 三个正交维度，替代原来各策略返回的裸 `Dict[str, float]`。
- **`MatchResult` 新增字段** (`core/matcher.py`):
  - `similarity_gap: float` — 最优与次优播放列表的余弦相似度之差，衡量匹配的"决断力"。差距小时说明两个候选接近，控制器可据此采取更保守的策略。
  - `max_policy_magnitude: float` — 所有策略中最大的 `salience × intensity × weight_scale`，反映最强信号的整体强度。
- **`docs/SEMANTIC-REFACTOR-SPEC.md`**：完整的语义重构设计文档，包含语义模型定义、各策略映射表、12 项决策记录及迁移指南。
- **`docs/ROADMAP.md` R4 章节**：Controller 增强路线图，规划基于 `similarity_gap` 和 `max_policy_magnitude` 的动态 cooldown 机制。

### Changed

- **`Policy` 基类重构**：`_compute_tags()` → `_compute_output()`，子类返回 `PolicyOutput`；基类 `get_output()` 统一对 `direction` 做 L2 归一化，消除各策略自行决定是否归一化的隐式契约。
- **`ActivityPolicy` 双 EMA 轨道**：方向 EMA（对原始未归一化向量平滑后每 tick 重归一化） + 标量幅度 EMA（有匹配=1.0，无匹配→衰减至 0）。`intensity = magnitude_ema`。解决了旧行为从 `#focus` 切换到 `#chill` 时向量范数经历波谷的问题——新行为下范数保持稳定，方向平滑过渡。
- **`TimePolicy` / `SeasonPolicy` 语义映射**：`direction` = Hann 窗权重的 L2 归一化向量；`salience` = Hann 窗峰值（时段中心=1.0，过渡边界→0）；`intensity` = 1.0（时间信号始终存在，只有清晰度变化）。
- **`WeatherPolicy` 语义映射**：`direction` = 天气类型标签的 L2 归一化向量；`salience` = 1.0（天气代码含义明确）；`intensity` = 原始向量的 L2 范数（T1≈0.25 ~ T4≈1.0，直接反映物理严重程度）。
- **`Matcher` 聚合逻辑**：从简单的 `sum(weight_scale × raw_tags)` 改为 `sum(direction × salience × intensity × weight_scale)`。Fallback 解析在聚合后的 env_vector 上统一执行。
- **日志输出增强** (`core/scheduler.py`)：状态行新增 `gap=` 字段显示相似度差距；标签权重显示精度从 1 位提升至 2 位小数。
- **可视化工具同步更新** (`misc/sim_match.py`, `misc/vis_common.py`)：引入 `SimPolicyOutput` 和 `_contribute()` 函数，与生产代码语义保持一致。
- **配置参数微调**：`season.weight_scale` 0.6 → 0.65；`startup_delay` 30 → 15 秒。

### Removed

- **`docs/TODOS.md`**：已删除。其中的路线内容已合并至 `docs/ROADMAP.md`。

### Design Decisions

详见 `docs/SEMANTIC-REFACTOR-SPEC.md` 第 8 节，共 14 项决策记录，涵盖：播放列表值=亲和度、ActivityPolicy 双 EMA 设计、Fallback 强度传输、保留 `weight_scale` 作为策略优先级、方向由基类统一 L2 归一化、`similarity_gap` 与 `max_policy_magnitude` 传递给 Controller 供未来使用等。

## [0.4.1] - 2026-04-24

### Refactored

- `Matcher` 返回 `MatchResult`， `Actuator` 和 `Scheduler` 接受 `MatchResult` ，增强类型安全。同时为 `Controller` 扩展保留空间。
- `TagSpec`：新增 `TagSpec` 数据类，替代原来 `Dict[str, float]` 的标签权重对。 `TagSpec` 目前额外携带 `Fallback` 链。
- `Tag` 的 `Fallback` 处理：放弃语义子向量处理，改为递归解析 `TagSpec.fallback` 链，直到找到一个在播放列表标签中存在的标签或能量消散。
- 启动错误逻辑由 `main` 移入 `tray`。

## [0.4.0] — 2026-04-21

**类型化架构重构 (Typed-Interface Refactor)**

此版本是一次纯工程质量升级，无新功能。重构范围覆盖配置层、策略层、控制层与状态层，消除了所有 `Dict`/`Any` 接口边界，实现全链路强类型。

### Refactored

- **Pydantic v2 全面迁移**：`AppConfig`、`PoliciesConfig`、`SchedulingConfig`、`PlaylistConfig` 等所有配置模型迁移至 Pydantic v2 `BaseModel`，启用 `model_config = ConfigDict(extra="forbid")`，非法字段在启动时立即报错。
- **`SchedulerState(BaseModel)`**：调度器持久化状态从裸 `dict` 升级为 Pydantic 模型，绑定 `load_state()` / `save_state()` 静态方法，消除散落的 JSON 读写逻辑。
- **`Policy.config_key: ClassVar[str]`** + **`__init_subclass__` 验证**：每个 Policy 子类在类定义时校验 `config_key` 是否存在于 `PoliciesConfig.model_fields`，配置键拼写错误在 import 时即抛 `TypeError`，不再等到运行时。
- **`Sensor.key: ClassVar[str]`** + **`register_sensor()` 验证**：`ContextManager.register_sensor()` 校验 `sensor.key` 是否为 `Context` dataclass 的合法字段，`_CONTEXT_FIELD_NAMES` 从 `dataclasses.fields(Context)` 在 import 时推导，`Context` 成为 sensor key 的唯一权威来源。
- **`Policy.__init__` 强类型化**：所有 Policy 子类的 `__init__` 从接受 `dict` 改为直接接受对应的 typed config 模型（`ActivityPolicyConfig`、`TimePolicyConfig` 等），消除内部 `.get()` 访问。
- **`Matcher.__init__(List[PlaylistConfig], List[Policy])`**：去除 `isinstance` 分支，参数类型完全确定。
- **`DisturbanceController` → `Controller`**：类名与配置块名 `scheduling` 保持一致。
- **`context_types.py` 合并**：`WindowData`、`WeatherData`、`Context` 并入 `core/context.py`，删除 `context_types.py`，消除双文件维护负担。
- **`_hot_reload` 清理**：移除 `if self.matcher:` / `if self.actuator:` 多余 None 守卫（热重载仅在 `initialize()` 成功后调用，两者永远非 None）。

### Changed — 配置字段重命名

以下字段均有默认值，**不向后兼容**（旧字段名被 `extra="forbid"` 拒绝）：

| 旧字段名              | 新字段名                | 所在配置块          |
| --------------------- | ----------------------- | ------------------- |
| `we_path`             | `wallpaper_engine_path` | 顶层                |
| `disturbance`         | `scheduling`            | 顶层块名            |
| `min_interval`        | `switch_cooldown`       | `scheduling`        |
| `force_interval`      | `force_after`           | `scheduling`        |
| `wallpaper_interval`  | `cycle_cooldown`        | `scheduling`        |
| `cpu_window`          | `cpu_sample_window`     | `scheduling`        |
| `fullscreen_defer`    | `pause_on_fullscreen`   | `scheduling`        |
| `rules`               | `process_rules`         | `policies.activity` |
| `default_day_start`   | `day_start_hour`        | `policies.time`     |
| `default_night_start` | `night_start_hour`      | `policies.time`     |
| `interval`            | `fetch_interval`        | `policies.weather`  |

> **迁移方式**：参照 `scheduler_config.example.json` 重命名对应字段，或直接复制 example 后填入自己的值。

---

## [0.3.3] — 2026-04-20

**可维护性与鲁棒性重构**

### Added

- **`TimeSensor`**：将 `time.localtime()` 采集提取为独立 Sensor，写入 `context.time`，与其他 Sensor 一致。

### Refactored

- **传感器注册逻辑**：`ContextManager` 采用注册表驱动，`Sensor.create(config)` 工厂方法替代构造器直接调用；可选传感器（如 `WeatherSensor`）在 API key 未配置时返回 `None`，注册时跳过。
- **`DisturbanceController`**：拆分 CPU 门控与全屏门控为 `CpuGate` / `FullscreenGate` 类，暴露 `should_defer(context) → bool` 接口，Controller 持有 gate 链并线性调用。
- 状态导出/导入接口（`export_state` / `import_state`）添加至 Controller 与 Policy，为热重载状态保持奠定基础。

---

## [0.3.2] — 2026-04-20

**策略语义子向量重构**

### Changed

- **Policy 输出格式统一**：所有 Policy 的 `get_tags()` 返回 `List[Dict[str, float]]`（标签权重对列表），替代原来各 Policy 格式不一致的返回值；Arbiter 统一消费该格式。
- **WeatherPolicy 语义子向量**：OWM 天气码（200–804）映射至 `_ID_TAGS`，强度分 T1–T4 四级（0.2 / 0.5 / 0.8 / 1.0），无 L2 归一化，权重直接反映天气严重性。

---

## [0.3.1] — 2026-04-20

**Arbiter 移除 · TimePolicy 时间扭曲修复**

### Refactored

- **移除 `Arbiter` 层**：`Arbiter` 的加权聚合逻辑内聚至 `Matcher`，主循环简化为 `match(context)` 直接返回 `(aggregated_tags, best_playlist)`，消除冗余中间对象。
- **`TimePolicy` 线性时间扭曲 (Linear Time Warp)**：修复白天/夜晚时长不等时 Hann 窗分布不均匀的问题。引入时间轴扭曲，将非均匀的真实时间映射为均匀虚拟时间后再做插值，再映射回真实时间，确保峰值精确落在 `day_start_hour`/`night_start_hour`。

### Fixed

- `WeatherSensor` 请求失败时（如 401/403）`_cached` 为 `None`，导致每秒重试、忽视 `fetch_interval`。改为以 `_last_fetch` 计时，无论成功与否均严格等满间隔。

### Changed

- 日志格式优化：`[PLAYLIST] process(idle_time) >> tag1 w1 ■■ | tag2 w2 ■` 状态行格式固定，便于终端观察。

---

## [0.3.0] — 2026-04-09

**感知增强与工程化**

### Added

- **A · FullscreenSensor + 全屏门控**：Win32 `SHQueryUserNotificationState` 检测 D3D 独占全屏、PPT 演示模式等场景，期间 defer 所有切换。可通过 `"pause_on_fullscreen": false` 关闭。
- **B · 配置热重载**：调度循环每 tick 检查 `scheduler_config.json` 的 `mtime`，文件保存后自动重建 Policy/Matcher/Controller，无需重启。
- **C · 操作统计 (`history.jsonl`)**：每次实际切换播放列表或轮播壁纸时，追加一条 JSON 记录，包含时间戳、事件类型、播放列表及 Top-5 标签快照。
- **D · WeatherSensor 拆分**：HTTP 请求逻辑从 `WeatherPolicy` 提取为独立 `WeatherSensor`，天气数据（含 `sunrise`/`sunset`）写入 `context.weather`，供多个 Policy 共享，消除重复请求。
- **E · TimePolicy 动态日出日落**：当 `WeatherSensor` 可用时，`TimePolicy` 自动从 OWM `sunrise`/`sunset` 推算本地小时，动态更新 `#dawn`/`#day`/`#sunset`/`#night` 峰值，无需手动配置。

### Refactored

- **Gate 封装 (`CpuGate` / `FullscreenGate`)**：`DisturbanceController` 中的门控 if-chain 提取为独立 Gate 类，暴露 `should_defer(context) → bool` 接口，链式调用，便于单独测试与扩展。

### Changed

- `disturbance` 块新增字段（均有默认值，向后兼容）：`"cpu_threshold": 85`、`"cpu_window": 10`、`"fullscreen_defer": true`
- `weather` 块新增字段：`"request_timeout": 10`
- `policies.time` 字段变更：新增 `auto` 字段；`day_start`/`night_start` 改为 `default_day_start`/`default_night_start`

---

## [0.2.2] — 2026-04-07

**misc/ 可视化与调优工具增强**

### Added

- `misc/` 新增过渡期热力图脚本，可视化 Policy 输出在一天/一年中的分布。
- `misc/` 可视化与调优工具整体优化，支持更灵活的参数输入。
- 更新 `scheduler_config.example.json`，与当前字段保持同步。

---

## [0.2.1] — 2026-04-06

**WeatherPolicy 调优 · misc/ 调试工具**

### Added

- `misc/` 新增 Policy 匹配情况模拟器与余弦相似度可视化脚本，用于离线调优播放列表标签权重。

### Changed

- 优化 `WeatherPolicy` 中 `#clear` 标签的强度曲线以及风暴标签权重，使晴天/恶劣天气的对比更明显。

---

## [0.2.0] — 2026-04-05

**系统托盘增强 · 国际化 · Policy 插值重构**

### Added

- **国际化 (i18n)**：支持简体中文 / English 双语，基于 `locale.getdefaultlocale()` 自动切换，所有 UI 文本通过 `t(key)` 查找。
- **启动时切换选项** (`switch_on_start`)：控制程序启动后是否立即执行一次壁纸切换。
- **按时段暂停**：托盘菜单支持预设时长暂停（30m / 2h / 12h / 24h / 48h）及自定义时长（tkinter 弹窗输入）。
- **自动恢复 hook** (`on_auto_resume`)：暂停到期后通过回调通知托盘图标刷新状态，支持亚分钟级状态显示更新。

### Changed

- **Policy 插值升级**：从线性插值改为 raised-cosine 插值（后续版本进一步改进为 Hann 窗），时段/季节标签过渡更平滑。
- **WeatherPolicy 细化**：更精细地利用 OWM 天气代码，区分细雨/中雨/暴雨等强度级别。
- `WeatherPolicy` 新增 `warmup_timeout`：首次请求使用短超时，避免冷启动阻塞。

### Fixed

- 托盘菜单文本（状态、Resume 可见性）在非菜单回调触发的状态变更后未刷新，现通过手动调用 `update_menu()` 修复。

### Refactored

- 清理 magic numbers，提取为具名常量；补全 `logging` 调用；归一化策略统一；补全类型注解。

---

## [0.1.0] — 2026-01-17

**初始发布**

### Added

- **Sense-Think-Act 调度循环**（1 s tick）：`ContextManager` 聚合多路 Sensor，`Matcher` 余弦相似度选 Playlist，`Actuator` 调用 WE CLI。
- **Sensor 感知层**：`WindowSensor`（前台进程/标题）、`IdleSensor`（Win32 鼠标/键盘空闲时长）、`CpuSensor`（滑动均值）、`WeatherSensor`（OWM 2.5 API）。
- **Policy 策略层**：`ActivityPolicy`（进程/标题 → 标签，EMA 平滑）、`TimePolicy`（Hann 窗时段插值）、`SeasonPolicy`（Hann 窗季节插值）、`WeatherPolicy`（OWM 天气码强度模型）。
- **DisturbanceController**：冷却时间 + 空闲检测 + 强制切换兜底，避免打扰用户。
- **系统托盘 (pystray)**：运行状态图标、右键菜单（Pause / Resume / Exit）。
- **WEExecutor**：封装 `wallpaper64.exe -control` CLI，支持 `openPlaylist` / `nextWallpaper`，进程存活检测与自动拉起。
- **JSON 配置驱动**：`scheduler_config.json` 定义播放列表标签权重与所有策略参数。
- **PyInstaller 打包**：`scripts/build.bat` 生成 `dist/WEScheduler.exe`。

---

[Unreleased]: https://github.com/L1nexi/Tunalo/compare/v0.16.0...HEAD
[0.16.0]: https://github.com/L1nexi/Tunalo/compare/v0.15.1...v0.16.0
[0.15.1]: https://github.com/L1nexi/Tunalo/compare/v0.15.0...v0.15.1
[0.15.0]: https://github.com/L1nexi/Tunalo/compare/v0.14.0...v0.15.0
[0.14.0]: https://github.com/L1nexi/Tunalo/compare/v0.13.1...v0.14.0
[0.13.1]: https://github.com/L1nexi/Tunalo/compare/v0.13.0...v0.13.1
[0.13.0]: https://github.com/L1nexi/Tunalo/compare/v0.12.0...v0.13.0
[0.12.0]: https://github.com/L1nexi/Tunalo/compare/v0.11.0...v0.12.0
[0.11.0]: https://github.com/L1nexi/Tunalo/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/L1nexi/Tunalo/compare/v0.9.1...v0.10.0
[0.9.1]: https://github.com/L1nexi/Tunalo/compare/v0.9.0...v0.9.1
[0.9.0]: https://github.com/L1nexi/Tunalo/compare/v0.8.3...v0.9.0
[0.8.3]: https://github.com/L1nexi/Context-Aware-Wallpaper-Engine-Scheduler/compare/v0.8.2...v0.8.3
[0.8.2]: https://github.com/L1nexi/Context-Aware-Wallpaper-Engine-Scheduler/compare/v0.8.0...v0.8.2
[0.8.0]: https://github.com/L1nexi/Context-Aware-Wallpaper-Engine-Scheduler/compare/v0.7.2...v0.8.0
[0.7.2]: https://github.com/L1nexi/Context-Aware-Wallpaper-Engine-Scheduler/compare/v0.7.1...v0.7.2
[0.7.1]: https://github.com/L1nexi/Context-Aware-Wallpaper-Engine-Scheduler/compare/v0.7.0...v0.7.1
[0.6.0]: https://github.com/L1nexi/Context-Aware-Wallpaper-Engine-Scheduler/compare/v0.5.1...v0.6.0
[0.5.1]: https://github.com/L1nexi/Context-Aware-Wallpaper-Engine-Scheduler/compare/v0.5.0...v0.5.1
[0.4.0]: https://github.com/L1nexi/Context-Aware-Wallpaper-Engine-Scheduler/compare/v0.3.3...v0.4.0
[0.3.3]: https://github.com/L1nexi/Context-Aware-Wallpaper-Engine-Scheduler/compare/v0.3.2...v0.3.3
[0.3.2]: https://github.com/L1nexi/Context-Aware-Wallpaper-Engine-Scheduler/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/L1nexi/Context-Aware-Wallpaper-Engine-Scheduler/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/L1nexi/Context-Aware-Wallpaper-Engine-Scheduler/compare/v0.2.2...v0.3.0
[0.2.2]: https://github.com/L1nexi/Context-Aware-Wallpaper-Engine-Scheduler/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/L1nexi/Context-Aware-Wallpaper-Engine-Scheduler/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/L1nexi/Context-Aware-Wallpaper-Engine-Scheduler/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/L1nexi/Context-Aware-Wallpaper-Engine-Scheduler/releases/tag/v0.1.0
