import os
from typing import Optional
# pyrefly: ignore [missing-import]
from playwright.async_api import async_playwright, Browser, BrowserContext, Page, Playwright
from agent.logger import logger

class BrowserSession:
    """
    Manages the Playwright Browser, Context, and Page lifecycle.
    Idempotent methods ensure reuse of instances if already launched.
    """
    
    def __init__(self):
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
    
    async def start(self, headless: bool = False) -> None:
        """
        Launches Chromium and sets up the context with a realistic viewport.
        """
        if self.page is not None:
            logger.debug("BrowserSession already started. Reusing existing page.")
            return

        logger.info(f"Starting Playwright BrowserSession (headless={headless})...")
        self.playwright = await async_playwright().start()
        
        self.browser = await self.playwright.chromium.launch(
            headless=headless,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-infobars"
            ]
        )
        
        # Read browser context settings from environment variables
        viewport_width = int(os.environ.get("VIEWPORT_WIDTH", 1280))
        viewport_height = int(os.environ.get("VIEWPORT_HEIGHT", 800))
        user_agent = os.environ.get("USER_AGENT", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
        locale = os.environ.get("LOCALE", "en-US")
        color_scheme = os.environ.get("COLOR_SCHEME", "light")

        # Configurable viewport and user agent
        self.context = await self.browser.new_context(
            viewport={"width": viewport_width, "height": viewport_height},
            user_agent=user_agent,
            locale=locale,
            color_scheme=color_scheme
        )
        
        self.page = await self.context.new_page()
        logger.debug("Browser Context and Page successfully created.")

    async def close(self) -> None:
        """
        Gracefully closes the browser and Playwright context.
        """
        logger.info("Closing BrowserSession...")
        if self.page:
            await self.page.close()
            self.page = None
        if self.context:
            await self.context.close()
            self.context = None
        if self.browser:
            await self.browser.close()
            self.browser = None
        if self.playwright:
            await self.playwright.stop()
            self.playwright = None
        logger.debug("BrowserSession closed cleanly.")

# Singleton instance
session = BrowserSession()
