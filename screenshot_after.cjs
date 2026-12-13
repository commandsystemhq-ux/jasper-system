const { chromium } = require('playwright');

(async () => {
  const browser = await chromium.launch();
  
  const viewports = [
    { name: 'after_desktop', width: 1920, height: 1080 },
    { name: 'after_tablet', width: 768, height: 1024 },
    { name: 'after_mobile', width: 390, height: 844 },
  ];

  for (const vp of viewports) {
    const context = await browser.newContext({
      viewport: { width: vp.width, height: vp.height },
    });
    const page = await context.newPage();
    await page.goto('http://localhost:4173', { waitUntil: 'networkidle' });
    // Wait for boot sequence to complete
    await page.waitForTimeout(5500);
    await page.screenshot({ path: `screenshots/${vp.name}.png`, fullPage: false });
    console.log(`✅ ${vp.name}.png captured`);
    await context.close();
  }

  await browser.close();
  console.log('All screenshots done!');
})();
