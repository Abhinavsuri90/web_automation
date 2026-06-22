import base64
import os
import time
from typing import Any, Dict, Optional
from playwright.async_api import TimeoutError as PlaywrightTimeoutError, Locator
from agent.browser_session import session
from agent.logger import logger

# Type alias for tool results
ToolResult = Dict[str, Any]

def _build_result(success: bool, data: Any = None, error: Optional[str] = None) -> ToolResult:
    return {"success": success, "data": data, "error": error}

def _resolve_locator(selector: str, iframe_selector: Optional[str] = None) -> Locator:
    """
    Helper to resolve a locator, accounting for potential iframe wrapping.
    Iterates through frames to bypass cross-origin frame_locator issues if needed.
    """
    if not session.page:
        raise RuntimeError("Browser page is not initialized.")
    
    if iframe_selector:
        # Find a frame that matches the URL or name pattern to bypass cross-origin isolation
        for frame in session.page.frames:
            if iframe_selector in frame.name or iframe_selector in frame.url:
                return frame.locator(selector).first
        
        # Fallback to standard frame_locator
        return session.page.frame_locator(iframe_selector).locator(selector).first
    
    return session.page.locator(selector).first


async def open_browser(headless: Optional[bool] = None) -> ToolResult:
    """
    Launches Chromium via Playwright, creates a context with a realistic viewport and user agent.
    Idempotent.
    """
    env_headless = os.environ.get("HEADLESS")
    if env_headless is not None:
        headless = env_headless.lower() in ("true", "1", "yes")
    elif headless is None:
        headless = False

    start_time = time.time()
    try:
        logger.info(f"Tool execution started: open_browser (headless={headless})")
        await session.start(headless=headless)
        duration = time.time() - start_time
        logger.info(f"Tool execution finished: open_browser (duration: {duration:.2f}s) - Outcome: Success")
        return _build_result(True, data="Browser opened successfully")
    except Exception as e:
        logger.error(f"Failed to open browser: {e}")
        return _build_result(False, error=str(e))


async def navigate_to_url(url: str, wait_until: str = "networkidle", timeout_ms: int = 30000) -> ToolResult:
    """
    Navigates to the specified URL, waiting for the given load state.
    Retries once on TimeoutError with 'domcontentloaded' as fallback.
    """
    if not session.page:
        return _build_result(False, error="Browser page not initialized. Call open_browser first.")
    
    start_time = time.time()
    try:
        logger.info(f"Tool execution started: navigate_to_url (url={url}, wait_until={wait_until})")
        await session.page.goto(url, wait_until=wait_until, timeout=timeout_ms)
        duration = time.time() - start_time
        logger.info(f"Tool execution finished: navigate_to_url (duration: {duration:.2f}s) - Outcome: Success")
        return _build_result(True, data=f"Navigated to {url}")
    except PlaywrightTimeoutError:
        logger.warning(f"Timeout navigating to {url} with '{wait_until}'. Retrying with 'domcontentloaded'...")
        try:
            await session.page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            duration = time.time() - start_time
            logger.info(f"Tool execution finished: navigate_to_url fallback (duration: {duration:.2f}s) - Outcome: Success")
            return _build_result(True, data=f"Navigated to {url} using domcontentloaded fallback.")
        except Exception as retry_e:
            return _build_result(False, error=f"Navigation failed after retry: {retry_e}")
    except Exception as e:
        logger.error(f"Navigation error: {e}")
        return _build_result(False, error=str(e))


async def take_screenshot(label: str = "", full_page: bool = False) -> ToolResult:
    """
    Saves a PNG screenshot to the screenshots directory and returns path and base64.
    Defaults to viewport screenshots to save bandwidth/tokens and prevent scaling distortion.
    """
    if not session.page:
        return _build_result(False, error="Browser page not initialized.")
    
    start_time = time.time()
    timestamp = int(start_time)
    safe_label = label.replace(" ", "_").lower()
    
    screenshots_dir = os.environ.get("SCREENSHOTS_DIR", "screenshots")
    os.makedirs(screenshots_dir, exist_ok=True)
    filename = f"{screenshots_dir}/{timestamp}_{safe_label}.png" if label else f"{screenshots_dir}/{timestamp}.png"
    
    try:
        logger.info(f"Tool execution started: take_screenshot (label={label}, full_page={full_page})")
        # Save to disk
        await session.page.screenshot(path=filename, full_page=full_page)
        # Read as base64 to return to LLM optionally
        with open(filename, "rb") as image_file:
            encoded_string = base64.b64encode(image_file.read()).decode("utf-8")
            
        duration = time.time() - start_time
        logger.info(f"Tool execution finished: take_screenshot (duration: {duration:.2f}s) - Outcome: Success")
        return _build_result(True, data={"path": filename, "base64": encoded_string})
    except Exception as e:
        logger.error(f"Screenshot error: {e}")
        return _build_result(False, error=str(e))


