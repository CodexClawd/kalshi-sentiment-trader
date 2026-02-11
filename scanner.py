# Market Scanner Module

import asyncio
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from utils import logger
from config import scanner_config, trading_config


class MarketScanner:
    """
    Market scanner with scheduled execution
    
    Runs every 5-15 minutes to find trading opportunities
    """
    
    def __init__(self, kalshi_client, polymarket_client=None):
        self.kalshi = kalshi_client
        self.polymarket = polymarket_client
        self.last_scan: Optional[datetime] = None
        self.scan_count = 0
    
    async def scan(self, limit: int = None, 
                   full_analysis: bool = False) -> List[Dict]:
        """
        Scan markets for opportunities
        
        Args:
            limit: Maximum markets to return
            full_analysis: Whether to run full sentiment analysis
        
        Returns:
            List of candidate markets
        """
        logger.info("🔍 Scanning markets...")
        
        self.last_scan = datetime.now()
        self.scan_count += 1
        
        # Fetch markets from Kalshi
        markets = self.kalshi.get_markets(
            limit=200,  # Get more to filter
            min_volume=trading_config.min_volume,
            min_open_interest=trading_config.min_open_interest,
            max_settlement_days=trading_config.max_days_to_settlement
        )
        
        if not markets:
            logger.warning("No markets found matching criteria")
            return []
        
        # Get cross-platform data if available
        polymarket_prices = {}
        if self.polymarket:
            try:
                polymarket_prices = self.polymarket.get_comparison_data(markets[:20])
            except Exception as e:
                logger.warning(f"Polymarket comparison failed: {e}")
        
        # Score and rank markets
        candidates = self._rank_markets(markets, polymarket_prices)
        
        # Return top candidates
        result_limit = limit or scanner_config.max_candidates
        top_candidates = candidates[:result_limit]
        
        logger.info(f"🎯 Found {len(top_candidates)} top candidates from {len(markets)} markets")
        
        return top_candidates
    
    def _rank_markets(self, markets: List[Dict], 
                     polymarket_prices: Dict) -> List[Dict]:
        """Rank markets by opportunity score"""
        scored = []
        
        for market in markets:
            score = self._calculate_opportunity_score(market, polymarket_prices)
            market['opportunity_score'] = score
            scored.append((score, market))
        
        # Sort by score descending
        scored.sort(key=lambda x: x[0], reverse=True)
        
        return [m for _, m in scored]
    
    def _calculate_opportunity_score(self, market: Dict,
                                    polymarket_prices: Dict) -> float:
        """
        Calculate opportunity score for a market
        
        Higher score = better opportunity
        """
        score = 0.0
        ticker = market.get('ticker', '')
        
        # Volume component (0-25 points)
        volume = market.get('volume', 0)
        volume_score = min(volume / 100000, 1) * scanner_config.volume_weight * 100
        score += volume_score
        
        # Time component - prioritize sooner settlement (0-30 points)
        days = market.get('days_to_settlement', 7)
        if days <= trading_config.priority_days_threshold:
            # Prioritize <72 hours
            time_score = scanner_config.time_weight * 100
        else:
            time_score = max(0, (trading_config.max_days_to_settlement - days) / 
                           trading_config.max_days_to_settlement) * scanner_config.time_weight * 100
        score += time_score
        
        # Spread component - tighter spread is better
        yes_ask = market.get('yes_ask', 50)
        yes_bid = market.get('yes_bid', 50)
        spread = yes_ask - yes_bid
        spread_score = (1 - min(spread / 10, 1)) * 10
        score += spread_score
        
        # Arbitrage component
        total = market.get('yes_ask', 50) + market.get('no_ask', 50)
        arb_gap = abs(100 - total)
        if arb_gap > trading_config.min_arb_gap_pct:
            arb_score = min(arb_gap / 10, 1) * scanner_config.arb_weight * 100
            score += arb_score
        
        # Cross-platform arbitrage
        if ticker in polymarket_prices:
            poly_yes = polymarket_prices[ticker].get('yes', 0) * 100
            kalshi_yes = market.get('yes_ask', 50)
            diff = abs(poly_yes - kalshi_yes)
            if diff > 2:  # >2% difference
                score += min(diff, 20)  # Up to 20 points
        
        # Price position - prefer markets not at extremes
        yes_price = market.get('yes_ask', 50)
        if 20 <= yes_price <= 80:
            score += 5  # Not near 0 or 100
        
        return score
    
    async def run_scheduled(self, callback: callable, 
                           stop_event: asyncio.Event = None):
        """
        Run scanner on schedule
        
        Args:
            callback: Function to call with scan results
            stop_event: Event to stop the loop
        """
        logger.info(f"⏰ Starting scheduled scanner ({scanner_config.interval_minutes}min intervals)")
        
        while not stop_event or not stop_event.is_set():
            try:
                # Run scan
                candidates = await self.scan()
                
                # Call callback with results
                if callback:
                    await callback(candidates)
                
                # Wait for next scan
                await asyncio.sleep(scanner_config.interval_minutes * 60)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Scanner error: {e}")
                await asyncio.sleep(60)  # Wait 1 min on error
        
        logger.info("⏰ Scheduled scanner stopped")
    
    def get_scan_stats(self) -> Dict:
        """Get scanner statistics"""
        return {
            'scan_count': self.scan_count,
            'last_scan': self.last_scan.isoformat() if self.last_scan else None,
            'interval_minutes': scanner_config.interval_minutes
        }


class OpportunityFinder:
    """Find and analyze specific opportunities"""
    
    def __init__(self, kalshi_client, polymarket_client=None):
        self.kalshi = kalshi_client
        self.polymarket = polymarket_client
    
    async def find_arbitrage_opportunities(self) -> List[Dict]:
        """Find arbitrage opportunities"""
        from trading.arb_detector import ArbitrageDetector
        
        detector = ArbitrageDetector()
        
        # Get markets
        markets = self.kalshi.get_markets(limit=100)
        
        # Get Polymarket prices
        polymarket_prices = {}
        if self.polymarket:
            polymarket_prices = self.polymarket.get_comparison_data(markets)
        
        # Scan for opportunities
        opportunities = detector.scan_for_arbitrage(markets, polymarket_prices)
        
        return [
            {
                'ticker': opp.ticker,
                'type': opp.arb_type,
                'yes_price': opp.yes_price,
                'no_price': opp.no_price,
                'gap': opp.gap,
                'profit': opp.profit_after_fees,
                'details': opp.details
            }
            for opp in opportunities
        ]
    
    async def analyze_market(self, ticker: str) -> Optional[Dict]:
        """Deep analysis of a specific market"""
        market = self.kalshi.get_market(ticker)
        if not market:
            return None
        
        # Get orderbook
        orderbook = self.kalshi.get_orderbook(ticker)
        
        # Check Polymarket
        poly_data = None
        if self.polymarket:
            poly_market = self.polymarket.find_matching_market(
                market.get('title', ''),
                ticker
            )
            if poly_market:
                poly_prices = self.polymarket.get_prices(poly_market.get('slug', ''))
                poly_data = {
                    'title': poly_market.get('question'),
                    'prices': poly_prices
                }
        
        return {
            'kalshi': market,
            'orderbook': orderbook,
            'polymarket': poly_data,
            'analysis_timestamp': datetime.now().isoformat()
        }
