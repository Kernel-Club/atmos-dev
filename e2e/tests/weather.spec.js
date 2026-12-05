// The main path of a user: open Atmos, pick a city, see its weather and the forecast.
const { test, expect } = require('@playwright/test');

test('weather and forecast of a city', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: /Real-time weather/ })).toBeVisible();

  await page.getByRole('button', { name: 'Seoul' }).click();

  await expect(page.locator('.weather-heading')).toContainText('Seoul');
  await expect(page.locator('.forecast-item:not(.ghost-item)').first()).toBeVisible();
});

test('search by name', async ({ page }) => {
  await page.goto('/');

  await page.getByPlaceholder('Search a city...').fill('Tokyo');
  await page.getByRole('button', { name: 'Search weather' }).click();

  await expect(page.locator('.weather-heading')).toContainText('Tokyo');
});
