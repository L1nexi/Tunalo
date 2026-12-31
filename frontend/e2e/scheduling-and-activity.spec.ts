import { expect, test } from "@playwright/test"
import { mockTunaloApi } from "./support/profileApi"

test("horizontal preference cascade and disturbance timing autosave", async ({ page }) => {
  const api = await mockTunaloApi(page)
  await page.goto("/?locale=zh&test=1")

  await page.getByRole("button", { name: "调度风格" }).click()
  await expect(page.getByRole("heading", { level: 1, name: "调度风格" })).toBeVisible()

  // Move activity into a new priority tier via chip dropdown
  await page.locator("#cascade-chip-activity").click()
  await page.getByRole("menuitem", { name: "移至新建层级" }).click()
  await expect.poll(() => api.getCommitted().matching.preference_tiers).toEqual([["weather"], ["activity"]])

  // Pick a quick suggestion for cycle interval and type a custom startup wait
  await page.getByRole("button", { name: "选择基础轮换间隔常用值" }).click()
  await page.getByRole("menuitem", { name: "60 分钟（1 小时）" }).click()
  await expect.poll(() => api.getCommitted().disturbance.cycle_interval_minutes).toBe(60)

  await page.locator("#startup_grace_seconds").fill("45")
  await page.locator("#startup_grace_seconds").blur()
  await expect.poll(() => api.getCommitted().disturbance.startup_grace_seconds).toBe(45)
})

test("preference cascade supports pointer drag-and-drop without opening dropdown menu on release", async ({ page }) => {
  const api = await mockTunaloApi(page)
  await page.goto("/?locale=zh&test=1")

  await page.getByRole("button", { name: "调度风格" }).click()
  const activityChip = page.locator("#cascade-chip-activity")
  const addTierZone = page.locator("#cascade-add-tier")
  const from = await activityChip.boundingBox()
  const to = await addTierZone.boundingBox()
  expect(from && to).toBeTruthy()

  await page.mouse.move(from!.x + from!.width / 2, from!.y + from!.height / 2)
  await page.mouse.down()
  await page.mouse.move(from!.x + from!.width / 2 + 12, from!.y + from!.height / 2, { steps: 3 })
  await page.mouse.move(to!.x + to!.width / 2, to!.y + to!.height / 2, { steps: 6 })
  await page.mouse.up()

  await expect.poll(() => api.getCommitted().matching.preference_tiers).toEqual([["weather"], ["activity"]])
  await expect(page.getByRole("menu")).toBeHidden()

  // Dragging and releasing on its own tier must NOT spuriously open the dropdown menu
  const weatherChip = page.locator("#cascade-chip-weather")
  const weatherBox = await weatherChip.boundingBox()
  expect(weatherBox).toBeTruthy()
  await page.mouse.move(weatherBox!.x + weatherBox!.width / 2, weatherBox!.y + weatherBox!.height / 2)
  await page.mouse.down()
  await page.mouse.move(weatherBox!.x + weatherBox!.width / 2 + 10, weatherBox!.y + weatherBox!.height / 2 + 4, { steps: 3 })
  await page.mouse.move(weatherBox!.x + weatherBox!.width / 2, weatherBox!.y + weatherBox!.height / 2, { steps: 3 })
  await page.mouse.up()
  await expect(page.getByRole("menu")).toBeHidden()
})

test("activity rules normalize .exe duplicates and block conflicting rules", async ({ page }) => {
  const api = await mockTunaloApi(page)
  await page.goto("/?locale=zh&test=1")

  await page.getByRole("button", { name: "活动识别" }).click()
  await page.getByRole("button", { name: "匹配规则说明" }).hover()
  await expect(page.getByRole("tooltip")).toContainText("窗口标题关键词优先于进程名")
  await page.locator("#work-processes").fill("CODE")
  await page.keyboard.press("Enter")
  await expect(page.getByText("该规则已在当前列表中。")).toBeVisible()

  await page.locator("#leisure-processes").fill("steam.exe")
  await page.keyboard.press("Enter")
  await expect.poll(() => api.getCommitted().activity?.leisure_processes).toEqual(["steam.exe"])

  await page.locator("#work-processes").fill("STEAM")
  await page.keyboard.press("Enter")
  await expect(page.getByText("该规则已在另一组中，无法重复添加。")).toBeVisible()

  await page.getByRole("button", { name: "快速导入应用组" }).click()
  await expect(page.getByText("AI 与 Agent", { exact: true })).toBeVisible()
  await expect(page.getByText("游戏平台", { exact: true })).toBeVisible()
  await page.getByRole("button", { name: "导入工作" }).first().click()
  await expect.poll(() => (api.getCommitted().activity?.work_processes.length ?? 0)).toBeGreaterThan(1)
  await page.getByRole("button", { name: "导入工作" }).first().click()
  await expect
    .poll(() => api.getCommitted().activity?.work_processes)
    .toEqual(expect.arrayContaining(["chatgpt", "antigravity"]))
  expect(api.getCommitted().activity?.work_title_keywords).toEqual([])
})
