import asyncio
from playwright.async_api import async_playwright

async def screenshot():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=['--no-sandbox'])
        viewport = {'width': 1400, 'height': 900}
        page = await browser.new_page(viewport=viewport)
        await page.goto('file:///home/nadim/circuit-ai/circuit-ai-mockup.html', wait_until='networkidle')
        await page.wait_for_timeout(1000)
        await page.screenshot(path='/home/nadim/circuit-ai/circuit-ai-mockup.png', full_page=False)
        await browser.close()
        print('Screenshot saved')

asyncio.run(screenshot())
