import os
from typing import List, Dict, Any
from openai import AsyncOpenAI
from agent.logger import logger

class LLMClient:
    """
    Thin wrapper around the OpenAI SDK configured for OpenRouter.
    """
    
    def __init__(self):
        api_key = os.environ.get("OPENROUTER_API_KEY")
        if not api_key:
            raise ValueError("OPENROUTER_API_KEY environment variable is missing")
            
        self.client = AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=api_key,
        )
        self.model = os.environ.get("LLM_MODEL", "minimax/minimax-m3")

    async def get_next_action(
        self, 
        system_prompt: str, 
        messages: List[Dict[str, Any]], 
        tools: List[Dict[str, Any]]
    ) -> Any:
        """
        Sends the conversation history and available tools to OpenRouter.
        """
        try:
            # Prepend system prompt to the messages list per OpenAI schema
            api_messages = [{"role": "system", "content": system_prompt}] + messages
            
            logger.debug(f"Sending request to {self.model} with {len(api_messages)} messages and {len(tools)} tools.")
            
            # Save messages for debugging
            try:
                import json
                os.makedirs("logs", exist_ok=True)
                with open("logs/api_messages.json", "w") as f:
                    json.dump(api_messages, f, indent=2)
            except Exception as e:
                logger.error(f"Failed to log api_messages: {e}")
            
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=api_messages,
                tools=tools,
                tool_choice="auto",
                temperature=0.0
            )
            return response
        except Exception as e:
            logger.error(f"LLM API Error: {e}")
            raise
