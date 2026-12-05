// Playwright: the main user path in a real browser, against the deployed application
// (verification after a deploy, Jenkinsfile.verify). APP_URL: default http://atmos.lan.
const { defineConfig, devices } = require('@playwright/test');

module.exports = defineConfig({
  testDir: './tests',
  timeout: 30_000,
  retries: 1,                       // one retry: a slow first answer of OpenWeather is not a broken deploy
  reporter: [
    ['list'],
    ['junit', { outputFile: 'playwright-results.xml' }],
    ['html', { outputFolder: 'playwright-report', open: 'never' }],
  ],
  use: {
    baseURL: process.env.APP_URL || 'http://atmos.lan',
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
});
