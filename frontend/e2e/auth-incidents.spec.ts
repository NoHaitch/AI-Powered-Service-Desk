import { readFileSync } from 'node:fs'
import { randomUUID } from 'node:crypto'
import { expect, test, type Page } from '@playwright/test'

const file = process.env.DESK_AUTH_TEST_PASSWORD_FILE
if (!file) throw new Error('The test stack must provision private synthetic passwords.')
const passwords = JSON.parse(readFileSync(file, 'utf-8')) as Record<string, string>

async function login(page: Page, username: string) {
  await page.goto('/login')
  await page.getByLabel('Email or admin username').fill(`${username}@example.invalid`)
  await page.getByLabel('Password').fill(passwords[username])
  await page.getByRole('button', { name: 'Sign in' }).click()
}

test('employee submits and tracks an incident that only an authorized L1 agent can triage', async ({ browser, baseURL }) => {
  const employee = await browser.newContext({ baseURL })
  const other = await browser.newContext({ baseURL })
  const support = await browser.newContext({ baseURL })
  try {
    const maya = await employee.newPage()
    const jordan = await other.newPage()
    const alex = await support.newPage()
    await login(maya, 'maya')
    await expect(maya.getByRole('heading', { name: 'Welcome, Maya Chen' })).toBeVisible()
    await maya.setViewportSize({ width: 390, height: 844 })
    await maya.getByRole('button', { name: 'Open navigation' }).click()
    await maya.getByRole('navigation', { name: 'Mobile navigation' })
      .getByRole('link', { name: 'Report', exact: true }).click()
    await expect(maya.getByRole('heading', { name: 'Report an incident' })).toBeVisible()
    await maya.setViewportSize({ width: 1280, height: 800 })
    await expect(maya.getByRole('navigation', { name: 'Main navigation' })
      .getByRole('link', { name: 'Report', exact: true })).toHaveAttribute('aria-current', 'page')
    await maya.getByRole('button', { name: 'Submit incident' }).click()
    await expect(maya.getByLabel('Summary')).toHaveAttribute('aria-invalid', 'true')
    const summary = `Browser incident ${randomUUID()}`
    const description = '<strong data-incident-probe="yes">Synthetic VPN disconnect</strong>'
    await maya.getByLabel('Summary').fill(summary)
    await maya.getByLabel('Description').fill(description)
    await maya.getByRole('checkbox', { name: 'Request prompt review' }).check()
    await maya.getByRole('button', { name: 'Submit incident' }).click()
    await expect(maya.getByText('Incident submitted')).toBeVisible()
    await expect(maya.getByText('Pending triage')).toBeVisible()
    await expect(maya.getByText(description, { exact: true })).toBeVisible()
    await expect(maya.locator('[data-incident-probe]')).toHaveCount(0)
    const detail = new URL(maya.url()).pathname
    await maya.reload()
    await expect(maya.getByRole('heading', { name: summary })).toBeVisible()
    await maya.getByRole('link', { name: 'Back to My Tickets' }).click()
    await expect(maya.getByRole('link', { name: summary })).toBeVisible()
    await maya.getByLabel('Show').selectOption('20')
    await expect(maya.getByRole('link', { name: summary })).toBeVisible()

    await login(jordan, 'jordan')
    await expect(jordan.getByRole('heading', { name: 'Welcome, Jordan Lee' })).toBeVisible()
    await jordan.goto(detail)
    await expect(jordan.getByRole('alert')).toContainText('This incident could not be found.')
    await jordan.goto('/workspace/queue')
    await expect(jordan.getByRole('heading', { name: 'Access denied' })).toBeVisible()

    await login(alex, 'alex')
    await expect(alex.getByRole('heading', { name: 'Welcome, Alex Morgan' })).toBeVisible()
    await alex.getByRole('link', { name: 'Open intake queue' }).click()
    await alex.getByRole('checkbox', { name: 'Flagged for prompt review only' }).check()
    await alex.getByRole('link', { name: summary }).click()
    await alex.getByLabel('Impact').selectOption('low')
    await alex.getByLabel('Urgency').selectOption('high')
    await expect(alex.getByText('P3', { exact: true })).toBeVisible()
    await alex.getByRole('button', { name: 'Complete triage' }).click()
    await expect(alex.getByText('Triage completed', { exact: true })).toBeVisible()
    await maya.goto(detail)
    await expect(maya.getByText('Triaged', { exact: true })).toBeVisible()
    await expect(maya.getByText('P3', { exact: true })).toBeVisible()
    await expect(maya.getByRole('button', { name: 'Complete triage' })).toHaveCount(0)
  } finally {
    await Promise.all([employee.close(), other.close(), support.close()])
  }
})

