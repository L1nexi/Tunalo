# 场景选择模型 v2 规格（PolicyOutput Seam 与软级联）

状态：已完成（2026-12-27）。架构决策见 [ADR-0008](../../adr/0008-policy-signal-seam-and-soft-cascade-selection.md)。

> 归档说明：阶段 A/B/C 已落地并完成双机约两周真实日志离线回放验收。随后已按 `CONTEXT.md` 完成领域术语统一（`Policy → Evaluator`、`ContextVariable → Dimension`、`SemanticItem → Cue`、`Association → Situation`，Profile 升至第 5 版）；阶段 C 决定移除旧 `tools/tuning/`（而非适配），并将「情境试算 / What-if 预览与矩阵验证」记入 [TODO.md](../../TODO.md)，Event Log 暂不新增显式 schema 版本字段。下文保留实施前后的原始设计与术语作为历史记录。

## 目标与范围

落地 ADR-0008 定义的 `Policy → Selector` 新 Seam 与零超参软级联 Selector，并将四个 Policy 迁移至新 Seam，同步更新可观测记录、调参工具与文档。

**确认程度说明**：
- **第 1–2 节（Seam 契约与 Selector 算法）**：本轮讨论已收敛，可直接指导阶段 A 实施；
- **第 3 节（四个 Policy 的领域算法）**：目前为**初步参考设计**（用于两周实测回放验证方向可行），各 Policy 的具体内部建模与参数在阶段 B 逐个展开确认后再定稿。

**本轮不包含**：
- Profile v4 Schema 及前端设置界面改动（`preference_tiers`、`Scene`、`SceneBinding` 保持完全兼容）；
- `TimingControl` 曲线改造（先沿用 ADR-0005，实机运行后再评估）；
- 多显示器支持与协同调度（保留在 [TODO.md](../../TODO.md)）。

---

## 1. 数据模型与 Seam 契约

位于 `src/core/models/selection.py`、`src/core/policies/base.py` 与 `src/core/runtime/engine.py`。

### 1.1 扁平决策契约与强类型诊断

不再在 `PolicyOutput` 外再套一层 `PolicySignal`，也不使用弱类型的 `Mapping[str, Any]`；直接扁平挂载 `variable`、`items` 与强类型 `details`（保留既有 `ActivityDetails` / `TimeDetails` / `SeasonDetails` / `WeatherDetails` 联合类型 `PolicyDetails`）：

```python
@dataclass(frozen=True)
class ItemSignal:
    fit: float = 0.0    # [-1.0, 1.0]
    claim: float = 0.0  # [0.0, 1.0]

type PolicyDetails = ActivityDetails | TimeDetails | SeasonDetails | WeatherDetails

@dataclass(frozen=True)
class PolicyOutput:
    variable: ContextVariable
    items: Mapping[SemanticItem, ItemSignal]
    details: PolicyDetails | None = None
```

**不变量（内部 Policy 契约，不在 `ItemSignal`/`PolicyOutput` 上逐 tick 做运行时防御校验）**：
1. `items` 中的每个键必须属于 `VARIABLE_SEMANTIC_ITEMS[variable]`；缺省项等价于 `ItemSignal(fit=0.0, claim=0.0)`。
2. `fit` 有限且位于 `[-1.0, 1.0]`；`claim` 有限且位于 `[0.0, 1.0]`。
3. 当 `fit <= 0.0` 时，`claim` 必须为 `0.0`（不为中性或排斥项主张舞台）。
4. `Policy.evaluate(context: Context) -> PolicyOutput`。`Selector` 仅消费 `output.variable` 与 `output.items`，不读取也不依赖 `details` 的具体子类型；`details` 默认 `None`，便于 Selector 单测直接构造输入。

### 1.2 `Policy` 改用 `Protocol` 与实例级 `variable`

