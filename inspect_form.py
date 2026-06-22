import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto("https://ui.shadcn.com/docs/forms/react-hook-form")
        
        # Give it a moment to load
        await page.wait_for_timeout(3000)
        
        # Get iframe
        iframe_el = await page.query_selector("iframe")
        if not iframe_el:
            print("No iframe found!")
            return
        frame = await iframe_el.content_frame()
        html = await frame.content()
        print(html)
        
        await browser.close()

asyncio.run(main())
