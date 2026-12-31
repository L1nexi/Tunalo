import { expect, test } from "@playwright/test"
import { mockTunaloApi } from "./support/profileApi"

test("cascading preset submenu adds scene, inline editor updates, and combobox saves on Enter", async ({ page }) => {
  const api = await mockTunaloApi(page)
  await page.goto("/?locale=zh&test=1")

  // Open cascading preset menu: single click adds & closes menu automatically
  await page.locator("#add-scene-button").click()
  await page.getByRole("menuitem", { name: "天气" }).hover()
  await page.getByRole("menuitem", { name: "雨天" }).click()
  await expect(page.getByRole("menu", { name: "添加场景" })).toBeHidden()

  await expect(page.getByTitle("雨天")).toBeVisible()
  await expect(page.getByText("未绑定播单", { exact: true })).toBeVisible()
  await expect(page.locator("[data-sonner-toast]")).toHaveCount(0)

  // Ctrl+Click keeps the cascading submenu open for multi-select
  await page.locator("#add-scene-button").click()
  await page.getByRole("menuitem", { name: "天气" }).hover()
  await page.getByRole("menuitem", { name: "晴空" }).click({ modifiers: ["Control"] })
  await expect(page.getByRole("menu").first()).toBeVisible()
  await page.getByRole("menuitem", { name: "雪天" }).click()
  await expect(page.getByRole("menu", { name: "添加场景" })).toBeHidden()
  await expect(page.getByTitle("晴空")).toBeVisible()
  await expect(page.getByTitle("雪天")).toBeVisible()

  // Bind playlist via keyboard filter + Enter
  const picker = page.getByRole("button", { name: "雨天", exact: true })
  await picker.click()
  await page.getByPlaceholder("搜索播单").fill("LOFI")
  await page.keyboard.press("Enter")

  await expect
    .poll(() => Object.values(api.getCommitted().scenes).find((s) => s.name === "雨天")?.playlist)
    .toBe("LOFI_RAIN")

  // Inline edit existing scene without modal dialog
  await page.getByRole("button", { name: "编辑: 雨天" }).click()
  await page.locator("#inline-scene-name").fill("雨夜窗景")
  await page.getByRole("button", { name: "完成" }).click()
  await expect(page.getByText("雨夜窗景", { exact: true })).toBeVisible()
  await expect
    .poll(() => Object.values(api.getCommitted().scenes).some((s) => s.name === "雨夜窗景"))
    .toBe(true)
})

test("evergreen overflow blocks save with red alert and scales back to 100%", async ({ page }) => {
  const api = await mockTunaloApi(page)
  await page.goto("/?locale=zh&test=1")

  await page.getByRole("tab", { name: /常驻播单/ }).click()
  await expect(page.getByRole("button", { name: "添加常驻播单" })).toHaveCount(1)
  await page.locator("#add-evergreen-button").click()
  const firstPicker = page.locator("[id^='evergreen-playlist-']").first()
  await firstPicker.click()
  await page.getByRole("option", { name: "CASUAL_ANIME" }).click()

  await page.locator("#add-evergreen-button").click()
  const secondPicker = page.locator("[id^='evergreen-playlist-']").nth(1)
  await secondPicker.click()
  await page.getByRole("option", { name: "LOFI_RAIN" }).click()
  await expect(page.getByText("常驻共占 40%", { exact: true })).toBeVisible()
  await expect(page.getByText("情境调度 60%", { exact: true })).toBeVisible()

  const firstShare = page.locator("[id^='evergreen-share-']").first()
  await firstShare.fill("95")
  await firstShare.blur()
  await expect(page.getByText("常驻共占 115%", { exact: true })).toBeVisible()
  await expect(page.getByText("总占比不能超过 100%", { exact: true })).toBeVisible()
  // Committed state remains at the previous valid total (20% + 20% = 40%)
  const committedTotalBeforeScale = Object.values(api.getCommitted().evergreen).reduce(
    (sum, entry) => sum + Math.round(entry.share * 100),
    0,
  )
  expect(committedTotalBeforeScale).toBe(40)

  await page.getByRole("button", { name: "缩放到 100%" }).click()
  await expect
    .poll(() => {
      const values = Object.values(api.getCommitted().evergreen)
      const total = values.reduce((sum, entry) => sum + Math.round(entry.share * 100), 0)
      return total
    })
    .toBe(100)
})

test("combobox supports Tab selection and empty custom scene name shows validation without page errors", async ({ page }) => {
  const pageErrors: string[] = []
  page.on("pageerror", (error) => pageErrors.push(error.message))

  const api = await mockTunaloApi(page)
  await page.goto("/?locale=zh&test=1")

  // Open custom scene creator, verify live natural-language preview, and submit empty name
  await page.locator("#add-scene-button").click()
  await page.getByRole("menuitem", { name: "自定义场景…" }).click()
  await page.getByRole("button", { name: "完成" }).click()
  await expect(page.getByText("请填写场景名称。")).toBeVisible()
  expect(pageErrors).toEqual([])

  await page.getByRole("button", { name: "夜晚", exact: true }).click()
  await page.getByRole("button", { name: "雨", exact: true }).click()
  await page.getByRole("button", { name: "雪", exact: true }).click()
  await expect(page.locator("#inline-scene-name")).toHaveValue("夜晚 · 雨 或 雪")
  await expect(page.getByText("已选 2 组条件，需同时满足", { exact: true })).toBeVisible()
  await page.locator("#inline-scene-name").fill("雨夜窗景")
  await expect(page.getByText("同时满足：夜晚 · 雨 或 雪", { exact: true })).toBeVisible()
  await page.getByRole("button", { name: "取消" }).click()

  // Rebind existing scene using Tab completion
  const picker = page.getByRole("button", { name: "日间工作", exact: true })
  await picker.click()
  await page.getByPlaceholder("搜索播单").fill("LOFI")
  await page.keyboard.press("Tab")
  await expect
    .poll(() => Object.values(api.getCommitted().scenes)[0]?.playlist)
    .toBe("LOFI_RAIN")
})