- `Policy` 定义为 `Protocol`，声明属性 `variable: ContextVariable`、`evaluate(context: Context) -> PolicyOutput`，并提供默认的空 `export_state() -> dict[str, Any]` 与 `import_state(state: dict[str, Any]) -> None`；四个具体 Policy 显式继承 `Policy`（去掉 `ABC` 与无用的 `self.config`），无状态 Policy 直接复用默认状态方法。
- `Engine._build_components` 由动态 `getattr(config.policies, cls.config_key)` 改为显式构造四个 Policy 实例，获得完整静态类型检查；`Selector.export_state()` / `import_state()` 按 `policy.variable.value` 索引状态。

### 1.3 `Selection` 与 `MatchingConfig`

- `MatchingConfig`（`src/configurations/runtime_models.py`）：移除 `positive_boundary`、`negative_boundary`、`variable_temperature`、`scene_temperature`，仅保留 `preference_tiers: list[list[ContextVariable]]`。
- `Selection[SceneKey]`：
  - `probabilities: dict[SceneKey, float]`
  - `signals: dict[ContextVariable, Mapping[SemanticItem, ItemSignal]]`（或直接保留 `policy_outputs: dict[ContextVariable, PolicyOutput]`，实施时择其一避免字段重复）
  - `reason: Literal["cascade", "fallback", "no_safe_scenes"]`
  - `variable_budgets: dict[ContextVariable, float]`
  - `excluded_scenes: dict[SceneKey, frozenset[SemanticItem]]`（记录 `compat(c) == 0.0` 的硬排除场景及触发项）
  - `scene_compat: dict[SceneKey, float]`（记录各场景兼容度 `[0, 1]`，供诊断查看渐进抑制）

---

## 2. Selector 纯函数算法

位于 `src/core/runtime/selector.py`：

```python
def calculate_distribution[SceneKey: str](
    outputs: Sequence[PolicyOutput],
    associations: Mapping[SceneKey, Association],
    preference_tiers: Sequence[Sequence[ContextVariable]] = (),
) -> Selection[SceneKey]: ...
```

### Step 0：兼容度与硬排除

对任意语义项 $i$（所属变量 $v$），设其 `fit` 为 $s_i \in [-1, 1]$，定义项兼容度：

$$
\text{allow}(i) = 1 + \min(0, s_i) \in [0, 1]
$$

对每个场景 $c$ 及其按变量分组的关联集合 $A_{c,v}$：

$$
\text{allow}_{c,v} = \max_{i \in A_{c,v}} \text{allow}(i), \qquad
\text{compat}(c) = \prod_{v \in V_c} \text{allow}_{c,v}
$$

- 若存在 $v \in V_c$ 使得 $\text{allow}_{c,v} = 0$（即该组全部备选项 `fit == -1.0`），则 `compat(c) == 0.0`，计入 `excluded_scenes[c]`（记录对应 `fit == -1.0` 项）。
- 安全场景集合 $S = \{c \mid \text{compat}(c) > 0\}$。若 $S = \varnothing$，直接返回空分布与 `reason="no_safe_scenes"`。

### Step 1：逐层软认领大盘预算

定义场景 $c$ 在关联变量 $v \in V_c$ 上的正向贴合与认领：

$$
f_{c,v} = \max_{i \in A_{c,v}} \max(0, \text{fit}_i), \qquad
r_{c,v} = \max_{i \in A_{c,v}} \text{claim}_i
$$

对每个变量 $v$：
- 活跃候选集 $C_v = \{c \in S \mid v \in V_c,\ f_{c,v} > 0\}$；
- 有效认领度 $c_v = \max_{c \in C_v} \bigl(r_{c,v} \cdot \text{compat}(c)\bigr)$（若 $C_v = \varnothing$，则 $c_v = 0$）。

**未指定优先级变量的处理（尾部同权层）**：
- 构造层级列表：按 `preference_tiers` 顺序排列；若存在未列出的变量，**追加为一个尾部同权层**。
- **取舍理由**：前端界面向用户承诺「未指定的情境仍参与判断」（`frontend/src/setup/copy/preferences.ts`），即“未指定优先级”意味着不排先后，而非禁用。旧硬级联下只有高优层全部落空才会落入包含全变量的 `best_effort`；但在软级联下，如果用户只将 `weather` 置顶（`[["weather"]]`）且当下毛毛雨仅主张 `0.35` 舞台，若忽略未指定变量，后续归一化会把这 `0.35` 重新拉回 `100%`，意外退化成硬锁死。将其追加为尾部同权层，既兑现“未指定仍参与判断”，也使 `preference_tiers = []` 与部分指定无缝统一。