test('profile, genuine expiration, cross-tab refresh and family logout', async ({ context, page, baseURL }) => {
  await login(page, 'priya')
  await expect(page.getByRole('heading', { name: 'Welcome, Priya Shah' })).toBeVisible()
  const before = await context.cookies([`${baseURL}/api/v1/auth/refresh`])
  expect(before.filter(({ name }) => name.startsWith('__Secure-desk-')).length).toBe(2)
  expect(before.every(({ name, httpOnly, secure, sameSite }) => !name.startsWith('__Secure-desk-')
    || (httpOnly && secure && sameSite === 'Lax'))).toBe(true)
  expect(await page.evaluate(() => ({
    firstPartyCookies: document.cookie.includes('__Secure-desk-'),
    authStorage: [...Object.keys(localStorage), ...Object.keys(sessionStorage)].some(
      (key) => key.startsWith('service-desk.auth') || key.startsWith('service-desk.preview.persona'),
    ),
  }))).toEqual({ firstPartyCookies: false, authStorage: false })
  await expect.poll(async () => (await context.cookies([`${baseURL}/api/v1/auth/me`]))
    .some(({ name }) => name === '__Secure-desk-access'), {
    timeout: (Number(process.env.DESK_AUTH_TEST_ACCESS_SECONDS ?? 5) + 5) * 1000,
  }).toBe(false)

  const other = await context.newPage()
  let rotations = 0
  for (const tab of [page, other]) {
    tab.on('response', (response) => {
      if (response.url().endsWith('/auth/refresh') && response.request().method() === 'POST') rotations++
    })
  }
  await Promise.all([page.goto('/portal/profile'), other.goto('/portal/profile')])
  for (const tab of [page, other]) {
    await expect(tab.getByRole('heading', { name: 'Profile & preferences' })).toBeVisible()
    await expect(tab.getByRole('heading', { name: 'Session security' })).toBeVisible()
  }
  expect(rotations).toBe(1)
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('heading', { name: 'Sign in to Service Desk' })).toBeVisible()
  await expect(other.getByRole('heading', { name: 'Sign-in required' })).toBeVisible()
  expect((await context.cookies([`${baseURL}/api/v1/auth/me`]))
    .some(({ name }) => name.startsWith('__Secure-desk-'))).toBe(false)
})

test('disabled identities, explicit queue grants, and localized credential errors', async ({ browser, page, baseURL }) => {
  await login(page, 'taylor')
  await expect(page.getByRole('alert')).toContainText('The sign-in details are incorrect.')
  await login(page, 'drew')
  await expect(page.getByText('You don’t have access to an L1 queue yet.')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Open intake queue' })).toHaveCount(0)
  await page.goto('/workspace/queue')
  await expect(page.getByRole('alert')).toContainText('You do not have access to this action.')
  expect(await page.getByRole('link', { name: 'Edit knowledge' }).count()).toBe(0)
  await page.getByRole('button', { name: 'Account menu' }).click()
  await page.getByRole('menuitem', { name: 'Sign out' }).click()
  await expect(page.getByRole('heading', { name: 'Sign in to Service Desk' })).toBeVisible()

  const indonesia = await browser.newContext({ locale: 'id-ID', baseURL })
  try {
    const tab = await indonesia.newPage()
    await login(tab, 'quinn')
    await expect(tab.getByRole('alert')).toContainText('Informasi masuk salah.')
  } finally {
    await indonesia.close()
  }
})

test('a visitor registers and signs in to the employee portal', async ({ page }) => {
  const email = `employee-${randomUUID()}@example.com`
  const password = `A1-${randomUUID()}`
  await page.goto('/login')
  await page.getByRole('link', { name: 'Create an account' }).click()
  await page.getByLabel('Display name').fill('New Employee')
  await page.getByLabel('Email', { exact: true }).fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByText('Account created. Sign in to continue.')).toBeVisible()
  await page.getByLabel('Email or admin username').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Welcome, New Employee' })).toBeVisible()
  await page.goto('/workspace/queue')
  await expect(page.getByRole('heading', { name: 'Access denied' })).toBeVisible()
})

test('employee searches and opens a published knowledge article', async ({ page }) => {
  await login(page, 'maya')
  await expect(page.getByRole('heading', { name: 'Welcome, Maya Chen' })).toBeVisible()
  await page.goto('/portal/knowledge')
  await expect(page.getByText('Page 1 of 2')).toBeVisible()
  await page.getByRole('button', { name: 'Next' }).click()
  await expect(page.getByText('Page 2 of 2')).toBeVisible()
  await page.getByRole('searchbox', { name: 'Search' }).fill('Check the connection')
  await page.getByRole('link', { name: 'Reconnect to the company VPN' }).click()
  await expect(page.getByRole('heading', { name: 'Reconnect to the company VPN' })).toBeVisible()
  await expect(page.getByText('Last updated')).toBeVisible()
  await page.getByRole('button', { name: 'On this page' }).click()
  await expect(page.getByRole('link', { name: 'Check the connection' })).toBeVisible()
})

