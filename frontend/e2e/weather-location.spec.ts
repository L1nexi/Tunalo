import { expect, test } from "@playwright/test"
import { mockTunaloApi } from "./support/profileApi"

test("weather coordinates validate on blur and support unreachable fallback", async ({ page }) => {
  let failWeather = true
  const api = await mockTunaloApi(page, {
    onPut: (profile, query) => {
      if (failWeather && query.get("allow_unverified_weather") !== "1" && profile.weather.location !== null) {
        return { status: 503, body: { error: "weather_validation_unavailable", reason: "timeout" } }
      }
      return null
    },
  })

  await page.goto("/?locale=zh&test=1")
  await page.getByRole("button", { name: "天气与地点" }).click()

  await expect(page.getByRole("button", { name: "估算经纬度" })).toHaveCount(0)
  await expect(page.getByRole("button", { name: "打开地图" })).toHaveCount(0)
  await page.getByRole("button", { name: "经纬度用途说明" }).hover()
  await expect(page.getByRole("tooltip")).toContainText("Tunalo 使用经纬度感知你周围的环境变化，让壁纸切换更贴合当下。")

  await page.locator("#weather-latitude").fill("35.68")
  await page.locator("#weather-longitude").fill("139.76")
  await page.locator("#weather-longitude").blur()

  await expect(page.getByText("连接超时")).toBeVisible()
  await expect(page.getByRole("button", { name: "仍先保存坐标" })).toBeVisible()

  await page.getByRole("button", { name: "仍先保存坐标" }).click()
  await expect.poll(() => api.getCommitted().weather.location?.latitude).toBe(35.68)
  await expect(page.getByText("坐标已保存（暂未验证天气连接）")).toBeVisible()
  await expect(page.getByText("天气连接正常")).toBeHidden()

  // Clearing both coordinate inputs saves location: null; Ctrl+Z restores unverified coordinates cleanly while offline
  await page.locator("#weather-latitude").fill("")
  await page.locator("#weather-longitude").fill("")
  await page.locator("#weather-longitude").blur()
  await expect.poll(() => api.getCommitted().weather.location).toBeNull()

  await page.locator("#settings-page-heading").click()
  await page.keyboard.press("Control+z")
  await expect.poll(() => api.getCommitted().weather.location?.latitude).toBe(35.68)
  await expect(page.getByText("坐标已保存（暂未验证天气连接）")).toBeVisible()
  await expect(page.getByText("连接超时")).toBeHidden()
})

test("weather test button reports live weather with sized status icon", async ({ page }) => {
  await mockTunaloApi(page)
  await page.goto("/?locale=zh&test=1")
  await page.getByRole("button", { name: "天气与地点" }).click()

  await page.locator("#weather-test-button").click()
  await expect(page.getByText("天气连接正常 · 当前天气：小雨")).toBeVisible()

  const iconWidth = await page.evaluate(() => {
    const svg = document.querySelector("main [role='status'] svg")
    return svg ? Math.round(svg.getBoundingClientRect().width) : 0
  })
  expect(iconWidth).toBeGreaterThan(0)
  expect(iconWidth).toBeLessThanOrEqual(18)
})
