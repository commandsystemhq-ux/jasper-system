/* Verify: page loads, wake TTS runs, and voiceState does NOT stay stuck on 'speaking'
   after the 25s safety watchdog. Waits 35s post-load then reads the VoiceStatus pill. */
const { chromium } = require('playwright-core');

const EXE = process.env.HOME + '/.cache/ms-playwright/chromium-1259/chrome-linux64/chrome';

(async () => {
  const browser = await chromium.launch({
    executablePath: EXE,
    headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage'],
  });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(String(e)));

  await page.goto('https://jas.command-system.online/#/', { waitUntil: 'domcontentloaded' });

  const readState = () =>
    page.evaluate(() => {
      // VoiceStatus pill: first rounded-full badge in the reactor section
      const badges = Array.from(document.querySelectorAll('span.rounded-full'));
      const t = badges.map((b) => b.textContent.trim()).join(' | ');
      return t;
    });

  const t0 = await readState();
  console.log('T+0s   state:', t0);

  await page.waitForTimeout(35000); // watchdog fires at 25s
  const t35 = await readState();
  console.log('T+35s  state:', t35);

  await page.screenshot({ path: 'screenshots/verify_watchdog_35s.png' });

  const stuck = t35.includes('يتحدث') || t35.includes('SPEAKING');
  console.log('CONSOLE_ERRORS:', errors.length, errors.slice(0, 5));
  console.log(stuck ? 'RESULT: FAIL — still stuck on speaking' : 'RESULT: PASS — state released to idle');
  await browser.close();
  process.exit(stuck ? 1 : 0);
})().catch((e) => { console.error('SCRIPT ERROR:', e.message); process.exit(2); });
