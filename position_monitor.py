# Position Monitor with WebSocket Support

import asyncio
import threading
from typing import Dict, List, Callable, Optional
from datetime import datetime
from utils import logger
from trading.risk import RiskManager, Position
from websocket_client import KalshiWebSocketClient


class PositionMonitor:
    """
    Real-time position monitoring using WebSocket
    
    Features:
    - Real-time P&L updates
    - Automatic stop-loss/take-profit execution
    - Position status tracking
    """
    
    def __init__(self, kalshi_client, risk_manager: RiskManager):
        self.kalshi = kalshi_client
        self.risk = risk_manager
        self.ws_client = KalshiWebSocketClient()
        
        # Price cache
        self.price_cache: Dict[str, float] = {}
        
        # Callbacks
        self.on_exit: Optional[Callable] = None
        self.on_update: Optional[Callable] = None
        
        # Monitoring thread
        self.monitoring = False
        self.monitor_thread = None
        self.check_interval = 5  # seconds
    
    def start(self, token: str = None):
        """Start position monitoring"""
        if token:
            self.ws_client.set_token(token)
        
        # Set up callbacks
        self.ws_client.set_connection_callback(self._on_connection_change)
        
        # Start WebSocket
        self.ws_client.connect()
        
        # Start monitoring loop
        self.monitoring = True
        self.monitor_thread = threading.Thread(target=self._monitor_loop)
        self.monitor_thread.daemon = True
        self.monitor_thread.start()
        
        logger.info("📡 Position monitoring started")
    
    def stop(self):
        """Stop position monitoring"""
        self.monitoring = False
        self.ws_client.disconnect()
        
        if self.monitor_thread:
            self.monitor_thread.join(timeout=5)
        
        logger.info("📡 Position monitoring stopped")
    
    def _on_connection_change(self, connected: bool):
        """Handle WebSocket connection status change"""
        if connected:
            # Re-subscribe to all open positions
            for ticker in self.risk.positions.keys():
                self._subscribe_to_position(ticker)
    
    def _subscribe_to_position(self, ticker: str):
        """Subscribe to position updates"""
        self.ws_client.register_price_callback(
            ticker, 
            self._on_price_update
        )
        
        # Also use polling fallback
        self.ws_client.subscribe_to_ticker(ticker)
    
    def _on_price_update(self, ticker: str, price_data: Dict):
        """Handle real-time price update"""
        # Update price cache
        if ticker in self.risk.positions:
            position = self.risk.positions[ticker]
            
            # Get relevant price based on position side
            if position.side == 'YES':
                new_price = price_data.get('yes_price') or price_data.get('yes_bid')
            else:
                new_price = price_data.get('no_price') or price_data.get('no_bid')
            
            if new_price:
                self.price_cache[ticker] = new_price
                position.update_price(new_price)
                
                # Log significant moves
                if abs(position.pnl_pct) >= 5 and abs(position.pnl_pct) % 5 < 1:
                    logger.position(ticker, position.pnl_pct, "monitoring")
                
                # Callback
                if self.on_update:
                    self.on_update(ticker, position)
    
    def _monitor_loop(self):
        """Main monitoring loop"""
        while self.monitoring:
            try:
                self._check_positions()
                
                # Poll for any missing prices
                self._poll_prices()
                
                # Sleep
                import time
                time.sleep(self.check_interval)
                
            except Exception as e:
                logger.error(f"Monitor loop error: {e}")
                import time
                time.sleep(1)
    
    def _check_positions(self):
        """Check all positions for exit conditions"""
        exits = self.risk.update_positions(self.price_cache)
        
        for ticker, reason in exits:
            position = self.risk.positions.get(ticker)
            if position:
                exit_price = self.price_cache.get(ticker, position.current_price)
                
                logger.position(ticker, position.pnl_pct, f"EXIT_{reason}")
                
                # Execute close
                closed_pos = self.risk.close_position(ticker, exit_price, reason)
                
                if closed_pos and self.on_exit:
                    self.on_exit(ticker, closed_pos, reason)
    
    def _poll_prices(self):
        """Fallback polling for prices not received via WebSocket"""
        for ticker, position in self.risk.positions.items():
            if position.status != "open":
                continue
            
            # If no recent price, fetch from API
            if ticker not in self.price_cache:
                try:
                    market = self.kalshi.get_market(ticker)
                    if market:
                        if position.side == 'YES':
                            price = market.get('yes_bid', position.entry_price)
                        else:
                            price = market.get('no_bid', position.entry_price)
                        
                        self.price_cache[ticker] = price
                        position.update_price(price)
                except Exception as e:
                    logger.debug(f"Price poll failed for {ticker}: {e}")
    
    def add_position(self, ticker: str):
        """Add a new position to monitor"""
        if ticker in self.risk.positions:
            self._subscribe_to_position(ticker)
            logger.info(f"📡 Now monitoring {ticker}")
    
    def remove_position(self, ticker: str):
        """Remove position from monitoring"""
        self.ws_client.unsubscribe_from_ticker(ticker)
        if ticker in self.price_cache:
            del self.price_cache[ticker]
    
    def get_position_summary(self) -> Dict:
        """Get current position summary"""
        return self.risk.get_position_summary()
    
    def emergency_close_all(self):
        """Emergency close all positions"""
        logger.critical("🚨 EMERGENCY CLOSE ALL POSITIONS")
        
        # Get latest prices
        for ticker in list(self.risk.positions.keys()):
            try:
                market = self.kalshi.get_market(ticker)
                if market:
                    price = market.get('yes_bid', 50)
                    self.price_cache[ticker] = price
            except:
                pass
        
        self.risk.emergency_close_all(self.price_cache)


class AsyncPositionMonitor:
    """Async version of position monitor"""
    
    def __init__(self, kalshi_client, risk_manager: RiskManager):
        self.kalshi = kalshi_client
        self.risk = risk_manager
        self.price_cache: Dict[str, float] = {}
        self.monitoring = False
        self.task = None
    
    async def start(self):
        """Start async monitoring"""
        self.monitoring = True
        self.task = asyncio.create_task(self._monitor_loop())
        logger.info("📡 Async position monitoring started")
    
    async def stop(self):
        """Stop monitoring"""
        self.monitoring = False
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        logger.info("📡 Async position monitoring stopped")
    
    async def _monitor_loop(self):
        """Async monitoring loop"""
        while self.monitoring:
            try:
                self._check_positions()
                await asyncio.sleep(5)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Async monitor error: {e}")
                await asyncio.sleep(1)
    
    def _check_positions(self):
        """Check positions for exits"""
        exits = self.risk.update_positions(self.price_cache)
        for ticker, reason in exits:
            position = self.risk.positions.get(ticker)
            if position:
                exit_price = self.price_cache.get(ticker, position.current_price)
                self.risk.close_position(ticker, exit_price, reason)
