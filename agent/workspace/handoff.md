# 工作交接

更新时间：2026-12-27。分支：`dev`，基线提交：`28c4932`。

## 当前任务

场景选择模型 v2（[ADR-0008](../../docs/adr/0008-policy-signal-seam-and-soft-cascade-selection.md)、[已归档规格](../../docs/archived/done/SELECTION_MODEL_V2_SPEC.md)）阶段 A/B/C 及领域术语统一与 `Situation` 重设计（Profile v5）已全部完成，待审阅提交。

### 已完成范围

- **阶段 A（提交 `5c73730`）**：落地扁平决策契约与无全局阈值两阶段软级联 `Selector`，适配 `ActionEventWriter` 与 `ScheduleHistory`，移除旧硬级联与全局阈值温度超参。
- **阶段 B（提交 `97d9c05`）**：四类评估器迁移至原生 `(fit, claim)` 信号模型；`WeatherEvaluator` 支持隔天钝化与升级刷新并由 `Engine` 托管到 `state.json["engine"]` 跨重启延续；`ActivityEvaluator` 改为二阶临界阻尼惯性滤波（`tau_active = 65s`，`OTHER`/离座 `600s` 线性衰减）。
- **术语统一与强类型 `Situation` 重设计（提交 `61ae47e`、`8e59067`）**：
  - 统一核心术语：`ContextVariable → Dimension`、`ItemSignal → Signal`、`Policy → Evaluator`、`PolicyOutput → DimensionEvaluation`；
  - 将 `Association` 与扁平 `SemanticItem` 重设计为分维度 `StrEnum`（`Season` / `TimeOfDay` / `Weather` / `Activity`、`Cue`）与纯标准库 `Situation` + Profile 层 `SituationProfile`（经 `ProfileCompiler` 编译为 `Situation`），删除 `VARIABLE_SEMANTIC_ITEMS`；
  - Profile 升为第 5 版（`associations → situation`，前后端、E2E 与文档同步更新，拒绝旧版 v4）。
- **阶段 C（工作区改动，待审阅提交）**：
  - 移除旧调参工具 `tools/tuning/`、`tests/tools/test_tuning.py`、开发期绘图依赖 `numpy` / `matplotlib`、`pytest.ini` 的 `tuning` 标记、`scripts/build.bat` 的对应排除项、`.gitignore` 的 `tools/tuning/runs/` 与 `docs/DEVELOPMENT.md` 的调参说明；
  - 清理 `src/core/math_utils.py` 中无调用者的 `softmax` 与 `time_decaying_activation`（及对应单测）；
  - 使用实装代码对双机两周真实日志完成一次性离线回放核验（不入库）：
    - 深度工作（无降水，`work >= 0.5`）：两机休闲概率均严格为 `0.0000`；工作占比均值家用机 `0.875` / 工位机 `0.823`，保留冬季/黄昏氛围曝光；
    - 多日降水（模拟 `start` 跨重启保持）：两机均告别 v0.14.0 全程 `0.000` 隐身，家用机雨景 `0.326–0.697`、工位机 `0.242–0.711`（0 次归零、0 次 100% 锁死）；`12-18` 呈现 `light_drizzle(0.350) → drizzle(0.500) → dense_drizzle(0.650)` 升级刷新，随后 `12-19/20` 温和回落至 `0.213`；
    - 压力测试（补绑 `clear` / `cloudy` 单项预设且天气置顶）：晴/阴下天气预算约 `0.268–0.292`，活动、时段与季节均保持实质性出场；
    - 边界抖动（旧跨 `0.90` / `-0.10` 且 `old_tv >= 0.20`）：相邻平均 TV 距离家用机 `0.384 → 0.107`、工位机 `0.484 → 0.086`；
    - 1200 轮逐秒轨迹（`schedule-history-20261225T063722.101556Z.json`）：匹配器标签 0 偏差，最大单步 TV 距离 `0.2359 → 0.0067`，无阈值悬崖跳变（5 次 `top1` 交替均为 `0.3432` 附近平滑穿越）；
  - Event Log 暂不新增显式 schema 版本字段；
  - 新增待办「情境试算 / What-if 预览与矩阵验证」至 `docs/TODO.md`；
  - 归档 `SELECTION_MODEL_V2_SPEC.md` 至 `docs/archived/done/`，更新 ADR-0003/0004/0008、`docs/index.md` 与 `CHANGELOG.md`。

## 已关闭的未决问题

1. **各 Evaluator 内部模型与参数**：已在阶段 B 逐个确认并实现。
2. **`tools/tuning/` 处置**：确认移除，后续由 `docs/TODO.md` 中的 What-if 试算预览与矩阵验证替代。
3. **离线回放脚本与 Event Log schema 版本**：一次性回放脚本不入库；Event Log 暂不加显式 schema 版本字段。

## 本轮验证

- `.\.venv\Scripts\python.exe -m pytest -q`：`424 passed in 9.93s`（`0 deselected`；首轮出现 1 次 `pystray` Win32 类名注册竞态 `WinError 1410`，重跑通过）。
- `.\.venv\Scripts\python.exe -m ruff check .`：`All checks passed!`
- `.\.venv\Scripts\python.exe -m ruff format --check .`：`110 files already formatted`
- `git grep -n "tuning\|softmax\|time_decaying_activation" -- src tests scripts pytest.ini requirements-dev.txt .gitignore docs/DEVELOPMENT.md`：0 命中。

## 后续方向

- 审阅并提交阶段 C 改动；
- 注意本机真实运行配置 `config/profile.json` 如仍为 v4，升级启动前需重建为 Profile v5；
- 按 `docs/TODO.md` 优先级推进后续功能（如多显示器支持、情境试算 / What-if 预览与矩阵验证）。
