import asyncio
import os
import json
from urllib.parse import urlparse
from typing import List, Dict, Any

from agent.llm_client import LLMClient
from agent.logger import logger
import agent.tools as tools_module
from agent.browser_session import session

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "open_browser",
            "description": "Launches Chromium via Playwright, creates a context with a realistic viewport and user agent.",
            "parameters": {
                "type": "object",
                "properties": {
                    "headless": {"type": "boolean", "description": "Run in headless mode"}
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "navigate_to_url",
            "description": "Navigates to the specified URL.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "The URL to navigate to"},
                    "wait_until": {"type": "string", "enum": ["load", "domcontentloaded", "networkidle", "commit"], "description": "Load state to wait for"},
                    "timeout_ms": {"type": "integer", "description": "Timeout in milliseconds"}
                },
                "required": ["url"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "take_screenshot",
            "description": "Saves a PNG screenshot of the current page viewport. Use this to see the page state.",
            "parameters": {
                "type": "object",
                "properties": {
                    "label": {"type": "string", "description": "Optional label for the screenshot filename"},
                    "full_page": {"type": "boolean", "description": "Whether to capture the full scrollable page instead of just the viewport. Defaults to false."}
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "click_on_screen",
            "description": "Performs a raw coordinate click via page.mouse.click(x, y).",
            "parameters": {
                "type": "object",
                "properties": {
                    "x": {"type": "integer", "description": "The X coordinate to click in pixels"},
                    "y": {"type": "integer", "description": "The Y coordinate to click in pixels"}
                },
                "required": ["x", "y"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "click",
            "description": "Clicks an element using a CSS or Playwright selector. This is the preferred and most reliable way to click buttons and links.",
            "parameters": {
                "type": "object",
                "properties": {
                    "selector": {"type": "string", "description": "Playwright selector or CSS selector"},
                    "iframe_selector": {"type": "string", "description": "Optional selector for an iframe containing the element"}
                },
                "required": ["selector"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "send_keys",
            "description": "Resolves element via selector, clears if requested, types text. Reliable for React inputs.",
            "parameters": {
                "type": "object",
                "properties": {
                    "selector": {"type": "string", "description": "Playwright selector or CSS selector"},
                    "text": {"type": "string", "description": "Text to type"},
                    "clear_first": {"type": "boolean", "description": "Clear field before typing (default True)"},
                    "iframe_selector": {"type": "string", "description": "Optional selector for an iframe containing the element"}
                },
                "required": ["selector", "text"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "scroll",
            "description": "Scrolls the page or a specific element.",
            "parameters": {
                "type": "object",
                "properties": {
                    "direction": {"type": "string", "enum": ["up", "down"], "description": "Scroll direction"},
                    "amount_px": {"type": "integer", "description": "Amount to scroll in pixels"},
                    "selector": {"type": "string", "description": "Optional specific element to scroll into view"},
                    "iframe_selector": {"type": "string", "description": "Optional selector for an iframe containing the element"}
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "double_click",
            "description": "Double clicks an element or coordinates.",
            "parameters": {
                "type": "object",
                "properties": {
                    "selector": {"type": "string", "description": "Optional Playwright selector"},
                    "x": {"type": "integer", "description": "Optional X coordinate in pixels"},
                    "y": {"type": "integer", "description": "Optional Y coordinate in pixels"},
                    "iframe_selector": {"type": "string", "description": "Optional selector for an iframe containing the element"}
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_page_elements",
            "description": "Returns a list of visible interactive elements with their bounding boxes to ground decisions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "selector": {"type": "string", "description": "CSS selector to filter elements (e.g., 'input, button')"},
                    "iframe_selector": {"type": "string", "description": "Optional selector for an iframe containing the elements"}
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "wait_for_selector",
            "description": "Explicit wait for an element to be attached to the DOM.",
            "parameters": {
                "type": "object",
                "properties": {
                    "selector": {"type": "string", "description": "Playwright selector"},
                    "timeout_ms": {"type": "integer", "description": "Timeout in milliseconds"},
                    "iframe_selector": {"type": "string", "description": "Optional selector for an iframe containing the element"}
                },
                "required": ["selector"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "task_complete",
            "description": "Call this tool when you have successfully completed the main objective.",
            "parameters": {
                "type": "object",
                "properties": {
                    "message": {"type": "string", "description": "Success summary"}
                },
                "required": ["message"]
            }
        }
    }
]

class Orchestrator:
    """
    The ReAct-style agent loop.
    Interacts with the LLM and delegates to Tools.
    """
    def __init__(self, target_url: str):
        self.target_url = target_url
        self.llm = LLMClient()
        self.max_steps = int(os.environ.get("MAX_STEPS", 25))
        self.messages: List[Dict[str, Any]] = []
        
        # System prompt describing the goal and site-specific quirks
        self.system_prompt = f"""
You are an autonomous web automation agent. Your objective is to:
1. Open a browser (using open_browser) and navigate to {self.target_url} (using navigate_to_url).
2. Find the primary form on the page (e.g., a demo form, contact form, or submission form).
3. Call get_page_elements to find the exact selectors of fields and their properties. Do not guess element selectors.
4. Explore the form to identify all its input fields (including required text fields, textareas, checkboxes, selects/dropdowns).
5. Intelligently fill out ALL required fields with reasonable, realistic test data based on the labels. Use send_keys for inputs and click for buttons/toggles.
6. Click the submit button.
7. Explicitly verify that the submission was successful (e.g., look for a success toast, confirmation text, or navigation). If there are validation errors or missing fields, correct your inputs and resubmit!
8. Call task_complete when finished.

You operate in a visual feedback loop: after every tool execution, a viewport screenshot is taken automatically. Look at the screenshot to confirm the results of your actions and inspect the page state.
IMPORTANT: DO NOT scroll by small amounts (e.g. 100px). If you need to scroll, use amount_px=600 or larger to explore efficiently.
        """.strip()

    async def execute_tool(self, tool_name: str, tool_args: Dict[str, Any]) -> Dict[str, Any]:
        """
        Dynamically calls the corresponding function in tools.py
        """
        if tool_name == "task_complete":
            return {"success": True, "data": tool_args.get("message", "Task marked complete.")}
            
        tool_func = getattr(tools_module, tool_name, None)
        if not tool_func:
            return {"success": False, "error": f"Tool '{tool_name}' not implemented."}
            
        try:
            result = await tool_func(**tool_args)
            return result
        except Exception as e:
            logger.error(f"Error executing tool {tool_name}: {e}")
            return {"success": False, "error": str(e)}

    async def run(self):
        """
        Main ReAct loop.
        """
        logger.info(f"Starting agent loop for target URL: {self.target_url}")
        
        # Initial user message
        self.messages.append({
            "role": "user",
            "content": f"Please execute the objective on {self.target_url}."
        })
        
        step_count = 0
        task_completed = False
        
        while step_count < self.max_steps and not task_completed:
            step_count += 1
            logger.info(f"--- Agent Step {step_count}/{self.max_steps} ---")
            
            # 0. Redirect Detection
            if session.page:
                current_url = session.page.url
                target_host = urlparse(self.target_url).hostname
                current_host = urlparse(current_url).hostname
                if target_host and current_host and current_host != target_host:
                    logger.warning(f"Redirect detected: current host {current_host} differs from target {target_host}")
                    self.messages.append({
                        "role": "user",
                        "content": f"WARNING: The browser was redirected to a different host: {current_url}. Determine if this is expected or abort."
                    })
            
            # 1. Get next action from LLM
            retry_count = 0
            while retry_count < 3:
                try:
                    response = await self.llm.get_next_action(self.system_prompt, self.messages, TOOL_DEFINITIONS)
                    break
                except Exception as e:
                    retry_count += 1
                    logger.warning(f"LLM call failed (attempt {retry_count}/3): {e}")
                    if retry_count >= 3:
                        logger.error(f"LLM API failed after 3 retries. Last error: {e}")
                        if session.page:
                            await tools_module.take_screenshot(label="failure_llm_retries")
                        raise RuntimeError(f"LLM API failed after 3 retries: {e}")
                    await asyncio.sleep(2 ** retry_count) # Exponential backoff
            
            # 2. Extract tool calls
            if not getattr(response, "choices", None):
                logger.error(f"Invalid response from LLM (missing choices): {response}")
                raise RuntimeError(f"Invalid response from LLM: {response}")
            
            message = response.choices[0].message
            
            # Append assistant message so context is retained
            # Convert the pydantic model to dict, drop empty fields to satisfy API
            msg_dict = message.model_dump(exclude_none=True)
            self.messages.append(msg_dict)
            
            tool_calls = message.tool_calls
            if not tool_calls:
                logger.warning("No tool call in assistant response. Asking LLM to take an action.")
                self.messages.append({
                    "role": "user",
                    "content": "You didn't call any tools. Please call a tool to proceed with the objective."
                })
                continue
                
            images_to_send = []
            
            for tool_call in tool_calls:
                tool_name = tool_call.function.name
                # OpenAI returns arguments as a JSON string
                try:
                    tool_args = json.loads(tool_call.function.arguments)
                except json.JSONDecodeError as e:
                    logger.error(f"Failed to parse tool arguments: {e}")
                    self.messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "name": tool_name,
                        "content": "Tool failed. Error: Invalid JSON arguments provided."
                    })
                    continue
                
                logger.info(f"LLM Decision: Calling '{tool_name}' with args {json.dumps(tool_args)}")
                
                if tool_name == "task_complete":
                    task_completed = True
                    logger.info("Agent signaled task completion.")
                    
                # 3. Execute tool
                result = await self.execute_tool(tool_name, tool_args)
                
                # Automatically take a screenshot if it wasn't the task_complete or screenshot tool itself
                base_screenshot = None
                if tool_name not in ["take_screenshot", "task_complete", "open_browser", "get_page_elements"] and session.page:
                    logger.debug("Auto-capturing screenshot after tool execution.")
                    screenshot_res = await tools_module.take_screenshot(label=f"step_{step_count}_{tool_name}", full_page=False)
                    if screenshot_res.get("success"):
                        base_screenshot = screenshot_res.get("data", {}).get("base64")
                
                # Format result for LLM
                som_b64 = None
                tool_b64 = None
                if result["success"]:
                    data = result.get('data')
                    # Extract and pop huge base64 strings so they don't pollute the LLM text message content
                    if isinstance(data, dict):
                        data = dict(data)  # shallow copy to avoid side-effects
                        if "som_screenshot_base64" in data:
                            som_b64 = data.pop("som_screenshot_base64")
                        if "base64" in data:
                            tool_b64 = data.pop("base64")
                    
                    self.messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "name": tool_name,
                        "content": f"Tool succeeded. Result: {data}"
                    })
                else:
                    self.messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "name": tool_name,
                        "content": f"Tool failed. Error: {result.get('error')}"
                    })
                    
                image_to_send = som_b64 or tool_b64 or base_screenshot
                if image_to_send:
                    images_to_send.append((tool_name, image_to_send))

            # If we have any visual grounding to return across these tool calls, append the LATEST one 
            # as a subsequent user message. OpenAI requires all "tool" messages to immediately follow 
            # the assistant message, so we must append this image AFTER the loop!
            if images_to_send:
                last_tool_name, last_image = images_to_send[-1]
                
                # Strip out previous screenshots from chat history to avoid massively exploding the context payload
                for msg_entry in self.messages:
                    if msg_entry.get("role") == "user" and isinstance(msg_entry.get("content"), list):
                        for idx, item in enumerate(msg_entry["content"]):
                            if item.get("type") == "image_url":
                                msg_entry["content"][idx] = {
                                    "type": "text", 
                                    "text": "[Previous screenshot omitted to save tokens]"
                                }

                self.messages.append({
                    "role": "user",
                    "content": [
                        {
                            "type": "text", 
                            "text": f"Screenshot of page state after {last_tool_name}:"
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{last_image}"}
                        }
                    ]
                })
        
        if step_count >= self.max_steps:
            logger.error("Max steps reached without completion.")
            if session.page:
                await tools_module.take_screenshot(label="failure_max_steps")
        else:
            logger.info("Agent loop completed successfully.")
        
        await session.close()