test('employee submits a versioned VPN request and tracks it with an attachment', async ({ page }) => {
  await login(page, 'maya')
  await expect(page.getByRole('heading', { name: 'Welcome, Maya Chen' })).toBeVisible()
  await page.goto('/portal/catalog')
  await page.getByRole('searchbox', { name: 'Search' }).fill('VPN')
  await expect(page.getByRole('heading', { name: 'Request VPN access' })).toBeVisible()
  await page.getByRole('link', { name: 'Open request' }).click()
  await expect(page.getByRole('heading', { name: 'Service details' })).toBeVisible()
  await expect(page.getByText('2–4 business days')).toBeVisible()
  await page.getByRole('link', { name: 'Fill out request form' }).click()
  const date = page.getByLabel('Access end date')
  await expect(date).toHaveAttribute('type', 'date')
  await expect(date).not.toHaveAttribute('required')
  await page.getByLabel('Access duration').selectOption('Temporary')
  await expect(date).toHaveAttribute('required', '')
  await date.fill('2030-02-01')
  const subject = `VPN request ${randomUUID()}`
  await page.getByLabel('Internal resource or application').fill(subject)
  await page.getByLabel('Device type').selectOption('Company-managed laptop')
  await page.getByLabel('Business justification').fill('Access to a synthetic internal resource')
  await page.getByLabel('Choose files or drag and drop them here.').setInputFiles({
    name: 'vpn.txt', mimeType: 'text/plain', buffer: Buffer.from('Synthetic VPN evidence'),
  })
  await expect(page.getByText('Ready to attach')).toBeVisible()
  await page.route('**/api/v1/service-requests', (route) => route.continue({
    postData: { ...route.request().postDataJSON(), form_version: 999 },
  }), { times: 1 })
  await page.getByRole('button', { name: 'Submit request' }).click()
  await expect(page.getByRole('alert')).toContainText('This form changed.')
  await page.getByRole('button', { name: 'Reload form' }).click()
  await expect(page.getByLabel('Internal resource or application')).toHaveValue(subject)
  await expect(page.getByText('Ready to attach')).toBeVisible()
  await page.getByRole('button', { name: 'Submit request' }).click()
  await expect(page.getByText('Service request submitted')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'People' })).toBeVisible()
  await expect(page.getByText('Requester', { exact: true })).toBeVisible()
  await expect(page.getByText(/REQ-\d{6}/)).toBeVisible()
  await expect(page.getByText('2030-02-01')).toBeVisible()
  const pending = page.waitForEvent('download')
  await page.getByRole('link', { name: 'Download vpn.txt' }).click()
  const download = await pending
  expect(readFileSync(await download.path(), 'utf-8')).toBe('Synthetic VPN evidence')
  await page.getByRole('link', { name: 'Back to service requests' }).click()
  await page.getByRole('link', { name: subject }).click()
  await expect(page.getByRole('heading', { name: subject })).toBeVisible()
  await page.goto('/portal')
  await expect(page.getByRole('heading', { name: 'Your ticket overview' })).toBeVisible()
  await page.getByRole('link', { name: new RegExp(subject) }).click()
  await expect(page.getByRole('heading', { name: subject })).toBeVisible()
})

