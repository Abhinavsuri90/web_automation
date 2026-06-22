import asyncio
import os
import sys
from dotenv import load_dotenv

# Load env variables before importing agent modules that depend on them
load_dotenv()

from agent.orchestrator import Orchestrator
from agent.logger import logger

async def main():
    target_url = os.environ.get("TARGET_URL", "https://ui.shadcn.com/docs/forms/react-hook-form")
    if not target_url:
        logger.error("TARGET_URL not specified in .env or arguments.")
        sys.exit(1)
        
    logger.info(f"Starting Website Automation Agent for {target_url}")
    
    orchestrator = Orchestrator(target_url=target_url)
    try:
        await orchestrator.run()
        logger.info("Agent execution completed successfully.")
    except Exception as e:
        logger.error(f"Agent execution failed with unhandled exception: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
