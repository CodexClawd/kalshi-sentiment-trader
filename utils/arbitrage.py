# Arbitrage Utility Functions

from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from utils import logger
from config import trading_config


@dataclass
class InternalArbResult:
    """Result of internal arbitrage check"""
    ticker: str
    yes_ask: float
    no_ask: float
    total: float
    gap: float  # 100 - total
    is_profitable: bool
    profit_after_fees: float


@dataclass
class CrossPlatformResult:
    """Result of cross-platform arbitrage check"""
    ticker: str
    kalshi_yes: float
    polymarket_yes: float
    price_diff: float
    is_profitable: bool
    profit_after_fees: float
    buy_platform: str  # 'kalshi' or 'polymarket'


def calculate_internal_arbitrage(yes_ask: float, no_ask: float, 
                                 fee_pct: float = None) -> InternalArbResult:
    """
    Calculate internal arbitrage opportunity
    
    When Yes_ask + No_ask < 100 - fees, you can buy both and profit
    """
    if fee_pct is None:
        fee_pct = trading_config.round_trip_fee_pct
    
    total = yes_ask + no_ask
    gap = 100 - total
    
    # Profit exists when gap > fees
    profit = gap - fee_pct
    is_profitable = profit > trading_config.min_arb_gap_pct
    
    return InternalArbResult(
        ticker="",
        yes_ask=yes_ask,
        no_ask=no_ask,
        total=total,
        gap=gap,
        is_profitable=is_profitable,
        profit_after_fees=profit
    )


def calculate_cross_platform_arbitrage(kalshi_yes: float, 
                                       polymarket_yes: float,
                                       fee_pct: float = None) -> CrossPlatformResult:
    """
    Calculate cross-platform arbitrage
    
    Buy on cheaper platform, sell on more expensive
    """
    if fee_pct is None:
        fee_pct = trading_config.round_trip_fee_pct
    
    # Convert Polymarket to cents if in dollars
    if polymarket_yes <= 1:
        polymarket_yes *= 100
    
    price_diff = abs(kalshi_yes - polymarket_yes)
    
    # Determine cheaper platform
    if kalshi_yes < polymarket_yes:
        buy_platform = 'kalshi'
    else:
        buy_platform = 'polymarket'
    
    profit = price_diff - fee_pct
    is_profitable = profit > trading_config.min_arb_gap_pct
    
    return CrossPlatformResult(
        ticker="",
        kalshi_yes=kalshi_yes,
        polymarket_yes=polymarket_yes,
        price_diff=price_diff,
        is_profitable=is_profitable,
        profit_after_fees=profit,
        buy_platform=buy_platform
    )


def find_best_arbitrage(market_data: Dict, 
                       polymarket_data: Optional[Dict] = None) -> Optional[Dict]:
    """
    Find the best arbitrage opportunity for a market
    
    Args:
        market_data: Kalshi market data
        polymarket_data: Optional Polymarket data for cross-platform
    
    Returns:
        Dict with arbitrage details or None
    """
    ticker = market_data.get('ticker', 'UNKNOWN')
    
    # Check internal arbitrage
    yes_ask = market_data.get('yes_ask', 0)
    no_ask = market_data.get('no_ask', 0)
    
    internal = calculate_internal_arbitrage(yes_ask, no_ask)
    internal.ticker = ticker
    
    best_arb = None
    best_profit = 0
    
    if internal.is_profitable:
        best_arb = {
            'type': 'internal',
            'ticker': ticker,
            'profit': internal.profit_after_fees,
            'details': f"Buy YES at {yes_ask}¢ and NO at {no_ask}¢",
            'gap': internal.gap
        }
        best_profit = internal.profit_after_fees
    
    # Check cross-platform
    if polymarket_data:
        poly_yes = polymarket_data.get('yes', 0)
        if poly_yes > 0:
            cross = calculate_cross_platform_arbitrage(yes_ask, poly_yes)
            cross.ticker = ticker
            
            if cross.is_profitable and cross.profit_after_fees > best_profit:
                best_arb = {
                    'type': 'cross_platform',
                    'ticker': ticker,
                    'profit': cross.profit_after_fees,
                    'details': f"Buy YES on {cross.buy_platform} (diff: {cross.price_diff:.1f}¢)",
                    'gap': cross.price_diff,
                    'buy_platform': cross.buy_platform
                }
                best_profit = cross.profit_after_fees
    
    return best_arb


def estimate_execution_cost(contracts: int, price: float) -> Dict:
    """
    Estimate total execution cost including fees
    
    Returns:
        Dict with cost breakdown
    """
    notional = contracts * (price / 100)  # In dollars
    fee_rate = trading_config.round_trip_fee_pct / 100
    fees = notional * fee_rate
    
    return {
        'notional': notional,
        'fees': fees,
        'total_cost': notional + fees,
        'max_profit': contracts * ((100 - price) / 100) - fees,
        'max_loss': notional
    }
