# WebSocket Client for Real-Time Data

import asyncio
import json
import websocket
import threading
from typing import Callable, Dict, Optional
from utils import logger
from config import kalshi_config


class KalshiWebSocketClient:
    """
    WebSocket client for real-time Kalshi market data
    
    Handles:
    - Price updates
    - Orderbook updates
    - Trade notifications
    """
    
    def __init__(self):
        self.ws = None
        self.url = "wss://trading-api.kalshi.com/v1/ws"  # Production
        if kalshi_config.demo:
            self.url = "wss://demo-api.kalshi.co/v1/ws"
        
        self.token = None
        self.connected = False
        self.reconnect_interval = 5  # seconds
        
        # Callbacks
        self.price_callbacks: Dict[str, Callable] = {}
        self.trade_callbacks: Dict[str, Callable] = {}
        self.connection_callback: Optional[Callable] = None
        
        # Thread management
        self.thread = None
        self.running = False
    
    def set_token(self, token: str):
        """Set authentication token"""
        self.token = token
    
    def on_message(self, ws, message):
        """Handle incoming WebSocket message"""
        try:
            data = json.loads(message)
            msg_type = data.get('type', 'unknown')
            
            if msg_type == 'price':
                self._handle_price_update(data)
            elif msg_type == 'trade':
                self._handle_trade(data)
            elif msg_type == 'connected':
                logger.info("✅ WebSocket connected")
                self.connected = True
                if self.connection_callback:
                    self.connection_callback(True)
            else:
                logger.debug(f"WS message: {msg_type}")
                
        except json.JSONDecodeError:
            logger.error(f"Failed to parse WS message: {message}")
        except Exception as e:
            logger.error(f"WS message error: {e}")
    
    def on_error(self, ws, error):
        """Handle WebSocket error"""
        logger.error(f"WebSocket error: {error}")
        self.connected = False
        if self.connection_callback:
            self.connection_callback(False)
    
    def on_close(self, ws, close_status_code, close_msg):
        """Handle WebSocket close"""
        logger.warning(f"WebSocket closed: {close_status_code} - {close_msg}")
        self.connected = False
        if self.connection_callback:
            self.connection_callback(False)
        
        # Auto-reconnect
        if self.running:
            logger.info(f"Reconnecting in {self.reconnect_interval}s...")
            threading.Timer(self.reconnect_interval, self.connect).start()
    
    def on_open(self, ws):
        """Handle WebSocket open"""
        logger.info("WebSocket connection opened")
        
        # Authenticate if token available
        if self.token:
            auth_msg = {
                "type": "auth",
                "token": self.token
            }
            ws.send(json.dumps(auth_msg))
        
        # Subscribe to channels
        self._subscribe_all()
    
    def _subscribe_all(self):
        """Subscribe to all registered channels"""
        if not self.ws:
            return
        
        for ticker in self.price_callbacks.keys():
            self.subscribe_to_ticker(ticker)
    
    def _handle_price_update(self, data: Dict):
        """Process price update"""
        ticker = data.get('ticker', '')
        price_data = {
            'yes_price': data.get('yes_price'),
            'no_price': data.get('no_price'),
            'yes_bid': data.get('yes_bid'),
            'yes_ask': data.get('yes_ask'),
            'no_bid': data.get('no_bid'),
            'no_ask': data.get('no_ask'),
            'timestamp': data.get('timestamp')
        }
        
        if ticker in self.price_callbacks:
            try:
                self.price_callbacks[ticker](ticker, price_data)
            except Exception as e:
                logger.error(f"Price callback error for {ticker}: {e}")
    
    def _handle_trade(self, data: Dict):
        """Process trade notification"""
        ticker = data.get('ticker', '')
        
        if ticker in self.trade_callbacks:
            try:
                self.trade_callbacks[ticker](ticker, data)
            except Exception as e:
                logger.error(f"Trade callback error for {ticker}: {e}")
    
    def connect(self):
        """Establish WebSocket connection"""
        if self.running and self.ws:
            return
        
        self.running = True
        
        self.ws = websocket.WebSocketApp(
            self.url,
            on_open=self.on_open,
            on_message=self.on_message,
            on_error=self.on_error,
            on_close=self.on_close
        )
        
        # Run in separate thread
        self.thread = threading.Thread(target=self.ws.run_forever, kwargs={
            'ping_interval': 30,
            'ping_timeout': 10
        })
        self.thread.daemon = True
        self.thread.start()
    
    def disconnect(self):
        """Close WebSocket connection"""
        self.running = False
        if self.ws:
            self.ws.close()
        if self.thread:
            self.thread.join(timeout=5)
    
    def subscribe_to_ticker(self, ticker: str):
        """Subscribe to ticker updates"""
        if not self.ws or not self.connected:
            return
        
        msg = {
            "type": "subscribe",
            "channel": "ticker",
            "ticker": ticker
        }
        self.ws.send(json.dumps(msg))
        logger.debug(f"Subscribed to {ticker}")
    
    def unsubscribe_from_ticker(self, ticker: str):
        """Unsubscribe from ticker updates"""
        if not self.ws or not self.connected:
            return
        
        msg = {
            "type": "unsubscribe",
            "channel": "ticker",
            "ticker": ticker
        }
        self.ws.send(json.dumps(msg))
    
    def register_price_callback(self, ticker: str, callback: Callable):
        """Register callback for price updates"""
        self.price_callbacks[ticker] = callback
        if self.connected:
            self.subscribe_to_ticker(ticker)
    
    def register_trade_callback(self, ticker: str, callback: Callable):
        """Register callback for trade updates"""
        self.trade_callbacks[ticker] = callback
    
    def set_connection_callback(self, callback: Callable):
        """Set callback for connection status changes"""
        self.connection_callback = callback


class AsyncWebSocketClient:
    """Async WebSocket client using websockets library"""
    
    def __init__(self):
        self.url = "wss://trading-api.kalshi.com/v1/ws"
        if kalshi_config.demo:
            self.url = "wss://demo-api.kalshi.co/v1/ws"
        
        self.websocket = None
        self.connected = False
        self.callbacks: Dict[str, Callable] = {}
    
    async def connect(self):
        """Connect to WebSocket"""
        import websockets
        
        try:
            self.websocket = await websockets.connect(self.url)
            self.connected = True
            logger.info("✅ Async WebSocket connected")
            
            # Start listener
            await self._listen()
            
        except Exception as e:
            logger.error(f"Async WebSocket connection failed: {e}")
            self.connected = False
    
    async def _listen(self):
        """Listen for messages"""
        import websockets
        
        try:
            async for message in self.websocket:
                data = json.loads(message)
                await self._handle_message(data)
        except websockets.exceptions.ConnectionClosed:
            logger.warning("WebSocket connection closed")
            self.connected = False
        except Exception as e:
            logger.error(f"WebSocket listener error: {e}")
    
    async def _handle_message(self, data: Dict):
        """Handle incoming message"""
        msg_type = data.get('type', 'unknown')
        ticker = data.get('ticker', '')
        
        if ticker in self.callbacks:
            await self.callbacks[ticker](ticker, data)
    
    async def send(self, message: Dict):
        """Send message"""
        if self.websocket and self.connected:
            await self.websocket.send(json.dumps(message))
    
    async def subscribe(self, ticker: str):
        """Subscribe to ticker"""
        await self.send({
            "type": "subscribe",
            "channel": "ticker",
            "ticker": ticker
        })
    
    async def close(self):
        """Close connection"""
        if self.websocket:
            await self.websocket.close()
            self.connected = False
