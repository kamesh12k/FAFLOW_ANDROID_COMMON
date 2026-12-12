import { expect, test } from '@playwright/test'

test('an administrator can recover room and teacher lists independently', async ({ page }) => {
  const recovered = new Set<string>()
  await page.route(url => url.pathname.startsWith('/api/'), async route => {
    const path = new URL(route.request().url()).pathname.replace(/\/$/, '')
    if (path === '/api/auth/me') {
      return route.fulfill({ json: { user: { id: 1, name: 'Test Admin', role: 'system_admin',
        policy_version_accepted: '1', onboarding_completed: true }, active_role: 'SYSTEM_ADMIN' } })
    }
    if (path === '/api/policy/current') return route.fulfill({ json: { version: '1', sections: [] } })
    if (path === '/api/rooms' || path === '/api/teachers') {
      if (!recovered.has(path)) return route.fulfill({ status: 503, json: { detail: 'Unavailable' } })
      return route.fulfill({ json: path.endsWith('rooms')
        ? [{ id: 9, room_number: 'B-102', room_type: 'classroom', capacity: 30 }]
        : [{ id: 8, name: 'Test Teacher', email: 'teacher@example.org' }] })
    }
    return route.fulfill({ json: [] })
  })
  await page.goto('/admin/classes')
  await page.getByRole('button', { name: '+ Add Class' }).click()
  const rooms = page.getByRole('button', { name: 'Retry rooms' })
  const teachers = page.getByRole('button', { name: 'Retry teachers' })
  await expect(rooms).toBeVisible()
  await expect(teachers).toBeVisible()
  recovered.add('/api/rooms')
  await rooms.click()
  await page.getByRole('combobox').filter({ has: page.getByRole('option', { name: /B-102/ }) }).selectOption('9')
  await expect(teachers).toBeVisible()
  recovered.add('/api/teachers')
  await teachers.focus()
  await teachers.press('Enter')
  await page.getByRole('combobox').filter({ has: page.getByRole('option', { name: /Test Teacher/ }) }).selectOption('8')
  await expect(teachers).toHaveCount(0)
})
