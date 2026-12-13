const { chromium } = require('playwright');

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({
    viewport: { width: 1920, height: 1080 },
  });
  const page = await context.newPage();
  
  console.log('Navigating to https://jas.command-system.online...');
  await page.goto('https://jas.command-system.online', { waitUntil: 'networkidle', timeout: 30000 });
  
  // Wait for boot sequence to complete
  console.log('Waiting for boot sequence...');
  await page.waitForTimeout(6000);
  
  await page.screenshot({ path: 'screenshots/live_verification.png', fullPage: false });
  console.log('✅ Live screenshot captured: screenshots/live_verification.png');
  
  // Check for key elements
  const title = await page.title();
  console.log(`Page title: ${title}`);
  
  // Check if boot sequence text appeared
  const bodyText = await page.textContent('body');
  const hasBootText = bodyText.includes('JASPER') || bodyText.includes('SYSTEMS') || bodyText.includes('service');
  console.log(`Boot/UI text detected: ${hasBootText}`);
  
  await browser.close();
  console.log('Verification complete!');
})();
