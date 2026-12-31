import { expect, test } from "@playwright/test"
import { baseProfile, mockTunaloApi } from "./support/profileApi"

test("minimal setup gate creates initial profile and enters onboarding spotlight", async ({ page }) => {
  await mockTunaloApi(page, { initialProfile: null })
  await page.goto("/?locale=zh&test=1")

  await expect(page.getByRole("heading", { level: 1, name: "连接 Wallpaper Engine" })).toBeVisible()
  await page.getByRole("button", { name: "从 Steam 检测" }).click()
  await expect(page.getByText("共发现 4 个播单，3 个可用")).toBeVisible()

  await page.getByRole("button", { name: "开始使用 Tunalo" }).click()
  await expect(page.getByRole("dialog", { name: "绑定场景与播单" })).toBeVisible()
  await page.getByRole("button", { name: "下一步" }).click()
  await expect(page.getByRole("dialog", { name: "设置天气与地点" })).toBeVisible()
  await page.getByRole("button", { name: "下一步" }).click()
  await expect(page.getByRole("dialog", { name: "调整调度风格" })).toBeVisible()
  await page.getByRole("button", { name: "开始配置" }).click()
  await expect(page.getByRole("heading", { level: 1, name: "场景与播单" })).toBeVisible()
})

test("wallpaper page rescans playlists and mutes empty rows", async ({ page }) => {
  await mockTunaloApi(page, { initialProfile: { ...baseProfile, scenes: {} } })
  await page.goto("/?locale=zh&test=1")

  await page.getByRole("button", { name: "Wallpaper Engine" }).click()
  await expect(page.getByRole("button", { name: "验证" })).toBeVisible()
  await expect(page.getByRole("button", { name: "从 Steam 检测" })).toBeVisible()
  await page.getByRole("button", { name: "验证" }).click()
  await expect(page.getByText("路径有效", { exact: true })).toBeVisible()
  await expect(page.locator("[data-sonner-toast]")).toHaveCount(0)
  await expect(page.getByText("共发现 4 个播单，3 个可用")).toBeVisible()
  await expect(page.getByRole("cell", { name: "EMPTY_LIST" })).toBeVisible()
  await expect(page.getByRole("cell", { name: "无壁纸" })).toBeVisible()

  await page.getByRole("button", { name: "从 Steam 检测" }).click()
  await expect(page.getByText("已从 Steam 检测到路径", { exact: true })).toBeVisible()
  await expect(page.locator("[data-sonner-toast]")).toHaveCount(0)

  await page.getByRole("button", { name: "重新扫描播单" }).click()
  await expect(page.locator("[data-sonner-toast]").getByText("已刷新播单列表", { exact: true })).toBeVisible()
  await expect(page.getByText("已从 Steam 检测到路径", { exact: true })).toBeVisible()
})
