# Structured Logging Utility

import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional
from colorama import Fore, Style, init

init(autoreset=True)


class ColoredFormatter(logging.Formatter):
    """Custom formatter with colors for different log levels"""
    
    COLORS = {
        'DEBUG': Fore.CYAN,
        'INFO': Fore.GREEN,
        'WARNING': Fore.YELLOW,
        'ERROR': Fore.RED,
        'CRITICAL': Fore.MAGENTA + Style.BRIGHT,
    }
    
    def format(self, record):
        log_color = self.COLORS.get(record.levelname, Fore.WHITE)
        record.levelname = f"{log_color}{record.levelname}{Style.RESET_ALL}"
        return super().format(record)


class TradeLogger:
    """Structured logger for trading activities"""
    
    def __init__(self, name: str = "kalshi_trader", log_dir: str = "logs"):
        self.name = name
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(exist_ok=True)
        
        self.logger = logging.getLogger(name)
        self.logger.setLevel(logging.DEBUG)
        
        # Prevent duplicate handlers
        if self.logger.handlers:
            return
        
        # Console handler with colors
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.INFO)
        console_format = ColoredFormatter(
            '%(asctime)s | %(levelname)s | %(message)s',
            datefmt='%H:%M:%S'
        )
        console_handler.setFormatter(console_format)
        self.logger.addHandler(console_handler)
        
        # File handler for all logs
        timestamp = datetime.now().strftime('%Y%m%d')
        file_handler = logging.FileHandler(
            self.log_dir / f"{name}_{timestamp}.log"
        )
        file_handler.setLevel(logging.DEBUG)
        file_format = logging.Formatter(
            '%(asctime)s | %(levelname)s | %(name)s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(file_format)
        self.logger.addHandler(file_handler)
        
        # Trade-specific file handler
        trade_handler = logging.FileHandler(
            self.log_dir / f"trades_{timestamp}.log"
        )
        trade_handler.setLevel(logging.INFO)
        trade_format = logging.Formatter(
            '%(asctime)s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        trade_handler.setFormatter(trade_format)
        self.trade_logger = logging.getLogger(f"{name}_trades")
        self.trade_logger.addHandler(trade_handler)
        self.trade_logger.setLevel(logging.INFO)
    
    def debug(self, msg: str):
        self.logger.debug(msg)
    
    def info(self, msg: str):
        self.logger.info(msg)
    
    def warning(self, msg: str):
        self.logger.warning(msg)
    
    def error(self, msg: str):
        self.logger.error(msg)
    
    def critical(self, msg: str):
        self.logger.critical(msg)
    
    def trade(self, action: str, ticker: str, details: dict):
        """Log trade-specific events"""
        msg = f"TRADE | {action} | {ticker} | {details}"
        self.trade_logger.info(msg)
        self.logger.info(f"📊 {msg}")
    
    def sentiment(self, source: str, query: str, score: float, samples: int):
        """Log sentiment analysis results"""
        emoji = "📈" if score > 0 else "📉" if score < 0 else "➡️"
        self.logger.info(
            f"{emoji} Sentiment [{source}] '{query}': {score:+.3f} (n={samples})"
        )
    
    def arbitrage(self, ticker: str, yes_price: float, no_price: float, gap: float):
        """Log arbitrage opportunities"""
        self.logger.info(
            f"💰 Arbitrage [{ticker}] Yes:{yes_price}¢ No:{no_price}¢ Gap:{gap:.2f}%"
        )
    
    def position(self, ticker: str, pnl_pct: float, status: str):
        """Log position updates"""
        emoji = "🟢" if pnl_pct > 0 else "🔴" if pnl_pct < 0 else "⚪"
        self.logger.info(
            f"{emoji} Position [{ticker}] P&L: {pnl_pct:+.2f}% | {status}"
        )


# Global logger instance
logger = TradeLogger()
