# Arbitrage Detection Module

from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from utils import logger
from config import trading_config


@dataclass
class ArbitrageOpportunity:
    """Arbitrage opportunity details"""
    ticker: str
    arb_type: str  # 'internal', 'cross_platform'
    yes_price: float
    no_price: float
    gap: float  # Deviation from 100%
    profit_after_fees: float
    is_profitable: bool
    details: str


class ArbitrageDetector:
    """
    Detects arbitrage opportunities:
    1. Internal: Yes + No != 100%
    2. Cross-platform: Price differences between Kalshi and Polymarket
    """
    
    def __init__(self):
        self.fee_pct = trading_config.round_trip_fee_pct
        self.min_gap_pct = trading_config.min_arb_gap_pct
    
    def check_internal_arbitrage(self, market: Dict) -> Optional[ArbitrageOpportunity]:
        """
        Check for internal arbitrage (Yes + No != 100%)
        
        A profitable arbitrage exists when:
        - Buy Yes at ask + Buy No at ask < 100 - fees
        """
        ticker = market.get('ticker', 'UNKNOWN')
        
        yes_ask = market.get('yes_ask', 0)
        yes_bid = market.get('yes_bid', 0)
        no_ask = market.get('no_ask', 0)
        no_bid = market.get('no_bid', 0)
        
        # If we don't have both sides, can't check
        if not (yes_ask and no_ask):
            return None
        
        # Calculate sum
        total = yes_ask + no_ask
        gap = 100 - total  # Positive means underpriced, negative means overpriced
        
        # Calculate profit after fees (buying both sides costs total + fees)
        # If gap > fees, there's profit
        profit = gap - self.fee_pct
        
        is_profitable = profit > 0 and abs(gap) >= self.min_gap_pct
        
        if abs(gap) > 1:  # Log any significant gap
            logger.arbitrage(ticker, yes_ask, no_ask, gap)
        
        return ArbitrageOpportunity(
            ticker=ticker,
            arb_type='internal',
            yes_price=yes_ask,
            no_price=no_ask,
            gap=gap,
            profit_after_fees=profit,
            is_profitable=is_profitable,
            details=f"Sum={total:.0f}¢, Gap={gap:+.1f}¢, Profit={profit:+.2f}%"
        )
    
    def check_cross_platform_arbitrage(self, kalshi_market: Dict, 
                                       polymarket_price: Optional[Dict]) -> Optional[ArbitrageOpportunity]:
        """
        Check for arbitrage between Kalshi and Polymarket
        
        Args:
            kalshi_market: Kalshi market data
            polymarket_price: Polymarket price data {'yes': price, 'no': price}
        """
        if not polymarket_price:
            return None
        
        ticker = kalshi_market.get('ticker', 'UNKNOWN')
        
        kalshi_yes = kalshi_market.get('yes_ask', 0)
        kalshi_no = kalshi_market.get('no_ask', 0)
        
        poly_yes = polymarket_price.get('yes', 0)
        poly_no = polymarket_price.get('no', 0)
        
        if not (kalshi_yes and poly_yes):
            return None
        
        # Calculate price differences
        yes_diff = abs(kalshi_yes - poly_yes * 100)  # Polymarket in dollars
        
        # Check if difference exceeds fees + minimum profit
        threshold = self.fee_pct + self.min_gap_pct
        
        if yes_diff > threshold:
            # Determine which platform is cheaper for YES
            if kalshi_yes < poly_yes * 100:
                buy_on = "Kalshi"
                sell_on = "Polymarket"
                buy_price = kalshi_yes
                sell_price = poly_yes * 100
            else:
                buy_on = "Polymarket"
                sell_on = "Kalshi"
                buy_price = poly_yes * 100
                sell_price = kalshi_yes
            
            profit = yes_diff - self.fee_pct
            
            logger.info(f"🔄 Cross-platform arb: {ticker} - Buy on {buy_on} at {buy_price:.0f}¢, Sell on {sell_on} at {sell_price:.0f}¢")
            
            return ArbitrageOpportunity(
                ticker=ticker,
                arb_type='cross_platform',
                yes_price=kalshi_yes,
                no_price=kalshi_no,
                gap=yes_diff,
                profit_after_fees=profit,
                is_profitable=profit > 0,
                details=f"Buy on {buy_on}, Sell on {sell_on}, Diff={yes_diff:.1f}¢"
            )
        
        return None
    
    def scan_for_arbitrage(self, markets: List[Dict], 
                          polymarket_prices: Optional[Dict] = None) -> List[ArbitrageOpportunity]:
        """
        Scan multiple markets for arbitrage opportunities
        
        Args:
            markets: List of Kalshi market data
            polymarket_prices: Dict mapping market identifiers to Polymarket prices
        
        Returns:
            List of arbitrage opportunities
        """
        opportunities = []
        
        for market in markets:
            # Check internal arbitrage
            internal = self.check_internal_arbitrage(market)
            if internal and internal.is_profitable:
                opportunities.append(internal)
            
            # Check cross-platform
            ticker = market.get('ticker', '')
            if polymarket_prices and ticker in polymarket_prices:
                cross = self.check_cross_platform_arbitrage(
                    market, 
                    polymarket_prices[ticker]
                )
                if cross and cross.is_profitable:
                    opportunities.append(cross)
        
        if opportunities:
            logger.info(f"💰 Found {len(opportunities)} arbitrage opportunities")
        
        return opportunities
    
    def execute_arbitrage(self, opportunity: ArbitrageOpportunity, 
                         kalshi_client, polymarket_client=None) -> bool:
        """
        Execute arbitrage trade (if supported by clients)
        
        Note: This is a placeholder - actual implementation would require
        order placement logic in the respective clients
        """
        logger.info(f"🔔 Arbitrage opportunity in {opportunity.ticker}: {opportunity.details}")
        
        if opportunity.arb_type == 'internal':
            logger.info(f"   Strategy: Buy both Yes ({opportunity.yes_price:.0f}¢) and No ({opportunity.no_price:.0f}¢)")
        else:
            logger.info(f"   Strategy: {opportunity.details}")
        
        return True  # Placeholder