async def click_on_screen(x: int, y: int) -> ToolResult:
    """
    Performs a raw coordinate click via page.mouse.click(x, y).
    Validates coordinates are within viewport.
    """
    if not session.page:
        return _build_result(False, error="Browser page not initialized.")
    
    start_time = time.time()
    try:
        logger.info(f"Tool execution started: click_on_screen (x={x}, y={y})")
        viewport = session.page.viewport_size
        if not viewport:
            return _build_result(False, error="Viewport size unknown.")
        if x < 0 or x > viewport["width"] or y < 0 or y > viewport["height"]:
            return _build_result(False, error=f"Coordinates ({x}, {y}) out of viewport bounds {viewport}.")
            
        await session.page.mouse.click(x, y)
        duration = time.time() - start_time
        logger.info(f"Tool execution finished: click_on_screen (duration: {duration:.2f}s) - Outcome: Success")
        return _build_result(True, data=f"Clicked at ({x}, {y})")
    except Exception as e:
        logger.error(f"Click error: {e}")
        return _build_result(False, error=str(e))


async def send_keys(selector: str, text: str, clear_first: bool = True, iframe_selector: Optional[str] = None) -> ToolResult:
    """
    Resolves element, clears if requested, types text via fill() then press_sequentially() as fallback.
    """
    if not session.page:
        return _build_result(False, error="Browser page not initialized.")
    
    start_time = time.time()
    try:
        logger.info(f"Tool execution started: send_keys (selector={selector}, text={text})")
        locator = _resolve_locator(selector, iframe_selector)
        
        # Wait for element to be visible and interactable
        await locator.wait_for(state="visible", timeout=10000)
        
        if clear_first:
            await locator.clear()
            
        # Try fill() first - reliable for standard inputs
        try:
            await locator.fill(text, timeout=5000)
        except Exception as fill_e:
            logger.warning(f"fill() failed: {fill_e}. Falling back to press_sequentially()...")
            # If fill fails (e.g. React controlled input interception), use press_sequentially
            await locator.press_sequentially(text, delay=50)
            
        duration = time.time() - start_time
        logger.info(f"Tool execution finished: send_keys (duration: {duration:.2f}s) - Outcome: Success")
        return _build_result(True, data=f"Typed text into {selector}")
    except PlaywrightTimeoutError:
        return _build_result(False, error=f"Element not found or not visible: {selector}")
    except Exception as e:
        logger.error(f"Send keys error: {e}")
        return _build_result(False, error=str(e))


async def scroll(direction: str = "down", amount_px: int = 600, selector: Optional[str] = None, iframe_selector: Optional[str] = None) -> ToolResult:
    """
    Scrolls the page or a specific element by amount_px.
    """
    if not session.page:
        return _build_result(False, error="Browser page not initialized.")
    
    start_time = time.time()
    try:
        logger.info(f"Tool execution started: scroll (direction={direction}, amount={amount_px}, selector={selector})")
        
        if selector:
            locator = _resolve_locator(selector, iframe_selector)
            await locator.wait_for(state="attached", timeout=5000)
            await locator.scroll_into_view_if_needed()
            msg = f"Scrolled element {selector} into view."
        else:
            delta_y = amount_px if direction == "down" else -amount_px
            await session.page.mouse.wheel(0, delta_y)
            msg = f"Scrolled {direction} by {amount_px}px."
            
        duration = time.time() - start_time
        logger.info(f"Tool execution finished: scroll (duration: {duration:.2f}s) - Outcome: Success")
        return _build_result(True, data=msg)
    except Exception as e:
        logger.error(f"Scroll error: {e}")
        return _build_result(False, error=str(e))

async def click(selector: str, iframe_selector: Optional[str] = None) -> ToolResult:
    """
    Clicks an element via its selector.
    """
    if not session.page:
        return _build_result(False, error="Browser page not initialized.")
    
    start_time = time.time()
    try:
        logger.info(f"Tool execution started: click (selector={selector})")
        locator = _resolve_locator(selector, iframe_selector)
        await locator.wait_for(state="visible", timeout=5000)
        await locator.click()
        
        duration = time.time() - start_time
        logger.info(f"Tool execution finished: click (duration: {duration:.2f}s) - Outcome: Success")
        return _build_result(True, data=f"Clicked selector {selector}")
    except Exception as e:
        logger.error(f"Click error: {e}")
        return _build_result(False, error=str(e))

async def double_click(selector: Optional[str] = None, x: Optional[int] = None, y: Optional[int] = None, iframe_selector: Optional[str] = None) -> ToolResult:
    """
    Double clicks a selector or coordinates.
    """
    if not session.page:
        return _build_result(False, error="Browser page not initialized.")
    
    start_time = time.time()
    try:
        logger.info(f"Tool execution started: double_click (selector={selector}, x={x}, y={y})")
        if selector:
            locator = _resolve_locator(selector, iframe_selector)
            await locator.wait_for(state="visible", timeout=5000)
            await locator.dblclick()
            msg = f"Double-clicked selector {selector}"
        elif x is not None and y is not None:
            await session.page.mouse.dblclick(x, y)
            msg = f"Double-clicked at ({x}, {y})"
        else:
            return _build_result(False, error="Must provide either selector or coordinates")
            
        duration = time.time() - start_time
        logger.info(f"Tool execution finished: double_click (duration: {duration:.2f}s) - Outcome: Success")
        return _build_result(True, data=msg)
    except Exception as e:
        logger.error(f"Double click error: {e}")
        return _build_result(False, error=str(e))