令 `remaining = 1.0`，`raw = {}`：

1. 扫描每层 `tier`，取有效变量 $E = \{v \in \text{tier} \mid c_v > 0\}$；若 $E = \varnothing$，跳过。
2. 本层综合认领率：$\text{tier\_claim} = 1 - \prod_{v \in E}(1 - c_v)$。
3. 本层认领量：$\text{take} = \text{remaining} \cdot \text{tier\_claim}$，更新 $\text{remaining} \leftarrow \text{remaining} - \text{take}$。
4. 层内按 $c_v$ 比例分摊：$\text{raw}[v] = \text{take} \cdot \frac{c_v}{\sum_{u \in E} c_u}$。

扫描结束后：
- 若 $\sum_v \text{raw}[v] > 0$：归一化 $\text{budget}[v] = \text{raw}[v] / \sum_u \text{raw}[u]$，`reason = "cascade"`。
- 若全为零（完全无正向证据）：进入 `reason = "fallback"`，在所有拥有安全场景的变量 $V_{\text{safe}} = \{v \mid \exists c \in S,\ v \in V_c\}$ 之间均分预算 $\text{budget}[v] = 1 / |V_{\text{safe}}|$。

### Step 2：盘内 Best-fit 线性分配

- **正常模式（`reason == "cascade"`）**：对每个 $\text{budget}[v] > 0$ 的变量，在 $C_v$ 内按如下权重直接归一化：

$$
w(c \mid v) = \text{compat}(c) \cdot f_{c,v} \cdot \frac{\left(\sum_{u \in V_c} f_{c,u}\right)^2}{|V_c|}, \qquad
P(c) = \sum_{v:\ c \in C_v} \text{budget}[v] \cdot \frac{w(c \mid v)}{\sum_{d \in C_v} w(d \mid v)}
$$

- **兜底模式（`reason == "fallback"`）**：在每个变量 $v \in V_{\text{safe}}$ 的安全场景内按 $\text{compat}(c)$ 比例分配，确保高兼容度场景优先、硬排除场景严格为 `0`。

---

## 3. 四个 Policy 的初步参考设计（阶段 B 逐个细化确认）

> [!NOTE]
> 本节记录两周实测回放中验证过方向可行的**初步设计思路**，非最终定死的参数表。阶段 B 实施时按每个 Policy 单独审视建模细节与具体取值。

### 3.1 `WeatherPolicy`（`src/core/policies/weather.py`，阶段 B 已落地）

- **语义归属与弱抑制**：所有降水类型对应语义项（`rain`/`snow`）的客观贴合度均为 `fit = 1.0`，强弱完全由 `base_claim` 表达（`0.35` 轻毛毛雨 / 霰 → `0.50` 毛毛雨 → `0.65` 浓毛毛雨 / 小雨 / 冻雨 / 小阵雨 → `0.80` 中雨 / 中雪 → `0.85` 阵雨 → `0.90` 大雨 / 大雪 → `0.95` 强阵雨 / 雷暴 → `0.98` 强雷暴）；降水对 `clear` 硬排斥（`-1.0`），对 `cloudy` 保留弱抑制（`-0.25`），`rain` 与 `snow` 互不排斥。
- **常态天色**：`clear=(1.0, 0.25)`、`mainly_clear=(0.75, 0.20)`、`partly_cloudy` 双项 `(0.25, 0.10)`、`overcast=(1.0, 0.25)`；`fog` 为已知中性，`unknown`/缺失为未映射中性。
- **隔天钝化（仅调节 `claim`，不改变 `fit`）**：`0–4h` 保持 `1.0x`；`4–24h` 线性软化至强度相关的底盘 `floor = 0.4 + 0.6 * base_claim`；记录 `peak_claim`，当 `base_claim - peak_claim >= 0.15` 时刷新鲜活起点（避免弱雨钝化拖累强雨，也避免小幅横跳无限重置）。连续观测到无降水满 `6h` 或距上次降水超 `24h` 重置。
- **跨重启持久化**：状态（`fresh_since`、`peak_claim`、`last_precip_ts`、`dry_since`）同时通过 `export_state` / `import_state` 跨热重载保留，并由 `Engine`（`save_persisted_state` / `restore_persisted_state`）托管到 `state.json` 的 `engine` 段，与 `SchedulerState` 的暂停生命周期状态分离。

