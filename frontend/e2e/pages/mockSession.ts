import type { Page } from '@playwright/test';

// The app hydrates its cookie-backed session from the API, not localStorage.
export async function mockSession(page: Page, user: { role: string }) {
  await page.route('**/auth/me', (route) =>
    route.fulfill({ json: { user, active_role: user.role.toUpperCase() } })
  );
}
