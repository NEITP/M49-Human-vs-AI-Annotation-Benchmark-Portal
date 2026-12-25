// Real headless Chrome E2E verification against an isolated --demo Portal server.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright-core');

const REPO_ROOT = process.cwd();
const SCREENSHOT_DIR = process.env.M49_SCREENSHOT_DIR || '';

function findChrome() {
  const candidates = [
    process.env.PLAYWRIGHT_CHROME_PATH,
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  ].filter(Boolean);
  for (const p of candidates) {
    if (fs.existsSync(p)) return p;
  }
  return undefined;
}

function getFreePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.listen(0, '127.0.0.1', () => {
      const { port } = srv.address();
      srv.close((err) => (err ? reject(err) : resolve(port)));
    });
    srv.on('error', reject);
  });
}

async function waitForHealth(baseUrl, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const res = await fetch(`${baseUrl}/health`);
      if (res.ok) return;
    } catch {
      // Server still starting
    }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error(`Server did not become healthy at ${baseUrl}`);
}

test('M49 Portal E2E in headless Chrome (desktop 1440px + mobile 375px)', async () => {
  const port = await getFreePort();
  const baseUrl = `http://127.0.0.1:${port}`;
  const tmpDemo = fs.mkdtempSync(path.join(os.tmpdir(), 'm49-e2e-'));
  const venvPy = path.join(REPO_ROOT, '.venv', 'Scripts', 'python.exe');
  const pythonBin = process.env.PYTHON || (fs.existsSync(venvPy) ? venvPy : 'python');

  const server = spawn(pythonBin, ['tools/serve.py', '--demo', '--port', String(port), '--demo-dir', tmpDemo], {
    cwd: REPO_ROOT,
    env: { ...process.env, ANNOTABENCH_DEMO_DIR: tmpDemo },
    stdio: ['ignore', 'pipe', 'pipe'],
  });

  let serverErr = '';
  server.stderr.on('data', (chunk) => { serverErr += chunk.toString(); });

  let browser;
  try {
    await waitForHealth(baseUrl);
    if (SCREENSHOT_DIR) fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });

    const executablePath = findChrome();
    browser = await chromium.launch({
      headless: true,
      ...(executablePath ? { executablePath } : {}),
      args: ['--no-sandbox', '--disable-dev-shm-usage'],
    });

    // --- DESKTOP (1440x900) ---
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const page = await context.newPage();
    const pageErrors = [];
    const serverErrors = [];
    page.on('pageerror', (err) => pageErrors.push(err.message));
    page.on('response', (res) => {
      if (res.status() >= 500) serverErrors.push(`${res.status()} ${res.url()}`);
    });

    await page.goto(baseUrl, { waitUntil: 'networkidle' });
    await page.waitForSelector('#kpi-cards .stat-cell');
    await page.waitForFunction(() => document.getElementById('integrity-badge')?.textContent?.includes('hợp lệ'));

    const runCount = await page.locator('#run option').count();
    assert.ok(runCount >= 3, `Expected placeholder + >=2 demo runs, got ${runCount} options`);

    // Multi-run comparison
    await page.waitForSelector('#run-compare-panel:not([hidden])');
    const secondRunVal = await page.locator('#compare-run option').nth(1).getAttribute('value');
    assert.ok(secondRunVal, 'Expected second demo run in #compare-run');
    await page.selectOption('#compare-run', secondRunVal);
    await page.waitForFunction(() => document.querySelectorAll('#run-compare-body tr').length === 3);

    // Diagnostics: 5x5 confusion matrix, scale SVG chart, hardest frames
    await page.waitForSelector('#confusion-matrix table tbody tr');
    assert.equal(await page.locator('#confusion-matrix table tbody tr').count(), 5);
    assert.equal(await page.locator('#scale-chart svg').count(), 1);
    assert.ok((await page.locator('#hardest-frames button').count()) >= 1);

    // Check desktop horizontal overflow on dashboard
    const dashOverflow = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }));
    assert.ok(dashOverflow.scrollWidth <= dashOverflow.innerWidth, `Desktop dashboard overflow: ${JSON.stringify(dashOverflow)}`);

    if (SCREENSHOT_DIR) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'desktop-dashboard.png'), fullPage: false });
      await page.locator('#diagnostics-section').scrollIntoViewIfNeeded();
      await page.waitForTimeout(200);
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'desktop-diagnostics.png'), fullPage: false });
    }

    // Jump from hardest frame to inspector
    await page.locator('#hardest-frames button').first().click();
    await page.waitForSelector('#viewer:not([hidden])');
    await page.waitForFunction(() => {
      const c = document.getElementById('canvas');
      return c && c.width > 0 && c.height > 0;
    });

    // Inspector interactions: error mode, compare mode, HITL action mode, zoom, next image
    await page.check('#error-mode');
    await page.check('#compare-mode');
    await page.waitForSelector('#compare-pane:not([hidden])');
    await page.selectOption('#workflow', 'ai_assisted');
    await page.uncheck('#error-mode');
    await page.check('#action-mode');
    await page.click('#zoom-in');
    assert.equal(await page.locator('#zoom-level').textContent(), '125%');
    await page.click('#zoom-reset');
    assert.equal(await page.locator('#zoom-level').textContent(), '100%');
    const inspOverflow = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }));
    assert.ok(inspOverflow.scrollWidth <= inspOverflow.innerWidth, `Desktop inspector overflow: ${JSON.stringify(inspOverflow)}`);
    if (SCREENSHOT_DIR) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'desktop-inspector.png'), fullPage: false });
    }

    // Cost / ROI tab
    await page.click('#tab-btn-cost');
    await page.waitForSelector('#roi-section:not([hidden])');
    await page.evaluate(() => {
      const s = document.getElementById('sim-scale');
      s.value = '20000';
      s.dispatchEvent(new Event('input', { bubbles: true }));
    });
    assert.equal(await page.locator('#roi-chart svg').count(), 1);
    const costOverflow = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }));
    assert.ok(costOverflow.scrollWidth <= costOverflow.innerWidth, `Desktop cost overflow: ${JSON.stringify(costOverflow)}`);

    // Theme toggle Cobalt <-> Dusk
    await page.click('#theme-toggle');
    assert.equal(await page.evaluate(() => document.documentElement.getAttribute('data-theme')), 'dusk');
    await page.click('#theme-toggle');
    assert.equal(await page.evaluate(() => document.documentElement.getAttribute('data-theme')), 'cobalt');

    // Read-only enforcement in demo mode
    const apiStatuses = await page.evaluate(async () => {
      const login = await fetch('/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: 'x', password: 'y' }),
      });
      const members = await fetch('/admin/members');
      const ref = await fetch('/automation/reference/pilot');
      return { login: login.status, members: members.status, ref: ref.status };
    });
    assert.deepEqual(apiStatuses, { login: 403, members: 403, ref: 403 });

    // Visit /workflow.html
    await page.goto(`${baseUrl}/workflow.html`, { waitUntil: 'networkidle' });
    assert.equal(pageErrors.length, 0, `Page errors: ${pageErrors.join(' | ')}`);
    assert.equal(serverErrors.length, 0, `Server 5xx errors: ${serverErrors.join(' | ')}`);
    await context.close();

    // --- MOBILE (375x812) ---
    const mobileCtx = await browser.newContext({ viewport: { width: 375, height: 812 } });
    const mobilePage = await mobileCtx.newPage();
    const mobileErrors = [];
    mobilePage.on('pageerror', (err) => mobileErrors.push(err.message));
    await mobilePage.goto(baseUrl, { waitUntil: 'networkidle' });
    await mobilePage.waitForSelector('#kpi-cards .stat-cell');
    await mobilePage.waitForSelector('#confusion-matrix table tbody tr');

    for (const tabBtn of ['#tab-btn-dashboard', '#tab-btn-inspector', '#tab-btn-cost']) {
      await mobilePage.click(tabBtn);
      await mobilePage.waitForTimeout(100);
      const ov = await mobilePage.evaluate(() => ({
        scrollWidth: document.documentElement.scrollWidth,
        innerWidth: window.innerWidth,
      }));
      assert.ok(ov.scrollWidth <= ov.innerWidth, `Mobile overflow on ${tabBtn}: ${JSON.stringify(ov)}`);
    }
    await mobilePage.click('#tab-btn-dashboard');
    await mobilePage.waitForTimeout(150);
    if (SCREENSHOT_DIR) {
      await mobilePage.screenshot({ path: path.join(SCREENSHOT_DIR, 'mobile-dashboard.png'), fullPage: false });
    }
    assert.equal(mobileErrors.length, 0, `Mobile errors: ${mobileErrors.join(' | ')}`);
    await mobileCtx.close();
  } finally {
    if (browser) await browser.close();
    server.kill('SIGTERM');
    await new Promise((r) => setTimeout(r, 300));
    try { fs.rmSync(tmpDemo, { recursive: true, force: true }); } catch {}
    if (serverErr.trim() && process.env.M49_DEBUG_E2E) {
      console.error('Server stderr:', serverErr);
    }
  }
});
