import { test, expect } from '@playwright/test'

test.beforeEach(async ({page})=>{ await page.route('**/api/auth/session', route=>route.fulfill({json:{enabled:false,configured:true,authenticated:false,csrf:null}})) })

const services = [{name:'Jellyfin',port:8096,available:true},{name:'Recyclarr',port:null,available:false}]
const overview = {available:true,stale:false,snapshot:{schema:1,generated_at:1700000000,
  host:{cpu_percent:25,logical_cpus:8,memory_total:8589934592,memory_available:4294967296,load_1m:0.5},
  storage:{filesystems:[{id:1,total:107374182400,free:53687091200,mounts:3,used_percent:50}],same_device_candidate:true,unavailable_mounts:0},
  applications:{radarr:{queue:{total:3,sampled:3,no_progress_30m:1}}},alerts:{storage:0,indexers:1,downloads:1,applications:0}}}

test('renders real components, locale, service links and responsive layout', async ({page}) => {
  const errors: string[] = []
  page.on('pageerror', e => errors.push(e.message))
  await page.route('**/api/status', route => route.fulfill({json:services}))
  await page.route('**/api/overview', route => route.fulfill({json:overview}))
  await page.goto('/?lang=pt-BR')
  await expect(page.getByRole('heading',{name:'Visão geral'})).toBeVisible()
  await expect(page.getByRole('link',{name:/Jellyfin/})).toHaveAttribute('href','http://127.0.0.1:8096/')
  await expect(page.locator('#metrics')).toContainText('25%')
  await expect(page.locator('#disk-grid')).toContainText('50 GiB')
  await expect(page.locator('#queue-body')).toContainText('3 (3 amostrados)')
  await expect(page.locator('#service-grid a')).toHaveCount(1)
  await page.locator('#locale').selectOption('en')
  await expect(page.getByRole('heading',{name:'Overview'})).toBeVisible()
  await page.setViewportSize({width:390,height:844})
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
  expect(errors).toEqual([])
})
test('stale snapshot and missing response are distinguishable', async ({page}) => {
  await page.route('**/api/status', route => route.fulfill({json:services}))
  await page.route('**/api/overview', route => route.fulfill({json:{...overview,stale:true}}))
  await page.goto('/?lang=en')
  await expect(page.locator('#notice')).toContainText('Stale data')
  await page.unroute('**/api/overview')
  await page.route('**/api/overview', route => route.fulfill({status:503,json:{available:false,stale:true,snapshot:null}}))
  await page.getByRole('button',{name:'Refresh'}).click()
  await expect(page.locator('#notice')).toContainText('No snapshot')
})

test('optional password gate blocks metrics until login and clears them on logout',async({page})=>{
  const locked={enabled:true,configured:true,authenticated:false,csrf:null}
  const unlocked={enabled:true,configured:true,authenticated:true,csrf:'test-csrf'}
  await page.unroute('**/api/auth/session')
  await page.route('**/api/auth/session',r=>r.fulfill({json:locked}))
  let requested=0
  await page.route('**/api/status',r=>{requested++;return r.fulfill({json:services})})
  await page.route('**/api/overview',r=>r.fulfill({json:overview}))
  await page.route('**/api/auth/login',r=>{expect(r.request().postDataJSON()).toEqual({password:'example-password-123'});return r.fulfill({json:unlocked})})
  await page.route('**/api/auth/logout',r=>{expect(r.request().headers()['x-csrf-token']).toBe('test-csrf');return r.fulfill({json:locked})})
  await page.goto('/?lang=en')
  await expect(page.getByRole('heading',{name:'Administrative access'})).toBeVisible()
  await expect(page.locator('#dashboard-password')).toBeVisible()
  expect(requested).toBe(0)
  await page.getByLabel('Password',{exact:true}).fill('example-password-123')
  await page.getByRole('button',{name:'Sign in'}).click()
  await expect(page.locator('#metrics')).toContainText('25%')
  await page.getByRole('button',{name:'Sign out'}).click()
  await expect(page.getByRole('heading',{name:'Administrative access'})).toBeVisible()
  await expect(page.locator('#metrics')).toHaveCount(0)
})

test('restart requires a service, password, confirmation and CSRF',async({page})=>{
  await page.unroute('**/api/auth/session')
  await page.route('**/api/auth/session',r=>r.fulfill({json:{enabled:true,configured:true,authenticated:true,csrf:'test-csrf',admin_enabled:true,agent_available:true,restart_services:['radarr']}}))
  await page.route('**/api/status',r=>r.fulfill({json:services}))
  await page.route('**/api/overview',r=>r.fulfill({json:overview}))
  let calls=0
  await page.route('**/api/admin/restart',r=>{calls++;expect(r.request().headers()['x-csrf-token']).toBe('test-csrf');expect(r.request().postDataJSON()).toEqual({action:'restart',service:'radarr',password:'example-password-123',confirm:true});return r.fulfill({json:{result:'ok'}})})
  await page.goto('/?lang=en')
  const section=page.locator('#admin'),button=section.getByRole('button',{name:'Restart service'})
  await expect(button).toBeDisabled()
  await section.locator('#restart-service').selectOption('radarr')
  await section.getByLabel('Password',{exact:true}).fill('example-password-123')
  await expect(button).toBeDisabled()
  await section.getByRole('checkbox').check()
  await expect(button).toBeEnabled()
  await button.click()
  await expect(section.getByRole('status')).toContainText('Restart command completed')
  expect(calls).toBe(1)
  await expect(section.locator('#restart-password')).toHaveValue('')
  await expect(button).toBeDisabled()
})
