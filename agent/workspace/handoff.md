# 工作交接

更新时间：2026-12-27。分支：`dev`，基线提交：`a20cf29`。

## 当前任务

基于 v0.14.0 双机约 10.5 天实测数据完成匹配模型评估与 v2 架构定案，按 [SELECTION_MODEL_V2_SPEC.md](../../docs/SELECTION_MODEL_V2_SPEC.md) 分阶段实施。

### 已完成范围

- 前序三阶段已提交并入 `dev`：`ca83a55`、`cb44c86`、`a20cf29`（[ADR-0007](../../docs/adr/0007-config-read-write-separation-and-scheduler-consumption.md)）。
- 架构决策与活跃规格：
  - [ADR-0008](../../docs/adr/0008-policy-signal-seam-and-soft-cascade-selection.md) 及 [ADR-0003](../../docs/adr/0003-scene-probability-budgets-and-preference-cascade.md)、[ADR-0004](../../docs/adr/0004-context-salience-and-observation-boundaries.md)、[docs/index.md](../../docs/index.md) 状态更新；
  - [SELECTION_MODEL_V2_SPEC.md](../../docs/SELECTION_MODEL_V2_SPEC.md)。
- **阶段 A（Seam 与 Selector）已实现并验证**：
  - `src/core/models/selection.py`：新增 `ItemSignal`、`PolicyDetails` 联合类型、扁平 `PolicyOutput(variable, items, details=None)` 与 `Selection(probabilities, policy_outputs, reason, variable_budgets, excluded_scenes, scene_compat)`；保留 `VARIABLE_SEMANTIC_ITEMS`（待 `Association` 后续重构），移除 `SEMANTIC_ITEMS`、`Salience`、`*Evaluation` 及内部防御性 `__post_init__` / `__deepcopy__` 与冗余 docstring。
  - `src/core/models/association.py`：保持原有分组与校验逻辑，仅添加 `# TODO` 标记后续重构 `Association` 及其对 `VARIABLE_SEMANTIC_ITEMS` 的依赖。
  - `src/configurations/runtime_models.py`：`MatchingConfig` 精简为仅保留 `preference_tiers`。
  - `src/core/policies/`：将 `Policy` 改为带默认 `export_state` / `import_state` 的 `Protocol`（`variable`、`evaluate`、`export_state`、`import_state`），移除 `ABC`、无用的 `self.config`、类级 `config_key` 与 `POLICY_REGISTRY`；四个 Policy 显式继承 `Policy`，无状态 Policy 直接复用默认状态方法；新增过渡期辅助函数 `salience_to_items`，四个 Policy 仅做最小机械桥接（内部领域算法留待阶段 B）。
  - `src/core/runtime/config_store.py`：`ConfigStore` 改为显式继承 `ConfigReader`。
  - `src/core/runtime/selector.py`：实现零超参 `calculate_distribution(outputs: Sequence[PolicyOutput], ...)`（移除 `_normalize_outputs` 内部防御校验，按 `ContextVariable` 遍历，信任内部 Policy 输出）；状态键改为 `policy.variable.value`；`engine.py` 改为显式构造四个 Policy 实例。
  - `src/core/state/action_events.py` 与 `src/ui/schedule_history.py`：输出 `signals` 与 `suppressed_scenes`，移除 `selected_tier` / `sources`，按 `ContextVariable` 取回强类型 `PolicyDetails`。
  - `tests/core/test_selection_model.py` 按规格第 5 节全部不变量重写，并移除内部防御校验测试（`_ITEM_VAR` 由 `VARIABLE_SEMANTIC_ITEMS` 推导）；相关单测已同步适配。

- **阶段 B（四个 Policy 迁移）已完成**：
  - `src/core/policies/season.py`：原生 `(fit, claim)`（`claim_cap = 0.4`，`neg_full = 0.5`）。
  - `src/core/policies/time.py`：原生 `(fit, claim)`（`phase_gamma = 3.0`，`day/night = 0.75`，`dawn/sunset = 0.85`，`neg_full = 0.5`）。
  - `src/core/policies/weather.py`：原生 `(fit, claim)`（所有降水 `fit = 1.0`、`clear = -1.0`、`cloudy = -0.25`，`0–4h` 鲜活、`4–24h` 钝化至 `0.4 + 0.6 * base_claim`，`peak_claim +0.15` 升级刷新，`6h` 放晴 / `24h` 断档重置），由 `Engine` 托管到 `state.json` 的 `engine` 段跨重启延续（与 `SchedulerState` 暂停生命周期状态分离）。
  - `src/core/policies/activity.py`：二阶临界阻尼惯性滤波（`tau_active = 65s`，`OTHER`/离座线性 `decay = 600s`，`claim_cap = 0.80`，`neg_full = 0.50`，`UNATTENDED_IDLE_SECONDS = 900s`），已移除旧 600 槽 `_history` / `observation_counts`、`salience_to_items` 与 `ActivityPolicyConfig.age_scale`，`ActivityDetails` 改为记录 `intent` / `belief`。

### 仍在推进的工作

1. **阶段 C**：适配 `tools/tuning/`（含 `tests/tools/test_tuning.py`），沉淀真实日志离线回放验证入口，跑通双机两周真实日志对比核验后更新 `CONTEXT.md`、`AGENTS.md`、`CHANGELOG.md` 并归档规格。

## 本轮验证

- `.\.venv\Scripts\python.exe -m pytest -q`：`425 passed, 14 deselected`（`tuning` 标记按 `pytest.ini` 默认跳过，待阶段 C 适配）。
- `.\.venv\Scripts\python.exe -m ruff check src tests`：`All checks passed!`
- `.\.venv\Scripts\python.exe -m ruff format --check src tests`：`107 files already formatted`

## 未决问题（实施阶段 B/C 敲定）

1. **各 Policy 内部模型与参数**：`ActivityPolicy` 离座衰减起点（沿用 `900s` 还是提前）、`WeatherPolicy` 钝化曲线及是否跨重启持久化到 `state.json`、各维度认领上限，均在阶段 B 逐个确认。
2. **Event Log 结构标注**：`salience → signals` 演进时是否在 Event Log 中显式标注 schema 版本以便区分新旧日志？

## 下一步

- 审阅阶段 A 改动；
- 逐个确认并启动阶段 B（建议从 `SeasonPolicy` / `TimePolicy` 开始，再进入 `WeatherPolicy` 与 `ActivityPolicy`）。