### 3.2 `ActivityPolicy`（`src/core/policies/activity.py`，阶段 B 已落地）

- **二阶临界阻尼惯性滤波**：维护短期意图 `intent` 与活动置信度 `belief ∈ [-1, 1]`（解耦活跃响应与无证据遗忘）。命中 `work (+1)` / `leisure (-1)` 时两级串联 EMA 以统一时间常数 `tau_active = 65s` 推进（`intent += alpha * (target - intent)`、`belief += alpha * (intent - belief)`）；命中 `OTHER` 或离座空闲（非全屏且 `idle >= 900s`）时 `intent` 与 `belief` 均以 `1 / 600` 线性衰减回 `0`（10 分钟干净归零）。
- **信号与排斥**：令 `m = |belief|`，`m == 0` 时输出空 `items`；主项 `fit = m`、`claim = 0.80 * m`；对立项 `fit = -min(1.0, m / 0.50)`、`claim = 0.0`（工作满约 1.8 分钟锁定 SFW；满工作下回 1 分钟微信仍保持 `fit >= 0.50`）。
- 保留既有 `CompiledActivityMatcher` 优先级与标准化规则；`ActivityDetails` 记录 `intent`、`belief`（不再保留旧 600 槽 `_history` 与 `observation_counts`）；`export_state` / `import_state` 仅迁移 `intent` 与 `belief`；移除旧 `ActivityPolicyConfig.age_scale`。

### 3.3 `TimePolicy`（`src/core/policies/time.py`，阶段 B 已落地）

- 沿用本地日出日落、`virtual_hour` 镜像幂映射（`phase_gamma = 3.0`）与周期曲线得到连续相位 $s_i \in [-1, 1]$；缺 `sun_times` 时输出空 `items`。
- 正半轴（`s > 0`）：`fit = s`，`claim = cap * s`，`day`/`night` 上限 `0.75`，`dawn`/`sunset` 上限 `0.85`。
- 负半轴（`s < 0`）：`fit = -min(1.0, -s / 0.5)`，`claim = 0.0`（日落后约 36 分钟完全硬排除白天）。零值项省略。

### 3.4 `SeasonPolicy`（`src/core/policies/season.py`，阶段 B 已落地）

- 沿用 365 日周期与平台曲线得到连续相位 $s_i \in [-1, 1]$。
- 正半轴（`s > 0`）：`fit = s`，`claim = 0.4 * s`。
- 负半轴（`s < 0`）：`fit = -min(1.0, -s / 0.5)`，`claim = 0.0`。零值项省略。

---

## 4. 可观测性、配置与工具适配

1. **`ActionEventWriter`（`src/core/state/action_events.py`）**：
   - 动作事件将 `salience` 演进为 `signals`（记录非零项的 `fit` / `claim`）；
   - `selection` 记录 `reason`、`variable_budgets`、`excluded_scenes`（兼容度为 `0` 的场景）及必要的抑制信息，移除过时的 `selected_tier` 与 `sources`。
2. **`ScheduleHistory`（`src/ui/schedule_history.py`）**：
   - `map_tick_snapshot` 按 `ContextVariable` 从 `selection` 取出强类型 `details`（`ActivityDetails` / `TimeDetails` / `WeatherDetails`）映射至对应 DTO，保持完整静态类型检查；
   - `think` 快照同步记录 `signals` 与 `selection`。
