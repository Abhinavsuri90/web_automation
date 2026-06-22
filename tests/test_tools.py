import pytest
from unittest.mock import MagicMock, AsyncMock, patch
from agent import tools

@pytest.fixture
def mock_session():
    with patch('agent.tools.session') as mock:
        mock.start = AsyncMock()
        mock.close = AsyncMock()
        
        # page is a MagicMock to allow synchronous methods like page.locator()
        mock_page = MagicMock()
        mock_page.viewport_size = {"width": 1280, "height": 800}
        mock_page.goto = AsyncMock()
        mock_page.screenshot = AsyncMock()
        
        mock_page.mouse = MagicMock()
        mock_page.mouse.click = AsyncMock()
        mock_page.mouse.dblclick = AsyncMock()
        mock_page.mouse.wheel = AsyncMock()
        
        mock.page = mock_page
        yield mock

@pytest.mark.asyncio
async def test_open_browser(mock_session):
    result = await tools.open_browser(headless=True)
    assert result["success"] is True
    mock_session.start.assert_called_once_with(headless=True)

@pytest.mark.asyncio
async def test_navigate_to_url(mock_session):
    result = await tools.navigate_to_url("https://example.com")
    assert result["success"] is True
    mock_session.page.goto.assert_called_once()

@pytest.mark.asyncio
async def test_take_screenshot(mock_session):
    with patch("builtins.open"), patch("base64.b64encode") as mock_b64, patch("os.makedirs") as mock_makedirs:
        mock_b64.return_value.decode.return_value = "fake_base64"
        result = await tools.take_screenshot("test")
        assert result["success"] is True
        mock_session.page.screenshot.assert_called_once()
        assert "fake_base64" == result["data"]["base64"]

@pytest.mark.asyncio
async def test_click_on_screen(mock_session):
    result = await tools.click_on_screen(100, 100)
    assert result["success"] is True
    mock_session.page.mouse.click.assert_called_once_with(100, 100)

@pytest.mark.asyncio
async def test_click_on_screen_out_of_bounds(mock_session):
    result = await tools.click_on_screen(2000, 2000)
    assert result["success"] is False
    assert "out of viewport bounds" in result["error"]
    
@pytest.mark.asyncio
async def test_send_keys(mock_session):
    mock_locator = MagicMock()
    mock_locator.wait_for = AsyncMock()
    mock_locator.clear = AsyncMock()
    mock_locator.fill = AsyncMock()
    mock_locator.first = mock_locator
    
    mock_session.page.locator.return_value = mock_locator
    
    result = await tools.send_keys("input", "test")
    assert result["success"] is True
    mock_locator.wait_for.assert_called_once_with(state="visible", timeout=10000)
    mock_locator.clear.assert_called_once()
    mock_locator.fill.assert_called_once_with("test", timeout=5000)
    
@pytest.mark.asyncio
async def test_send_keys_fallback(mock_session):
    mock_locator = MagicMock()
    mock_locator.wait_for = AsyncMock()
    mock_locator.clear = AsyncMock()
    mock_locator.fill = AsyncMock(side_effect=Exception("Fill failed"))
    mock_locator.press_sequentially = AsyncMock()
    mock_locator.first = mock_locator
    
    mock_session.page.locator.return_value = mock_locator
    
    result = await tools.send_keys("input", "test")
    assert result["success"] is True
    mock_locator.wait_for.assert_called_once_with(state="visible", timeout=10000)
    mock_locator.clear.assert_called_once()
    mock_locator.fill.assert_called_once_with("test", timeout=5000)
    mock_locator.press_sequentially.assert_called_once_with("test", delay=50)

@pytest.mark.asyncio
async def test_scroll(mock_session):
    result = await tools.scroll(direction="down", amount_px=500)
    assert result["success"] is True
    mock_session.page.mouse.wheel.assert_called_once_with(0, 500)

@pytest.mark.asyncio
async def test_double_click(mock_session):
    result = await tools.double_click(x=10, y=10)
    assert result["success"] is True
    mock_session.page.mouse.dblclick.assert_called_once_with(10, 10)

@pytest.mark.asyncio
async def test_double_click_missing_args(mock_session):
    result = await tools.double_click()
    assert result["success"] is False
