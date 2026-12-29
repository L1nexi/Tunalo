# 工作交接

更新时间：2026-12-30。分支：`dev`，基线提交：`98d30a1`。

## 当前任务

Tunalo 前端现代化重写、非阻塞 Profile 放宽与 ADR-0009 落地已全部完成并通过全量验证，待审阅提交。

### 已完成范围

- **文档与领域术语（ADR-0009）**：
  - 新增 [ADR-0009](../../docs/adr/0009-non-blocking-profile-and-autosave-settings.md)，修订 [ADR-0001](../../docs/adr/0001-productization-server-and-profile-editor.md) 与 [docs/index.md](../../docs/index.md)；
  - 更新 [CONTEXT.md](../../CONTEXT.md)（`leisure` 官方中文由「娱乐」统一为「休闲」）；
  - 更新 [CHANGELOG.md](../../CHANGELOG.md) `[Unreleased]` 与 [docs/TODO.md](../../docs/TODO.md)（关闭「修正同页校验后的字段焦点」）。
- **后端非阻塞放宽**：
  - 保持 Profile `version: 5` 向后兼容，放宽 `weather.location` 可为 `None`、`scenes` 与 `evergreen` 可同时为空（`src/configurations/profile.py`、`profile_compiler.py`）；
  - `POST`/`PUT /api/profile` 仅在目标坐标非空且未跳过校验时请求 Open-Meteo（`src/server/routes/profile.py`）；
  - `WeatherReminder` 在 `context.weather is None` 时重置逾期计时（`src/app/weather_reminder.py`）；
  - `ensure_initial_profile` 自动探测 `wallpaper64.exe`，成功即自动创建初始 Profile 入驻托盘并附带 `--onboarding` / `?onboarding=1` 打开设置窗展示 3 步聚光灯引导（`src/app/startup.py`、`session.py`、`main.py`、`src/ui/webview.py`）。
- **前端整体重写（`frontend/src/settings/`）**：
  - 主题升级为 Catppuccin Latte（浅色）与 Catppuccin Mocha（深色），新增 `--control-border` 确保全部静止控件与焦点环通过 WCAG 1.4.11（实测深色 `3.08:1` / 浅色 `3.37:1`，聚焦 `7.40:1` / `6.16:1`）；
  - 修复 `theme.ts` 无 pywebview 时 300ms 回退 `localStorage` 避免浏览器开发态白屏；清理 `ui/` 遗留 `rounded-2xl`/`3xl`、`border-l-4`、`w-4 h-4` 与误装的 `cn` 包；修复 `Checkbox` 半选态与 `Switch` 高对比边框；
  - 拆解为 `SettingsShell`（3 组 6 页紧凑侧栏 + 居中画布 + 窄窗 `<768px` 固定顶栏与 `Sheet` 抽屉）、`MinimalSetupGate`、`OnboardingSpotlight` 与 6 个现代化水平分组页面（`常规`、`Wallpaper Engine`、`天气与地点`、`场景与播单`、`调度风格`、`活动识别`）；
  - 实现纯 TS `HistoryStack`（30 步 `Ctrl+Z` / `Ctrl+Shift+Z` / `Ctrl+Y`）与串行合并 `AutosaveCoordinator`（离散即时保存、坐标/等待时间失焦或 `Ctrl+S` 验证、局部非法态暂挂、历史已验证坐标撤销免重验）；
  - 移除旧 `frontend/src/setup/` 与 15 个细碎旧 E2E，建立双层测试缝（Seam 1: Vitest 单测；Seam 2: 6 个场景化 Playwright E2E）。

## 本轮验证

- `.\.venv\Scripts\python.exe -m pytest -q`：`458 passed`
- `.\.venv\Scripts\python.exe -m ruff check .`：`All checks passed!`
- `.\.venv\Scripts\python.exe -m ruff format --check .`：`109 files already formatted`
- `cd frontend && npm run type-check && npm run build-only`：通过（Vite clean build）
- `cd frontend && npm run test:unit`：`2 passed (10 tests)`
- `cd frontend && npm run test:e2e -- --reporter=line --workers=2`：`11 passed`
- `impeccable.exe detect --json frontend/src`：退出码 `0`，输出 `[]`
- 实机截图（14 张，含 Latte/Mocha/EN/640px/聚光灯/级联菜单/行内编辑/常驻超限红条）与对比度脚本核验通过：天气状态图标 `16×16`、英文侧栏零截断、窄窗零横向溢出。

## 下一步

- 审阅并提交本次改动；
- 按需实机双击启动 `main.py` 验证 Windows 托盘与 WebView2 窗口（含首次无 `profile.json` 时的自动探测与聚光灯引导）。