3. **`tools/tuning/`**：
   - 适配 `calibrate.py`、`scan.py`、`harness.py` 到新 `PolicyOutput` 与零超参 `Selector`；
   - 沉淀一套**真实日志离线回放验证脚本**，输入 `events-*.jsonl` 与 `schedule-history-*.json` 即可评估分布均衡度、钝化趋势、边界稳定性与晴／阴预设压力表现。

---

## 5. 实施步骤与验收标准

### 推荐拆分顺序

1. **阶段 A（Seam 与 Selector）**：落地扁平 `PolicyOutput`、实例级 `policy.variable`、精简 `MatchingConfig` 与 `calculate_distribution`，补齐纯函数不变量单测。
2. **阶段 B（四个 Policy 逐个细化与迁移）**：逐个确认并实现 `SeasonPolicy` → `TimePolicy` → `WeatherPolicy` → `ActivityPolicy`，各 Policy 直接在 `PolicyOutput` 接口上测试领域行为（不耦合 `Scene`）。
3. **阶段 C（记录、工具与文档收尾）**：适配 `ActionEventWriter`、`ScheduleHistory`、`tools/tuning/`；用双机两周真实日志做离线对比核验；更新 `CONTEXT.md`、`AGENTS.md`、`CHANGELOG.md` 并将本规格归档至 `docs/archived/done/`。

### 验收标准

验收标准只约束**结构不变量、单调性与已知故障模式消除**，不将单次初版仿真的具体占比写死为硬阈值：

- **Selector 契约与数学不变量（pytest 强断言）**：
  - **中立对称**：四变量等 `fit`、等 `claim`、四单项场景无偏好时严格均分；
  - **预算独立于场景数**：同维度新增同等条件场景不改变其他维度总预算；
  - **严格硬排除与全排除**：任一关联组全部项 `fit == -1.0` 时该场景概率严格 `0.0`；全部场景被排除时返回空分布与 `no_safe_scenes`；
  - **处处连续**：`fit` 跨过 `0` 或逼近 `-1.0`（含单场景淡出极端情况）时输出分布连续变化，无离散阶跃；
  - **Best-fit 与单调性**：缺项时泛化单场景胜过复合场景，多维齐备时复合场景胜过单场景；常态高贴合低认领复合场景（如 `晴天工作`）在晴天工作时胜过单项 `工作`；强降水下复合场景（`雨天工作`）不被单场景（`雨天`）反超；
  - **边界缺陷免疫**：未绑定的语义项不抬高其所属维度预算；全零证据兜底时按兼容度均分，有正向证据时零证据维度不抢占预算；
  - **未指定优先级语义**：仅固定部分优先级层级时，高优层按认领度取份额，未指定变量自动作为尾部同权层承接剩余预算，不会因归一退化为高优层 100% 锁死。
- **双机真实日志离线对比核验（与 v0.14.0 / `ca83a55` 对照确认趋势）**：
  - 深度工作（无降水）时休闲场景概率严格为 `0`，工作场景为主导且保留非违和氛围场景的适度曝光；
  - 连续多日降水期间呈现“初雨鲜明 → 长时弱降水温和回落 → 雨势明显升级时恢复鲜活”，既不全程隐身也不连续数日 100% 锁死；
  - 压力测试（补绑 `clear` + `cloudy` 预设且天气置顶）下，活动与时段维度保持实质性出场机会，不被常态天气饿死；
  - 历史边界抖动案例（原 `0.90` / `-0.10` 附近微小波动）与逐秒窗口轨迹中，不再触发由阈值悬崖引起的剧烈单步跳变或 0 秒乒乓切换；
  - 全套 `pytest` 与 `ruff` 通过。

---

## 6. 阶段 B/C 实施前待敲定的开放项

1. **各 Policy 的具体内部模型与参数**：`ActivityPolicy` 离座衰减起点（沿用 `900s` 还是提前）、`WeatherPolicy` 钝化曲线与状态是否写入 `state.json` 跨重启延续、各维度认领上限，均在阶段 B 逐个确认。
2. **Event Log 结构标注**：`salience → signals` 演进时是否在 Event Log 顶层或 `start` 事件中显式标注 schema 版本，便于分析脚本区分新旧日志。
