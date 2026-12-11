import os from 'node:os';
import path from 'node:path';
import { defineConfig } from '../../frontend/node_modules/@playwright/test/index.mjs';

export default defineConfig({
  testDir: '.',
  testMatch: /.*\.spec\.mjs/,
  outputDir: process.env.PLAYWRIGHT_OUTPUT_DIR || path.join(os.tmpdir(), 'faflow-playwright-results'),
  preserveOutput: 'never',
  timeout: 30000,
  retries: 0,
  reporter: [['list']],
  use: {
    channel: 'msedge',
    headless: true,
    viewport: { width: 1280, height: 800 },
  },
});
