# Helper Utilities

import re
import math
from datetime import datetime, timedelta
from typing import Optional, Tuple
from dateutil import parser as date_parser


def cents_to_dollars(cents: int) -> float:
    """Convert cents to dollars"""
    return cents / 100.0


def dollars_to_cents(dollars: float) -> int:
    """Convert dollars to cents"""
    return int(dollars * 100)


def market_prob_to_cents(prob: float) -> int:
    """Convert probability (0-1) to market price in cents"""
    return int(prob * 100)


def cents_to_prob(cents: int) -> float:
    """Convert market price in cents to probability"""
    return cents / 100.0


def calculate_ev(fair_prob: float, market_price: float, fee_pct: float = 0.7) -> float:
    """
    Calculate Expected Value of a trade
    
    EV = (fair_prob * payout) - ((1 - fair_prob) * cost) - fees
    
    For a binary market:
    - If buying YES at price P: payout = 100-P, cost = P
    - If buying NO at price P: payout = P, cost = 100-P
    """
    payout = 100 - market_price
    cost = market_price
    
    expected_win = fair_prob * payout
    expected_loss = (1 - fair_prob) * cost
    fees = (cost + payout) * (fee_pct / 100) / 2  # Approximate fees
    
    ev = expected_win - expected_loss - fees
    return ev


def calculate_kelly_criterion(edge: float, odds: float) -> float:
    """
    Calculate Kelly Criterion position size
    f* = (bp - q) / b
    where b = odds-1, p = win prob, q = lose prob
    """
    if odds <= 1 or edge <= 0:
        return 0.0
    
    b = odds - 1
    p = 0.5 + (edge / 200)  # Rough conversion from edge to probability
    q = 1 - p
    
    kelly = (b * p - q) / b
    return max(0, min(kelly, 0.1))  # Cap at 10%


def parse_settlement_date(date_str: str) -> Optional[datetime]:
    """Parse settlement date string to datetime"""
    try:
        return date_parser.parse(date_str)
    except (ValueError, TypeError):
        return None


def days_to_settlement(date_str: str) -> Optional[int]:
    """Calculate days until settlement"""
    settlement = parse_settlement_date(date_str)
    if not settlement:
        return None
    
    now = datetime.now()
    delta = settlement - now
    return max(0, delta.days)


def format_currency(cents: int) -> str:
    """Format cents as currency string"""
    return f"${cents / 100:.2f}"


def format_probability(prob: float) -> str:
    """Format probability as percentage"""
    return f"{prob * 100:.1f}%"


def sanitize_ticker(ticker: str) -> str:
    """Sanitize ticker for safe use in queries"""
    return re.sub(r'[^a-zA-Z0-9\-]', '', ticker)


def extract_keywords(title: str, max_words: int = 5) -> str:
    """Extract key terms from market title for search queries"""
    # Common stop words
    stop_words = {'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
                  'of', 'with', 'by', 'will', 'be', 'is', 'are', 'this', 'that'}
    
    words = title.lower().split()
    keywords = [w for w in words if w not in stop_words and len(w) > 2]
    
    return ' '.join(keywords[:max_words])


def is_niche_topic(title: str) -> Tuple[bool, str]:
    """
    Detect if topic is in Reddit-favorable niche
    Returns (is_niche, niche_type)
    """
    title_lower = title.lower()
    
    niches = {
        'finance': ['cpi', 'inflation', 'fed', 'interest rate', 'stock', 'market', 'economy',
                   'recession', 'gdp', 'unemployment', 'nasdaq', 'sp500', 'crypto'],
        'politics': ['election', 'biden', 'trump', 'congress', 'senate', 'house', 'vote',
                    'poll', 'debate', 'nomination', 'primary', 'campaign'],
        'sports': ['super bowl', 'world cup', 'nba', 'nfl', 'mlb', 'nhl', 'playoff',
                  'championship', 'finals', 'game', 'match', 'team'],
        'tech': ['apple', 'google', 'amazon', 'tesla', 'ai', 'chatgpt', 'iphone',
                'twitter', 'meta', 'microsoft', 'tech']
    }
    
    for niche, keywords in niches.items():
        if any(kw in title_lower for kw in keywords):
            return True, niche
    
    return False, 'general'


def calculate_position_size(balance: float, risk_pct: float, 
                           position_size_pct: float, max_risk: float) -> int:
    """
    Calculate number of contracts to trade
    
    Args:
        balance: Account balance in dollars
        risk_pct: Risk per trade percentage
        position_size_pct: Position size percentage
        max_risk: Maximum risk amount in dollars
    
    Returns:
        Number of contracts
    """
    position_dollars = balance * (position_size_pct / 100)
    risk_dollars = balance * (risk_pct / 100)
    
    # Use the smaller of position size or max risk
    trade_value = min(position_dollars, risk_dollars, max_risk)
    
    # Convert to contracts (assuming ~$1 per contract)
    contracts = int(trade_value)
    
    return max(1, contracts)  # At least 1 contract


def round_to_tick(price: float, tick_size: int = 1) -> int:
    """Round price to nearest tick size (in cents)"""
    return round(price / tick_size) * tick_size


def format_box(title: str, lines: list, width: int = 62) -> str:
    """Format text in a box"""
    top = f"╔{'═' * width}╗"
    bottom = f"╚{'═' * width}╝"
    
    content = []
    for line in lines:
        padding = width - len(line)
        content.append(f"║ {line}{' ' * padding}║")
    
    return '\n'.join([top] + content + [bottom])


def truncate_string(s: str, max_len: int = 50) -> str:
    """Truncate string with ellipsis"""
    if len(s) <= max_len:
        return s
    return s[:max_len-3] + "..."


def safe_divide(numerator: float, denominator: float, default: float = 0.0) -> float:
    """Safe division with default value"""
    if denominator == 0:
        return default
    return numerator / denominator