async def get_page_elements(selector: str = "input, textarea, button", iframe_selector: Optional[str] = None) -> ToolResult:
    """
    Returns a lightweight JSON list of visible interactive elements to ground the LLM.
    Also injects a Set-of-Mark visual overlay and returns a screenshot of it.
    """
    if not session.page:
        return _build_result(False, error="Browser page not initialized.")
    
    start_time = time.time()
    try:
        logger.info(f"Tool execution started: get_page_elements (selector={selector}, iframe_selector={iframe_selector})")
        
        # Auto-correct common LLM parameter hallucination
        if selector == "iframe" and not iframe_selector:
            iframe_selector = "iframe"
            selector = "input, textarea, button"
            
        # Handle frames
        frame = session.page
        if iframe_selector:
            matched = False
            for f in session.page.frames:
                if iframe_selector in f.name or iframe_selector in f.url:
                    frame = f
                    matched = True
                    break
            if not matched:
                # Fallback to finding the iframe element via CSS selector
                iframe_el = await session.page.query_selector(iframe_selector)
                if iframe_el:
                    content_frame = await iframe_el.content_frame()
                    if content_frame:
                        frame = content_frame
        
        # Inject JS to draw Set-of-Mark boxes and get element data
        elements_data = await frame.evaluate(f'''(selector) => {{
            const elements = Array.from(document.querySelectorAll(selector));
            let data = [];
            let counter = 1;
            elements.forEach(el => {{
                const rect = el.getBoundingClientRect();
                const visible = rect.width > 0 && rect.height > 0 && window.getComputedStyle(el).visibility !== "hidden";
                if(visible) {{
                    data.push({{
                        som_id: counter,
                        tag: el.tagName.toLowerCase(),
                        role: el.getAttribute("role") || "",
                        name: el.getAttribute("name") || el.getAttribute("id") || el.innerText || "",
                        placeholder: el.getAttribute("placeholder") || "",
                        x: Math.round(rect.x),
                        y: Math.round(rect.y),
                        width: Math.round(rect.width),
                        height: Math.round(rect.height)
                    }});
                    
                    // Draw overlay
                    let div = document.createElement("div");
                    div.className = "som-overlay-box";
                    div.style.position = "absolute";
                    div.style.left = (rect.x + window.scrollX) + "px";
                    div.style.top = (rect.y + window.scrollY) + "px";
                    div.style.width = rect.width + "px";
                    div.style.height = rect.height + "px";
                    div.style.border = "2px solid red";
                    div.style.backgroundColor = "rgba(255,0,0,0.1)";
                    div.style.zIndex = "999999";
                    div.style.pointerEvents = "none";
                    
                    let label = document.createElement("span");
                    label.innerText = counter;
                    label.style.position = "absolute";
                    label.style.top = "-15px";
                    label.style.left = "0";
                    label.style.backgroundColor = "red";
                    label.style.color = "white";
                    label.style.fontSize = "12px";
                    label.style.padding = "2px";
                    label.style.fontWeight = "bold";
                    
                    div.appendChild(label);
                    document.body.appendChild(div);
                    counter++;
                }}
            }});
            return data;
        }}''', selector)
        
        # Take screenshot of the SOM overlay
        screenshot_res = await take_screenshot(label="som_overlay")
        base64_image = screenshot_res.get("data", {}).get("base64") if screenshot_res.get("success") else None
        
        # Clean up overlay
        await frame.evaluate('''() => {
            document.querySelectorAll(".som-overlay-box").forEach(el => el.remove());
        }''')
        
        duration = time.time() - start_time
        logger.info(f"Tool execution finished: get_page_elements (duration: {duration:.2f}s) - Outcome: Success")
        return _build_result(True, data={"elements": elements_data, "som_screenshot_base64": base64_image})
    except Exception as e:
        logger.error(f"Get elements error: {e}")
        return _build_result(False, error=str(e))


async def wait_for_selector(selector: str, timeout_ms: int = 10000, iframe_selector: Optional[str] = None) -> ToolResult:
    """
    Explicit wait helper for hydration / race conditions.
    """
    if not session.page:
        return _build_result(False, error="Browser page not initialized.")
    
    start_time = time.time()
    try:
        logger.info(f"Tool execution started: wait_for_selector (selector={selector}, timeout={timeout_ms})")
        locator = _resolve_locator(selector, iframe_selector)
        await locator.wait_for(state="attached", timeout=timeout_ms)
        duration = time.time() - start_time
        logger.info(f"Tool execution finished: wait_for_selector (duration: {duration:.2f}s) - Outcome: Success")
        return _build_result(True, data=f"Element {selector} is attached.")
    except PlaywrightTimeoutError:
        return _build_result(False, error=f"Timeout waiting for {selector} to be attached.")
    except Exception as e:
        return _build_result(False, error=str(e))