test('employee selects, removes, drops, uploads, and downloads incident attachments', async ({ page }) => {
  await login(page, 'maya')
  await expect(page.getByRole('heading', { name: 'Welcome, Maya Chen' })).toBeVisible()
  await page.goto('/portal/incidents/new')
  const chooser = page.getByLabel('Choose files or drag and drop them here.')
  await chooser.setInputFiles({ name: 'unsupported.pdf', mimeType: 'application/pdf', buffer: Buffer.from('Sample') })
  await expect(page.getByRole('alert')).toContainText('Choose a JPEG, PNG, TXT, LOG, or CSV file.')

  let release!: () => void
  const pause = new Promise<void>((resolve) => { release = resolve })
  await page.route('**/api/v1/attachments/staged/*/content', async (route) => {
    await pause
    await route.continue()
  }, { times: 1 })
  await chooser.setInputFiles({ name: 'remove.txt', mimeType: 'text/plain', buffer: Buffer.from('Remove this sample') })
  try {
    await expect(page.getByRole('progressbar', { name: 'remove.txt' })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Submit incident' })).toBeDisabled()
  } finally {
    release()
  }
  await expect(page.getByText('Ready to attach')).toBeVisible()
  await page.getByRole('button', { name: 'Remove', exact: true }).click()
  await expect(page.getByText('remove.txt')).toHaveCount(0)

  const contents = 'Diagnostic evidence\n'
  const dataTransfer = await page.evaluateHandle((text) => {
    const transfer = new DataTransfer()
    transfer.items.add(new File([text], 'diagnostic.log', { type: 'text/plain' }))
    return transfer
  }, contents)
  await chooser.dispatchEvent('drop', { dataTransfer })
  await expect(page.getByText('Ready to attach')).toBeVisible()
  await page.getByLabel('Summary').fill('Incident with attached diagnostic evidence')
  await page.getByLabel('Description').fill('Synthetic incident report')
  await page.getByRole('button', { name: 'Submit incident' }).click()
  await expect(page.getByText('Incident submitted')).toBeVisible()
  const link = page.getByRole('link', { name: 'Download diagnostic.log' })
  const pending = page.waitForEvent('download')
  await link.click()
  const download = await pending
  expect(download.suggestedFilename()).toBe('diagnostic.log')
  expect(readFileSync(await download.path(), 'utf-8')).toBe(contents)
  await page.reload()
  await expect(link).toBeVisible()
})

test('employee uploads a photo, sees it in the navbar, and restores the initials fallback', async ({ page }) => {
  await login(page, 'maya')
  await expect(page.getByRole('heading', { name: 'Welcome, Maya Chen' })).toBeVisible()
  await page.goto('/portal/profile')
  const account = page.getByRole('button', { name: 'Account menu' })
  await page.getByLabel('Upload photo').setInputFiles({
    name: 'profile.png', mimeType: 'image/png', buffer: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAIAAADYYG7QAAAASElEQVR4nO3OoQHAIBAAsYfJO3o9JhLEZYKsmW9esm8HToWkkBSSQlJICkkhKSSFpJAUkkJSSApJISkkhaSQFJJCUkgKSSH5Acu+AOCd4eE4AAAAAElFTkSuQmCC', 'base64'),
  })
  await expect(account.locator('img')).toBeVisible()
  await page.getByRole('button', { name: 'Remove photo' }).click()
  await expect(account.getByText('MC')).toBeVisible()
})

test('account loading and a long name keep the theme button in place', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await login(page, 'maya')
  await expect(page.getByRole('heading', { name: 'Welcome, Maya Chen' })).toBeVisible()
  let release!: () => void
  const holdSession = new Promise<void>((resolve) => { release = resolve })
  const longName = 'A very long employee display name that cannot fit in the navbar'
  const identity = await page.evaluate(async () => (await fetch('/api/v1/auth/me')).json())
  await page.route('**/api/v1/auth/me', async (route) => {
    await holdSession
    await route.fulfill({ json: { ...identity, display_name: longName } })
  })
  await page.goto('/portal/catalog')
  const theme = page.getByRole('button', { name: /switch to .* mode/i })
  await expect(theme).toBeVisible()
  const before = await theme.boundingBox()
  try {
    await expect(page.getByRole('link', { name: 'Sign in' })).toHaveCount(0)
  } finally {
    release()
  }
  const name = page.getByRole('button', { name: 'Account menu' }).getByText(longName)
  await expect(name).toBeVisible()
  expect(await name.evaluate((element) => element.scrollWidth > element.clientWidth)).toBe(true)
  await expect(name).toHaveAttribute('title', longName)
  expect((await theme.boundingBox())?.x).toBe(before?.x)
})

for (const [persona, total, scope] of [
  ['alex', 'Incidents in your queue', 'Ticket statistics for your L1 queue.'],
  ['sam', 'Total tickets', 'Organization-wide ticket statistics.'],
]) {
  test(`${persona} sees scoped workspace statistics and a centered collapsed logo`, async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 })
    await login(page, persona)
    await expect(page.getByText(scope, { exact: true })).toBeVisible()
    await expect(page.getByText(total, { exact: true })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Tickets by status' })).toBeVisible()
    await page.locator('[data-slot="sidebar-trigger"]').click()
    const logo = page.getByRole('link', { name: 'Service Desk overview' })
    await expect(logo).toBeVisible()
    await expect.poll(async () => {
      const icon = await logo.boundingBox()
      const header = await page.locator('[data-slot="sidebar-header"]').boundingBox()
      return icon && header ? Math.abs((icon.x + icon.width / 2) - (header.x + header.width / 2)) : Infinity
    }).toBeLessThan(1)
  })
}
