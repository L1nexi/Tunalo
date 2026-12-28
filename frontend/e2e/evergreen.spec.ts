import { expect, test } from "@playwright/test"
import type { Profile } from "../src/api/profile"
import { mockSetupApi, profile, saveSettings } from "./support/profileApi"

const playlists = [
  { name: "CASUAL_ANIME", item_count: 60 },
  { name: "FRIEREN", item_count: 24 },
  { name: "PHOTO_SET", item_count: 15 },
]

test("常驻播单支持双 Tab 切换、播单去重、1%~100% 校验及总额超 100% 拦截", async ({ page }) => {
  await mockSetupApi(page, true, profile, playlists)
  await page.goto("/?locale=zh&test=1")
  await page.getByRole("navigation").getByRole("button", { name: "场景绑定", exact: true }).click()

  await expect(page.getByRole("tab", { name: "情境场景 (1)" })).toHaveAttribute("aria-selected", "true")
  await page.getByRole("tab", { name: "常驻播单 (0)" }).click()
  await expect(page.getByText("还没有常驻播单")).toBeVisible()

  const addButton = page.getByRole("tabpanel", { name: /常驻播单/ }).getByRole("button", { name: "添加常驻播单", exact: true }).first()
  await addButton.click()
  await page.getByRole("button", { name: "添加常驻播单: 播放列表" }).click()
  await page.getByRole("option", { name: "FRIEREN" }).click()
  const firstShare = page.getByRole("spinbutton", { name: "FRIEREN: 固定占比" })
  await firstShare.fill("60")
  await expect(page.getByText("常驻共占 60%，其余 40% 归情境调度")).toBeVisible()

  await addButton.click()
  await page.getByRole("button", { name: "添加常驻播单: 播放列表" }).click()
  await expect(page.getByRole("option", { name: "FRIEREN" })).toHaveCount(0)
  await page.getByRole("option", { name: "PHOTO_SET" }).click()
  const secondShare = page.getByRole("spinbutton", { name: "PHOTO_SET: 固定占比" })
  await secondShare.fill("50")

  await expect(page.getByText("常驻总占比为 110%，不能超过 100%。")).toBeVisible()
  await expect(page.getByRole("button", { name: "保存并应用", exact: true })).toBeDisabled()

  await secondShare.fill("0")
  await expect(page.getByText("请输入 1% 到 100% 之间的整数。")).toBeVisible()
  await expect(page.getByRole("button", { name: "保存并应用", exact: true })).toBeDisabled()

  await secondShare.fill("")
  await expect(page.getByText("请输入 1% 到 100% 之间的整数。")).toBeVisible()
  await expect(page.getByRole("button", { name: "保存并应用", exact: true })).toBeDisabled()

  await secondShare.fill("150")
  await expect(page.getByText("常驻总占比为 210%，不能超过 100%。")).toBeVisible()
  await expect(page.getByRole("button", { name: "保存并应用", exact: true })).toBeDisabled()

  await secondShare.fill("20")
  await expect(page.getByText("常驻共占 80%，其余 20% 归情境调度")).toBeVisible()
  const saved = await saveSettings(page)
  const values = Object.values(saved.evergreen).sort((a, b) => a.playlist.localeCompare(b.playlist))
  expect(values).toEqual([
    { playlist: "FRIEREN", share: 0.6 },
    { playlist: "PHOTO_SET", share: 0.2 },
  ])
})

test("常驻共占 100% 且有情境场景时，保存前弹出确认并支持取消或继续", async ({ page }) => {
  await mockSetupApi(page, true, profile, playlists)
  await page.goto("/?locale=zh&test=1")
  await page.getByRole("navigation").getByRole("button", { name: "场景绑定", exact: true }).click()
  await page.getByRole("tab", { name: "常驻播单 (0)" }).click()

  await page.getByRole("tabpanel", { name: /常驻播单/ }).getByRole("button", { name: "添加常驻播单", exact: true }).first().click()
  await page.getByRole("button", { name: "添加常驻播单: 播放列表" }).click()
  await page.getByRole("option", { name: "FRIEREN" }).click()
  await page.getByRole("spinbutton", { name: "FRIEREN: 固定占比" }).fill("100")

  await expect(page.getByText("常驻共占 100%，已配置的情境场景暂不会参与分配。")).toBeVisible()

  const saveButton = page.getByRole("button", { name: "保存并应用", exact: true })
  await saveButton.click()
  const dialog = page.getByRole("alertdialog", { name: "常驻播单共占 100%" })
  await expect(dialog).toBeVisible()
  await dialog.getByRole("button", { name: "取消", exact: true }).click()
  await expect(dialog).toBeHidden()
  await expect(saveButton).toBeEnabled()

  const responsePromise = page.waitForResponse(
    (response) => response.request().method() === "PUT" && new URL(response.url()).pathname === "/api/profile",
  )
  await saveButton.click()
  await dialog.getByRole("button", { name: "确定继续", exact: true }).click()
  const response = await responsePromise
  expect(response.ok()).toBe(true)
  await expect(saveButton).toBeDisabled()
  const saved = response.request().postDataJSON() as Profile
  expect(Object.values(saved.evergreen)).toEqual([{ playlist: "FRIEREN", share: 1 }])
  expect(Object.keys(saved.scenes)).toEqual(["day_work"])
})

