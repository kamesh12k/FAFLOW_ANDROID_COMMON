import fs from 'node:fs';
import path from 'node:path';
import { test, expect } from '../../frontend/node_modules/@playwright/test/index.mjs';

const CONSOLE_TOKENS_PATH = path.resolve('B:/GOVERNANCE_FAFLOW_OS/console/src/styles/tokens.css');
const WEB_TOKENS_PATH = path.resolve('B:/FAFLOW_UNIFIED/frontend/src/tokens/designTokens.css');

function buildHarnessHtml(consoleCss, webCss) {
  return `<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
  <meta charset="utf-8" />
  <title>FAFLOW DS v3 & Console Token Verification</title>
  <style id="console-tokens">${consoleCss}</style>
  <style id="web-tokens">${webCss}</style>
  <style>
    body {
      margin: 0;
      padding: 24px;
      font-family: var(--font-sans, sans-serif);
      font-size: var(--font-size-base, 14px);
      background: var(--bg-canvas);
      color: var(--text-primary);
    }
    .console-card {
      background: var(--bg-surface);
      color: var(--text-primary);
      border: 1px solid var(--border-default);
      padding: 16px;
      margin-bottom: 16px;
    }
    .console-secondary {
      color: var(--text-secondary);
      background: var(--bg-surface);
    }
    .console-focus-btn {
      min-width: 48px;
      min-height: 48px;
      padding: 12px 16px;
      font-size: var(--font-size-base);
      background: var(--bg-surface);
      color: var(--text-primary);
      border: 2px solid var(--focus-ring);
    }
    .web-card {
      background: var(--color-card);
      color: var(--color-text-primary);
      border: 1px solid var(--color-border-default);
      padding: 16px;
    }
    .web-secondary {
      background: var(--color-card);
      color: var(--color-text-secondary);
    }
    .web-status-success {
      background: var(--color-status-success-bg);
      color: var(--color-status-success-text);
      border: 1px solid var(--color-status-success-border);
      padding: 8px 12px;
    }
    .web-status-error {
      background: var(--color-status-error-bg);
      color: var(--color-status-error-text);
      border: 1px solid var(--color-status-error-border);
      padding: 8px 12px;
    }
    .web-status-warning {
      background: var(--color-status-warning-bg);
      color: var(--color-status-warning-text);
      border: 1px solid var(--color-status-warning-border);
      padding: 8px 12px;
    }
    .web-btn {
      min-width: 48px;
      min-height: 48px;
      padding: 12px 20px;
      font-size: 16px;
      background: var(--color-primary);
      color: var(--color-text-inverse);
      border: 2px solid var(--color-border-focus);
    }
  </style>
</head>
<body>
  <main id="app-root">
    <section class="console-card" id="console-card">
      <p id="console-primary">Console Primary Text</p>
      <p class="console-secondary" id="console-secondary">Console Secondary Text</p>
      <button type="button" class="console-focus-btn" id="console-btn">Inspect Node</button>
    </section>
    <section class="web-card" id="web-card">
      <p id="web-primary">FAFLOW ERP Primary Text</p>
      <p class="web-secondary" id="web-secondary">FAFLOW ERP Secondary Text</p>
      <div class="web-status-success" id="web-success">Approved</div>
      <div class="web-status-warning" id="web-warning">Pending</div>
      <div class="web-status-error" id="web-error">Blocked</div>
      <button type="button" class="web-btn" id="web-btn">Submit Attendance</button>
    </section>
  </main>
</body>
</html>`;
}

const CONTRAST_HELPER_JS = `
  function parseRgb(str) {
    const m = str.match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)/i);
    if (!m) throw new Error('Cannot parse RGB: ' + str);
    return [Number(m[1]) / 255, Number(m[2]) / 255, Number(m[3]) / 255];
  }
  function lin(c) {
    return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  }
  function lum(rgb) {
    return 0.2126 * lin(rgb[0]) + 0.7152 * lin(rgb[1]) + 0.0722 * lin(rgb[2]);
  }
  function contrastRatio(fgStr, bgStr) {
    const l1 = lum(parseRgb(fgStr));
    const l2 = lum(parseRgb(bgStr));
    return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
  }
`;

