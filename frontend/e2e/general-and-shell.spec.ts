import { expect, test } from "@playwright/test"
import { mockTunaloApi } from "./support/profileApi"
import { mockPywebview } from "./support/pywebview"

test("general settings save language, theme, and autostart immediately", async ({ page }) => {
  let theme: "auto" | "light" | "dark" = "light"
  let autostart = false
  const api = await mockTunaloApi(page)
  await mockPywebview(
    page,
    async () => theme,
    async (next) => {
      theme = next
    },
    () => {},
    false,
    {
      get: async () => autostart,
      set: async (next) => {
        autostart = next
      },
    },
  )

  await page.goto("/?locale=zh")
  await expect(page.getByRole("heading", { level: 1, name: "场景与播单" })).toBeVisible()

  await page.getByRole("button", { name: "常规" }).click()
  await expect(page.getByRole("heading", { level: 1, name: "常规" })).toBeVisible()

  // Toggle autostart
  await page.getByRole("switch", { name: "开机启动" }).click()
  await expect.poll(() => autostart).toBe(true)

  // Switch theme to dark (Catppuccin Mocha)
  await page.getByRole("button", { name: "深色" }).click()
  await expect.poll(() => theme).toBe("dark")
  await expect(page.locator("html")).toHaveClass(/dark/)

  // Switch language to English and verify immediate PUT + no sidebar truncation
  await page.locator("#general-language").click()
  await page.getByRole("option", { name: "English" }).click()
  await expect.poll(() => api.getCommitted().language).toBe("en")
  await expect(page.getByRole("heading", { level: 1, name: "General" })).toBeVisible()

  // Ensure English sidebar labels fit without clipping
  const truncated = await page.evaluate(() => {
    const spans = [...document.querySelectorAll("aside nav button span.truncate")]
    return spans
      .filter((el) => el.scrollWidth > el.clientWidth + 1)
      .map((el) => el.textContent?.trim())
  })
  expect(truncated).toEqual([])
})

test("narrow viewport keeps fixed top bar and opens drawer navigation", async ({ page }) => {
  await page.setViewportSize({ width: 640, height: 780 })
  await mockTunaloApi(page)
  await page.goto("/?locale=zh&test=1")

  await expect(page.getByRole("heading", { level: 1, name: "场景与播单" })).toBeVisible()
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
  )
  expect(overflow).toBe(false)

  await page.getByRole("button", { name: "打开导航菜单" }).click()
  await page.getByRole("dialog").getByRole("button", { name: "调度风格" }).click()
  await expect(page.getByRole("heading", { level: 1, name: "调度风格" })).toBeVisible()
})
