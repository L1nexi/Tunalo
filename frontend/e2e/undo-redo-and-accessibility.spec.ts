import { expect, test } from "@playwright/test"
import { mockTunaloApi } from "./support/profileApi"

test("Ctrl+Z and Ctrl+Shift+Z undo/redo with toasts, keep landmarks sibling, and preserve native input undo", async ({ page }) => {
  const api = await mockTunaloApi(page)
  await page.goto("/?locale=zh&test=1")

  // Verify aside and main are sibling landmarks
  const asideInsideMain = await page.evaluate(() => Boolean(document.querySelector("main aside")))
  expect(asideInsideMain).toBe(false)

  await expect(page.getByTitle("日间工作")).toBeVisible()
  await page.getByRole("button", { name: "移除: 日间工作" }).click()
  await expect.poll(() => Object.keys(api.getCommitted().scenes).length).toBe(0)

  // Ctrl+Z inside a text input should NOT undo the profile scene removal
  const searchInput = page.getByPlaceholder("搜索场景或播单")
  await searchInput.fill("abc")
  await page.keyboard.press("Control+z")
  expect(Object.keys(api.getCommitted().scenes).length).toBe(0)

  // Focus outside input and undo / redo profile change
  await page.locator("#settings-page-heading").click()
  await page.keyboard.press("Control+z")
  await expect(page.getByText("已撤销：移除场景「日间工作」")).toBeVisible()
  await expect.poll(() => Object.keys(api.getCommitted().scenes).length).toBe(1)

  await page.keyboard.press("Control+Shift+z")
  await expect(page.getByText("已重做：移除场景「日间工作」")).toBeVisible()
  await expect.poll(() => Object.keys(api.getCommitted().scenes).length).toBe(0)
})

test("language switch undo/redo toasts stay single-language", async ({ page }) => {
  const api = await mockTunaloApi(page)
  await page.goto("/?locale=zh&test=1")

  await page.getByRole("button", { name: "常规" }).click()
  await page.locator("#general-language").click()
  await page.getByRole("option", { name: "English" }).click()
  await expect.poll(() => api.getCommitted().language).toBe("en")

  await page.locator("#settings-page-heading").click()
  await page.keyboard.press("Control+z")
  await expect(page.getByText("已撤销：切换语言为英文")).toBeVisible()
  await expect.poll(() => api.getCommitted().language).toBe("zh")

  await page.keyboard.press("Control+Shift+z")
  await expect(page.getByText("Redone: Switch language to English")).toBeVisible()
  await expect.poll(() => api.getCommitted().language).toBe("en")
})

test("unbound scene does not block unrelated saves, Ctrl+S flushes evergreen share, and native close guard tracks dirty state", async ({ page }) => {
  const api = await mockTunaloApi(page)
  await page.goto("/?locale=zh&test=1")

  // Clean state does not trigger discard dialog
  await page.evaluate(() => window.dispatchEvent(new CustomEvent("tunalo:native-close-request")))
  await expect(page.getByText("放弃未保存的改动？")).toBeHidden()

  // Stage an unbound preset scene (single click auto-closes menu)
  await page.locator("#add-scene-button").click()
  await page.getByRole("menuitem", { name: "天气" }).hover()
  await page.getByRole("menuitem", { name: "雨天" }).click()
  await expect(page.getByRole("menu", { name: "添加场景" })).toBeHidden()

  // Discrete valid change on another page still commits immediately
  await page.getByRole("button", { name: "调度风格" }).click()
  await page.getByRole("button", { name: "选择基础轮换间隔常用值" }).click()
  await page.getByRole("menuitem", { name: "60 分钟（1 小时）" }).click()
  await expect.poll(() => api.getCommitted().disturbance.cycle_interval_minutes).toBe(60)

  // Dirty unbound scene triggers close confirmation
  await page.evaluate(() => window.dispatchEvent(new CustomEvent("tunalo:native-close-request")))
  await expect(page.getByText("放弃未保存的改动？")).toBeVisible()
  await page.getByRole("button", { name: "继续编辑" }).click()

  // Remove unbound scene, then verify un-scanned Wallpaper Engine path triggers close guard
  await page.getByRole("button", { name: "场景与播单" }).click()
  await page.getByRole("button", { name: "移除: 雨天" }).click()
  await expect.poll(() => Object.keys(api.getCommitted().scenes).length).toBe(1)

  await page.getByRole("button", { name: "Wallpaper Engine" }).click()
  await page.locator("#wallpaper-engine-path").fill("D:\\Steam\\wallpaper64.exe")
  await page.evaluate(() => window.dispatchEvent(new CustomEvent("tunalo:native-close-request")))
  await expect(page.getByText("放弃未保存的改动？")).toBeVisible()
  await page.getByRole("button", { name: "继续编辑" }).click()

  // Ctrl+S flushes active evergreen share edit without blur
  await page.getByRole("button", { name: "场景与播单" }).click()
  await page.getByRole("tab", { name: /常驻播单/ }).click()
  await page.locator("#add-evergreen-button").click()
  await page.locator("[id^='evergreen-playlist-']").first().click()
  await page.getByRole("option", { name: "CASUAL_ANIME" }).click()
  await expect.poll(() => Object.keys(api.getCommitted().evergreen).length).toBe(1)

  const shareInput = page.locator("[id^='evergreen-share-']").first()
  await shareInput.fill("35")
  await page.keyboard.press("Control+s")
  await expect
    .poll(() => Object.values(api.getCommitted().evergreen)[0]?.share)
    .toBeCloseTo(0.35, 2)
})