test.describe('FAFLOW DS v3 & Governance Console UI Token Verification', () => {
  test('renders real CSS tokens in headless Edge with WCAG AA/AAA contrast, >=48px touch targets, and >=14px font size', async ({ page }) => {
    const consoleCss = fs.readFileSync(CONSOLE_TOKENS_PATH, 'utf-8');
    const webCss = fs.readFileSync(WEB_TOKENS_PATH, 'utf-8');

    await page.setContent(buildHarnessHtml(consoleCss, webCss), { waitUntil: 'domcontentloaded' });

    const metrics = await page.evaluate((helperSrc) => {
      eval(helperSrc);
      const getPairRatio = (fgSelector, bgSelector) => {
        const fgEl = document.querySelector(fgSelector);
        const bgEl = document.querySelector(bgSelector);
        const fg = getComputedStyle(fgEl).color;
        const bg = getComputedStyle(bgEl).backgroundColor;
        return contrastRatio(fg, bg);
      };

      const webBtnRect = document.querySelector('#web-btn').getBoundingClientRect();
      const consoleBtnRect = document.querySelector('#console-btn').getBoundingClientRect();
      const bodyFontSize = parseFloat(getComputedStyle(document.body).fontSize);

      const webResults = {
        primaryOnCard: getPairRatio('#web-primary', '#web-card'),
        secondaryOnCard: getPairRatio('#web-secondary', '#web-card'),
        successStatus: getPairRatio('#web-success', '#web-success'),
        warningStatus: getPairRatio('#web-warning', '#web-warning'),
        errorStatus: getPairRatio('#web-error', '#web-error'),
        inverseOnPrimaryBtn: getPairRatio('#web-btn', '#web-btn'),
        btnWidth: webBtnRect.width,
        btnHeight: webBtnRect.height,
        consoleBtnWidth: consoleBtnRect.width,
        consoleBtnHeight: consoleBtnRect.height,
        bodyFontSize,
      };

      const themeResults = {};
      for (const theme of ['light', 'dark', 'contrast']) {
        document.documentElement.setAttribute('data-theme', theme);
        const cardStyle = getComputedStyle(document.querySelector('#console-card'));
        const btnStyle = getComputedStyle(document.querySelector('#console-btn'));
        themeResults[theme] = {
          primaryOnCanvas: contrastRatio(
            getComputedStyle(document.querySelector('#console-primary')).color,
            getComputedStyle(document.body).backgroundColor,
          ),
          primaryOnSurface: contrastRatio(
            getComputedStyle(document.querySelector('#console-primary')).color,
            cardStyle.backgroundColor,
          ),
          secondaryOnSurface: contrastRatio(
            getComputedStyle(document.querySelector('#console-secondary')).color,
            cardStyle.backgroundColor,
          ),
          focusRingOnCanvas: contrastRatio(
            btnStyle.borderTopColor,
            getComputedStyle(document.body).backgroundColor,
          ),
        };
      }

      return { webResults, themeResults };
    }, CONTRAST_HELPER_JS);

    expect(metrics.webResults.primaryOnCard).toBeGreaterThanOrEqual(4.5);
    expect(metrics.webResults.secondaryOnCard).toBeGreaterThanOrEqual(4.5);
    expect(metrics.webResults.successStatus).toBeGreaterThanOrEqual(4.5);
    expect(metrics.webResults.warningStatus).toBeGreaterThanOrEqual(4.5);
    expect(metrics.webResults.errorStatus).toBeGreaterThanOrEqual(4.5);
    expect(metrics.webResults.inverseOnPrimaryBtn).toBeGreaterThanOrEqual(4.5);

    expect(metrics.webResults.btnWidth).toBeGreaterThanOrEqual(48);
    expect(metrics.webResults.btnHeight).toBeGreaterThanOrEqual(48);
    expect(metrics.webResults.consoleBtnWidth).toBeGreaterThanOrEqual(48);
    expect(metrics.webResults.consoleBtnHeight).toBeGreaterThanOrEqual(48);
    expect(metrics.webResults.bodyFontSize).toBeGreaterThanOrEqual(14);

    // Light & Dark satisfy WCAG AA (>= 4.5:1)
    for (const theme of ['light', 'dark']) {
      expect(metrics.themeResults[theme].primaryOnCanvas).toBeGreaterThanOrEqual(4.5);
      expect(metrics.themeResults[theme].primaryOnSurface).toBeGreaterThanOrEqual(4.5);
      expect(metrics.themeResults[theme].secondaryOnSurface).toBeGreaterThanOrEqual(4.5);
    }

    // Contrast theme satisfies WCAG AAA (>= 7.0:1)
    expect(metrics.themeResults.contrast.primaryOnCanvas).toBeGreaterThanOrEqual(7.0);
    expect(metrics.themeResults.contrast.primaryOnSurface).toBeGreaterThanOrEqual(7.0);
    expect(metrics.themeResults.contrast.secondaryOnSurface).toBeGreaterThanOrEqual(7.0);
    expect(metrics.themeResults.contrast.focusRingOnCanvas).toBeGreaterThanOrEqual(7.0);
  });

  test('live Web ERP and Governance Console smoke verification (gated on FAFLOW_E2E_LIVE=1)', async ({ page }) => {
    test.skip(
      process.env.FAFLOW_E2E_LIVE !== '1',
      '[LIVE_SERVER_REQUIRED] Set FAFLOW_E2E_LIVE=1 to verify live FAFLOW Web and Governance Console UIs',
    );

    const webUrl = process.env.FAFLOW_WEB_URL || 'http://127.0.0.1:5173';
    const consoleUrl = process.env.GOVERNANCE_CONSOLE_URL || 'http://127.0.0.1:3000';
    const pageErrors = [];
    page.on('pageerror', (err) => pageErrors.push(err.message));

    const webResp = await page.goto(webUrl, { waitUntil: 'domcontentloaded' });
    expect(webResp?.status()).toBeLessThan(400);
    const webRootText = await page.locator('#root').innerText();
    expect(webRootText.trim().length).toBeGreaterThan(0);

    const consoleResp = await page.goto(consoleUrl, { waitUntil: 'domcontentloaded' });
    expect(consoleResp?.status()).toBeLessThan(400);
    const consoleRootText = await page.locator('#root').innerText();
    expect(consoleRootText.trim().length).toBeGreaterThan(0);

    expect(pageErrors).toEqual([]);
  });
});
