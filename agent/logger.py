import logging
import os
from logging.handlers import RotatingFileHandler

def setup_logger(name: str = "agent") -> logging.Logger:
    """
    Sets up a structured logger that outputs INFO to the console and DEBUG to a file.
    """
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)

    # Prevent adding handlers multiple times if instantiated repeatedly
    if logger.hasHandlers():
        return logger

    # Read log file path from env or default to logs/agent.log
    log_file = os.environ.get("LOG_FILE", "logs/agent.log")

    # Ensure logs directory exists
    log_dir = os.path.dirname(log_file)
    if log_dir:
        os.makedirs(log_dir, exist_ok=True)

    # Formatter for console (human-readable)
    console_formatter = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(message)s',
        datefmt='%H:%M:%S'
    )
    
    # Formatter for file (detailed/structured)
    file_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s'
    )

    # Console Handler (INFO)
    console_handler = logging.StreamHandler()
    
    # Read log level from env or default to INFO
    env_log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
    level_mapping = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
        "CRITICAL": logging.CRITICAL
    }
    console_handler.setLevel(level_mapping.get(env_log_level, logging.INFO))
    console_handler.setFormatter(console_formatter)

    # File Handler (DEBUG)
    file_handler = RotatingFileHandler(
        log_file, 
        maxBytes=10*1024*1024, # 10 MB
        backupCount=5
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(file_formatter)

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)

    return logger

logger = setup_logger()
