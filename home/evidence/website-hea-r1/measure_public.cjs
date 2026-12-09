const fs = require('node:fs');
const { chromium } = require('playwright');

const origin = 'https://luchone.com';
const cases = [
  { id: 'landing', path: '/', selector: 'textarea:visible' },
  { id: 'landing-ru', path: '/ru/', selector: 'textarea:visible' },
  { id: 'home-entry', path: '/home/', selector: '#google-button:visible' },
  { id: 'agent', path: '/home/telegram/oauth/agent/app/', selector: '#message:visible' },
];

(async () => {
  const browser = await chromium.launch({ executablePath: '/usr/bin/chromium', args: ['--no-sandbox'] });
  const samples = [];
  try {
    for (const test of cases) {
      for (const [width, height] of [[1280, 900], [390, 844]]) {
        for (let run = 0; run < 5; run++) {
          const context = await browser.newContext({ viewport: { width, height }, serviceWorkers: 'block' });
          await context.addInitScript(() => {
            window.bench = { lcp: null, shift: 0 };
            new PerformanceObserver(list => {
              for (const entry of list.getEntries()) window.bench.lcp = entry.startTime;
            }).observe({ type: 'largest-contentful-paint', buffered: true });
            new PerformanceObserver(list => {
              for (const entry of list.getEntries()) if (!entry.hadRecentInput) window.bench.shift += entry.value;
            }).observe({ type: 'layout-shift', buffered: true });
          });
          const page = await context.newPage();
          const navigations = [];
          page.on('response', response => {
            if (response.request().isNavigationRequest() && response.url().startsWith(origin)) {
              const url = new URL(response.url());
              navigations.push([url.pathname, response.status()]);
            }
          });
          for (const pass of ['cold', 'repeat']) {
            const started = performance.now();
            navigations.length = 0;
            try {
              await page.goto(origin + test.path, { waitUntil: 'commit', timeout: 10000 });
              await page.locator(test.selector).first().waitFor({ timeout: 6000 });
              const ready = performance.now() - started;
              await page.waitForLoadState('load', { timeout: 5000 }).catch(() => {});
              const metrics = await page.evaluate(() => ({
                ...window.bench,
                ttfb: performance.getEntriesByType('navigation')[0]?.responseStart,
                fcp: performance.getEntriesByName('first-contentful-paint')[0]?.startTime ?? null,
                resourceRequests: performance.getEntriesByType('resource').length,
                overflow: document.documentElement.scrollWidth > innerWidth,
              }));
              samples.push({ id: test.id, width, run, pass, finalPath: new URL(page.url()).pathname,
                ready: Math.round(ready), navigations: [...navigations], ...metrics });
              if (run === 0 && pass === 'cold') await page.screenshot({ path: `${test.id}-${width}.png` });
            } catch (error) {
              samples.push({ id: test.id, width, run, pass, finalPath: new URL(page.url()).pathname,
                navigations: [...navigations], error: error.message.split('\n')[0] });
            }
          }
          await context.close();
          fs.writeFileSync('public-baseline.json', JSON.stringify(samples, null, 2) + '\n');
        }
      }
    }
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
