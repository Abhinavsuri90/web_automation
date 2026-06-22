# 🤖 React Form Autofill Agent (react-form-solver)

An autonomous, vision-enabled web automation agent built with Playwright and Python. It navigates complex web pages, discovers interactive elements dynamically, and intelligently fills out forms—including those nested within shadow DOMs and sandboxed iframes (like shadcn/ui components).

## ✨ Features
- **Visual Grounding**: Takes real-time viewport screenshots to ground LLM decisions, allowing the agent to "see" layout changes and validation errors.
- **Dynamic Element Discovery**: Uses JavaScript overlays to discover exact selectors, bypassing the need for hardcoded locators.
- **Self-Healing Execution**: Automatically retries on timeouts and corrects its own form inputs based on visual feedback (e.g., if a title is too long, it sees the error toast and rewrites it).
- **Universal LLM Compatibility**: Designed to run seamlessly with standard OpenAI schema or alternatives via OpenRouter (e.g., `minimax/minimax-m3`), with optimized, stripped-down text payloads to save tokens.

## 🚀 Quick Start

1. Clone the repository and configure your environment:
   ```bash
   python -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   playwright install chromium
   
   cp .env.example .env
   # Add your OpenRouter/OpenAI API key to .env
   ```

2. Run the agent:
   ```bash
   python main.py
   ```

## 🛠 Architecture
This agent utilizes a ReAct (Reasoning + Acting) loop. At each step, the LLM receives the full interaction history and a suite of tools (like `click`, `send_keys`, `get_page_elements`, `take_screenshot`). It delegates to the `Orchestrator` to execute these actions, which securely passes browser states back to the LLM until the `task_complete` signal is achieved.

## 📄 License
MIT
