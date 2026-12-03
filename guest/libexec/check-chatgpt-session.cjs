const os = require('node:os');
const { chromium } = require(os.homedir() + '/.local/opt/remote-browser-mcp/node_modules/playwright');

async function main() {
  const browser = await chromium.connectOverCDP('http://127.0.0.1:9222', { timeout: 5000 });
  const context = browser.contexts()[0];
  let page = context.pages().find(tab => tab.url().startsWith('https://chatgpt.com/'));
  if (!page && process.argv.includes('--open')) {
    page = context.pages().find(tab => tab.url() === 'about:blank') || await context.newPage();
    await page.goto('https://chatgpt.com/', { waitUntil: 'domcontentloaded', timeout: 30000 });
  }
  if (!page) return false;
  return await page.evaluate(async () => {
    const response = await fetch('/api/auth/session', {
      credentials: 'same-origin',
      cache: 'no-store',
      signal: AbortSignal.timeout(8000),
    });
    if (!response.ok) return false;
    const session = await response.json();
    return Boolean(session?.user && session?.expires && Date.parse(session.expires) > Date.now());
  });
}

main().then(signedIn => {
  console.log(signedIn ? 'ChatGPT session verified' : 'ChatGPT sign-in is pending');
  process.exit(signedIn ? 0 : 2);
}).catch(() => {
  console.error('Could not verify the ChatGPT session');
  process.exit(3);
});
