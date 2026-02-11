# Polymarket Client for Cross-Platform Comparison

import requests
import json
from typing import Dict, Optional, List
from datetime import datetime
from utils import logger


class PolymarketClient:
    """
    Polymarket API/scraper for cross-platform price comparison
    
    Note: Polymarket API is limited. This implementation uses
    available endpoints and falls back to web scraping if needed.
    """
    
    def __init__(self):
        self.base_url = "https://api.polymarket.com"
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
    
    def get_markets(self, limit: int = 100, active: bool = True) -> List[Dict]:
        """
        Get active markets from Polymarket
        
        Returns list of markets with pricing data
        """
        try:
            # Polymarket API endpoint
            response = self.session.get(
                f"{self.base_url}/markets",
                params={
                    "limit": limit,
                    "active": active,
                    "archived": "false"
                },
                timeout=10
            )
            response.raise_for_status()
            
            markets = response.json()
            logger.info(f"📊 Retrieved {len(markets)} Polymarket markets")
            return markets
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to get Polymarket markets: {e}")
            return []
    
    def get_market(self, market_slug: str) -> Optional[Dict]:
        """Get specific market details"""
        try:
            response = self.session.get(
                f"{self.base_url}/markets/{market_slug}",
                timeout=10
            )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to get Polymarket market {market_slug}: {e}")
            return None
    
    def get_market_by_condition_id(self, condition_id: str) -> Optional[Dict]:
        """Get market by condition ID"""
        try:
            response = self.session.get(
                f"{self.base_url}/markets",
                params={"condition_ids": condition_id},
                timeout=10
            )
            response.raise_for_status()
            markets = response.json()
            return markets[0] if markets else None
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to get Polymarket market by condition: {e}")
            return None
    
    def get_prices(self, market_slug: str) -> Optional[Dict]:
        """
        Get current prices for a market
        
        Returns:
            {'yes': price, 'no': price} where prices are 0-1
        """
        market = self.get_market(market_slug)
        if not market:
            return None
        
        try:
            outcomes = market.get('outcomes', [])
            if len(outcomes) >= 2:
                yes_price = outcomes[0].get('price', 0.5)
                no_price = outcomes[1].get('price', 0.5)
                return {'yes': yes_price, 'no': no_price}
            
            # Alternative: use lastTradePrice or midpoint
            last_price = market.get('lastTradePrice', 0.5)
            return {'yes': last_price, 'no': 1 - last_price}
            
        except Exception as e:
            logger.error(f"Failed to parse Polymarket prices: {e}")
            return None
    
    def find_matching_market(self, kalshi_title: str, 
                            kalshi_ticker: str) -> Optional[Dict]:
        """
        Try to find a matching market on Polymarket
        
        This uses keyword matching on market titles
        """
        # Extract keywords from Kalshi title
        keywords = self._extract_keywords(kalshi_title)
        
        try:
            # Search Polymarket markets
            markets = self.get_markets(limit=200)
            
            best_match = None
            best_score = 0
            
            for market in markets:
                poly_title = market.get('question', '').lower()
                score = self._calculate_match_score(keywords, poly_title)
                
                if score > best_score and score > 0.5:  # Threshold
                    best_score = score
                    best_match = market
            
            if best_match:
                logger.info(f"🔗 Found Polymarket match for {kalshi_ticker}: {best_match.get('question', '')[:50]}")
            
            return best_match
            
        except Exception as e:
            logger.error(f"Failed to find matching market: {e}")
            return None
    
    def _extract_keywords(self, title: str) -> List[str]:
        """Extract significant keywords from title"""
        # Common stop words
        stop_words = {'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
                     'of', 'with', 'by', 'will', 'be', 'is', 'are', 'this', 'that', '?', '!', '.'}
        
        words = title.lower().split()
        keywords = [w.strip('?!.,') for w in words 
                   if w not in stop_words and len(w) > 2]
        
        return keywords
    
    def _calculate_match_score(self, keywords: List[str], target: str) -> float:
        """Calculate similarity score between keywords and target text"""
        if not keywords:
            return 0
        
        matches = sum(1 for kw in keywords if kw in target)
        return matches / len(keywords)
    
    def get_comparison_data(self, kalshi_markets: List[Dict]) -> Dict[str, Dict]:
        """
        Get price comparison data for multiple Kalshi markets
        
        Returns:
            Dict mapping Kalshi tickers to Polymarket price data
        """
        comparison = {}
        
        for market in kalshi_markets:
            ticker = market.get('ticker', '')
            title = market.get('title', '')
            
            # Try to find matching market
            poly_market = self.find_matching_market(title, ticker)
            
            if poly_market:
                prices = self.get_prices(poly_market.get('slug', ''))
                if prices:
                    comparison[ticker] = prices
        
        logger.info(f"🔗 Found Polymarket matches for {len(comparison)}/{len(kalshi_markets)} markets")
        return comparison
    
    def get_orderbook(self, market_slug: str) -> Optional[Dict]:
        """Get orderbook data if available"""
        try:
            # Try to get market data which may include orderbook
            response = self.session.get(
                f"{self.base_url}/markets/{market_slug}/orderbook",
                timeout=10
            )
            if response.status_code == 200:
                return response.json()
            return None
        except requests.exceptions.RequestException:
            return None


# Alternative scraper using requests/BeautifulSoup if API fails
class PolymarketScraper:
    """Fallback scraper for Polymarket data"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'application/json'
        })
    
    def scrape_market(self, url: str) -> Optional[Dict]:
        """
        Scrape market data from Polymarket URL
        
        Note: This is a basic implementation. Real scraping may need
        more sophisticated handling (Selenium, etc.)
        """
        try:
            response = self.session.get(url, timeout=10)
            response.raise_for_status()
            
            # Try to extract JSON from page
            # Polymarket typically embeds data in script tags
            import re
            
            # Look for JSON data
            patterns = [
                r'window\.__APOLLO_STATE__\s*=\s*({.+?});',
                r'"lastTradePrice":\s*([\d.]+)',
                r'"price":\s*([\d.]+)'
            ]
            
            for pattern in patterns:
                match = re.search(pattern, response.text)
                if match:
                    # Extract price data
                    return {'price': float(match.group(1))}
            
            return None
            
        except Exception as e:
            logger.error(f"Scraping failed: {e}")
            return None