test("仅配置常驻播单、无情境场景时可以合法保存并在草稿页显示变更", async ({ page }) => {
  await mockSetupApi(page, true, profile, playlists)
  await page.goto("/?locale=zh&test=1")
  await page.getByRole("navigation").getByRole("button", { name: "场景绑定", exact: true }).click()

  await page.getByRole("button", { name: "移除: 日间工作", exact: true }).click()
  await page.getByRole("tab", { name: "常驻播单 (0)" }).click()
  await page.getByRole("tabpanel", { name: /常驻播单/ }).getByRole("button", { name: "添加常驻播单", exact: true }).first().click()
  await page.getByRole("button", { name: "添加常驻播单: 播放列表" }).click()
  await page.getByRole("option", { name: "FRIEREN" }).click()
  await page.getByRole("spinbutton", { name: "FRIEREN: 固定占比" }).fill("30")

  await page.getByRole("navigation").getByRole("button", { name: /查看配置草稿/ }).click()
  await expect(page.getByText("常驻 · FRIEREN")).toBeVisible()
  await expect(page.getByText("未启用 → FRIEREN · 30%")).toBeVisible()
  await page.getByText("查看当前草稿全部设置").click()
  await expect(page.getByText("共 1 个，合计 30%，其余 70% 归情境调度")).toBeVisible()

  const saved = await saveSettings(page)
  expect(saved.scenes).toEqual({})
  expect(Object.values(saved.evergreen)).toEqual([{ playlist: "FRIEREN", share: 0.3 }])
})

test("常驻播单失效时，草稿页区分失效绑定并直达常驻 Tab 聚焦选择器", async ({ page }) => {
  await mockSetupApi(
    page,
    true,
    {
      ...profile,
      evergreen: { ev_missing: { playlist: "MISSING_PL", share: 0.25 } },
    },
    playlists,
  )
  await page.goto("/?locale=zh&test=1")
  await page.getByRole("navigation").getByRole("button", { name: /查看配置草稿/ }).click()
  await page.getByText("查看当前草稿全部设置").click()
  await expect(page.getByText("共 1 个，合计 25%，其余 75% 归情境调度，1 个绑定失效")).toBeVisible()
  await page.getByRole("button", { name: "MISSING_PL: 绑定失效", exact: true }).click()

  await expect(page.getByRole("tab", { name: "常驻播单 (1)" })).toHaveAttribute("aria-selected", "true")
  await expect(page.getByRole("button", { name: "MISSING_PL: 播放列表" })).toBeFocused()
})

test("仅常驻配置出错时，从草稿页缺失项跳转自动切到常驻 Tab 并聚焦失效控件", async ({ page }) => {
  await mockSetupApi(
    page,
    true,
    {
      ...profile,
      evergreen: { ev_missing: { playlist: "MISSING_PL", share: 0.25 } },
    },
    playlists,
  )
  await page.goto("/?locale=zh&test=1")
  await page.getByRole("navigation").getByRole("button", { name: /查看配置草稿/ }).click()
  await page.getByRole("alert").getByRole("button", { name: "场景绑定", exact: true }).click()

  await expect(page.getByRole("tab", { name: "常驻播单 (1)" })).toHaveAttribute("aria-selected", "true")
  await expect(page.getByRole("button", { name: "MISSING_PL: 播放列表" })).toBeFocused()
})

test("无可用播单时从草稿页定位失效常驻项，会切到常驻 Tab 并回退聚焦占比输入框", async ({ page }) => {
  await mockSetupApi(
    page,
    true,
    {
      ...profile,
      evergreen: { ev_missing: { playlist: "MISSING_PL", share: 0.25 } },
    },
    [],
  )
  await page.goto("/?locale=zh&test=1")
  await page.getByRole("navigation").getByRole("button", { name: /查看配置草稿/ }).click()
  await page.getByText("查看当前草稿全部设置").click()
  await page.getByRole("button", { name: "MISSING_PL: 绑定失效", exact: true }).click()

  await expect(page.getByRole("tab", { name: "常驻播单 (1)" })).toHaveAttribute("aria-selected", "true")
  await expect(page.getByRole("spinbutton", { name: "MISSING_PL: 固定占比" })).toBeFocused()
})
