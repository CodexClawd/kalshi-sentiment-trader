# Kalshi API Client

import requests
import json
from typing import List, Dict, Optional
from datetime import datetime
from utils import logger
from config import kalshi_config, trading_config


class KalshiClient:
    """Kalshi API client with demo mode support"""
    
    def __init__(self):
        self.base_url = kalshi_config.base_url
        self.demo = kalshi_config.demo
        self.session = requests.Session()
        self.token = None
        self.user_id = None
        
        # Track rate limits
        self.rate_limit_remaining = 100
        self.rate_limit_reset = None
    
    def login(self, email: str = None, password: str = None) -> bool:
        """
        Login to Kalshi API
        
        Returns True on successful login
        """
        email = email or kalshi_config.email
        password = password or kalshi_config.password
        
        if not email or not password:
            logger.error("❌ Kalshi credentials not configured")
            return False
        
        try:
            logger.info(f"🔐 Logging into Kalshi ({'DEMO' if self.demo else 'LIVE'})...")
            
            response = self.session.post(
                f"{self.base_url}/login",
                json={"email": email, "password": password}
            )
            response.raise_for_status()
            
            data = response.json()
            self.token = data.get('token')
            self.user_id = data.get('user_id')
            
            if self.token:
                self.session.headers['Authorization'] = f"Bearer {self.token}"
                logger.info(f"✅ Logged in as {email}")
                return True
            else:
                logger.error("❌ Login failed: No token received")
                return False
                
        except requests.exceptions.RequestException as e:
            logger.error(f"❌ Login failed: {e}")
            return False
    
    def get_balance(self) -> Optional[Dict]:
        """Get account balance"""
        if not self.token:
            logger.error("Not logged in")
            return None
        
        try:
            response = self.session.get(f"{self.base_url}/portfolio/balance")
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to get balance: {e}")
            return None
    
    def get_positions(self, status: str = "open") -> List[Dict]:
        """Get open positions"""
        if not self.token:
            return []
        
        try:
            response = self.session.get(
                f"{self.base_url}/portfolio/positions",
                params={"status": status}
            )
            response.raise_for_status()
            return response.json().get('positions', [])
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to get positions: {e}")
            return []
    
    def get_markets(self, 
                   limit: int = 100,
                   min_volume: int = None,
                   min_open_interest: int = None,
                   max_settlement_days: int = None,
                   event_ticker: str = None,
                   status: str = "open") -> List[Dict]:
        """
        Get markets with optional filtering
        
        Args:
            limit: Maximum markets to return
            min_volume: Minimum volume filter
            min_open_interest: Minimum open interest filter
            max_settlement_days: Maximum days to settlement
            event_ticker: Filter by event
            status: Market status
        """
        if not self.token:
            logger.error("Not logged in")
            return []
        
        params = {
            "limit": limit,
            "status": status
        }
        
        if event_ticker:
            params["event_ticker"] = event_ticker
        
        try:
            response = self.session.get(
                f"{self.base_url}/markets",
                params=params
            )
            response.raise_for_status()
            
            markets = response.json().get('markets', [])
            
            # Apply custom filters
            filtered = self._filter_markets(
                markets,
                min_volume=min_volume or trading_config.min_volume,
                min_open_interest=min_open_interest or trading_config.min_open_interest,
                max_settlement_days=max_settlement_days or trading_config.max_days_to_settlement
            )
            
            logger.info(f"📊 Found {len(filtered)} markets passing filters (from {len(markets)} total)")
            return filtered
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to get markets: {e}")
            return []
    
    def _filter_markets(self, markets: List[Dict],
                       min_volume: int,
                       min_open_interest: int,
                       max_settlement_days: int) -> List[Dict]:
        """Apply custom filters to markets"""
        filtered = []
        
        for market in markets:
            # Volume filter
            volume = market.get('volume', 0)
            if volume < min_volume:
                continue
            
            # Open interest filter
            oi = market.get('open_interest', 0)
            if oi < min_open_interest:
                continue
            
            # Settlement date filter
            settlement_date = market.get('settlement_date', '')
            if settlement_date:
                try:
                    settlement = datetime.fromisoformat(settlement_date.replace('Z', '+00:00'))
                    days_to_settlement = (settlement - datetime.now().astimezone()).days
                    if days_to_settlement > max_settlement_days or days_to_settlement < 0:
                        continue
                    market['days_to_settlement'] = days_to_settlement
                except:
                    pass
            
            # Add best bid/ask
            market['yes_ask'] = market.get('yes_ask', 50)
            market['yes_bid'] = market.get('yes_bid', 50)
            market['no_ask'] = market.get('no_ask', 50)
            market['no_bid'] = market.get('no_bid', 50)
            
            filtered.append(market)
        
        # Sort by opportunity score
        filtered.sort(key=self._market_score, reverse=True)
        
        return filtered
    
    def _market_score(self, market: Dict) -> float:
        """Calculate opportunity score for sorting"""
        score = 0
        
        # Volume score
        volume = market.get('volume', 0)
        score += min(volume / 50000, 1) * 0.25
        
        # Time score (prioritize sooner settlement)
        days = market.get('days_to_settlement', 7)
        if days < 3:
            score += 0.30
        else:
            score += max(0, (7 - days) / 7) * 0.30
        
        # Open interest score
        oi = market.get('open_interest', 0)
        score += min(oi / 5000, 1) * 0.20
        
        # Spread score (tighter spread = better)
        yes_ask = market.get('yes_ask', 50)
        yes_bid = market.get('yes_bid', 50)
        spread = yes_ask - yes_bid
        score += (1 - min(spread / 10, 1)) * 0.25
        
        return score
    
    def get_market(self, ticker: str) -> Optional[Dict]:
        """Get specific market details"""
        if not self.token:
            return None
        
        try:
            response = self.session.get(f"{self.base_url}/markets/{ticker}")
            response.raise_for_status()
            return response.json().get('market')
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to get market {ticker}: {e}")
            return None
    
    def get_orderbook(self, ticker: str) -> Optional[Dict]:
        """Get orderbook for a market"""
        if not self.token:
            return None
        
        try:
            response = self.session.get(
                f"{self.base_url}/markets/{ticker}/orderbook"
            )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to get orderbook for {ticker}: {e}")
            return None
    
    def place_order(self, ticker: str, side: str, action: str,
                   price: int, count: int, client_order_id: str = None) -> Optional[Dict]:
        """
        Place an order
        
        Args:
            ticker: Market ticker
            side: 'yes' or 'no'
            action: 'buy' or 'sell'
            price: Price in cents (1-99)
            count: Number of contracts
            client_order_id: Optional order ID
        """
        if not self.token:
            logger.error("Not logged in")
            return None
        
        if self.demo:
            logger.info(f"📝 DEMO ORDER: {action.upper()} {side.upper()} {count}@{price}¢ on {ticker}")
            return {"order_id": "DEMO", "status": "accepted"}
        
        order_data = {
            "ticker": ticker,
            "side": side,
            "action": action,
            "price": price,
            "count": count,
            "client_order_id": client_order_id or f"kalshi_bot_{datetime.now().timestamp()}"
        }
        
        try:
            response = self.session.post(
                f"{self.base_url}/portfolio/orders",
                json=order_data
            )
            response.raise_for_status()
            
            result = response.json()
            logger.trade("ORDER_PLACED", ticker, {
                'side': side,
                'action': action,
                'price': price,
                'count': count,
                'order_id': result.get('order_id')
            })
            return result
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to place order: {e}")
            return None
    
    def cancel_order(self, order_id: str) -> bool:
        """Cancel an order"""
        if not self.token:
            return False
        
        try:
            response = self.session.delete(
                f"{self.base_url}/portfolio/orders/{order_id}"
            )
            return response.status_code == 200
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to cancel order: {e}")
            return False
    
    def get_events(self, limit: int = 100) -> List[Dict]:
        """Get events"""
        if not self.token:
            return []
        
        try:
            response = self.session.get(
                f"{self.base_url}/events",
                params={"limit": limit}
            )
            response.raise_for_status()
            return response.json().get('events', [])
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to get events: {e}")
            return []
