# Trading Strategy Module

from dataclasses import dataclass
from typing import Optional, Dict
from datetime import datetime

from config import trading_config
from utils import logger, calculate_ev, calculate_position_size
from sentiment.aggregator import AggregatedSentiment


@dataclass
class TradeRecommendation:
    """Complete trade recommendation"""
    ticker: str
    title: str
    action: str  # 'BUY_YES' or 'BUY_NO'
    entry_price: float  # In cents
    target_price: float
    stop_price: float
    contracts: int
    risk_dollars: float
    ev_pct: float
    
    # Analysis data
    base_prob: float
    sentiment_shift: float
    news_edge: float
    fair_prob: float
    
    # Sentiment breakdown
    sentiment: AggregatedSentiment
    
    # Arbitrage info
    arb_gap: float
    
    # Confidence
    confidence: str  # Low, Med, High
    
    @property
    def side(self) -> str:
        return 'YES' if 'YES' in self.action else 'NO'
    
    @property
    def potential_return_pct(self) -> float:
        """Calculate potential return percentage"""
        if self.side == 'YES':
            profit = 100 - self.entry_price
        else:
            profit = self.entry_price
        
        cost = self.entry_price if self.side == 'YES' else 100 - self.entry_price
        return (profit / cost) * 100


class TradingStrategy:
    """EV-based trading strategy"""
    
    def __init__(self):
        self.min_ev = trading_config.min_ev_pct
        self.fee_pct = trading_config.round_trip_fee_pct
    
    def evaluate(self, market: Dict, sentiment: AggregatedSentiment,
                current_balance: float, arb_gap: float = 0) -> Optional[TradeRecommendation]:
        """
        Evaluate a market for trading opportunity
        
        Args:
            market: Market data from Kalshi
            sentiment: Aggregated sentiment analysis
            current_balance: Current account balance
            arb_gap: Arbitrage gap percentage
        """
        ticker = market.get('ticker', 'UNKNOWN')
        title = market.get('title', 'Unknown Market')
        
        # Get current prices
        yes_price = market.get('yes_ask', 50)  # Default to mid if not available
        no_price = market.get('no_ask', 50)
        
        # Market implied probability
        market_prob = yes_price / 100
        
        # Calculate fair probability
        news_edge = 0.01  # Default 1% news edge (could be enhanced with news module)
        fair_prob = market_prob + sentiment.sentiment_shift + news_edge
        fair_prob = max(0.01, min(0.99, fair_prob))  # Clamp to valid range
        
        # Calculate EV for both sides
        ev_yes = calculate_ev(fair_prob, yes_price, self.fee_pct)
        ev_no = calculate_ev(1 - fair_prob, no_price, self.fee_pct)
        
        # Choose better side
        if ev_yes > ev_no and ev_yes > self.min_ev:
            action = 'BUY_YES'
            entry_price = yes_price
            ev = ev_yes
        elif ev_no > self.min_ev:
            action = 'BUY_NO'
            entry_price = no_price
            ev = ev_no
        else:
            logger.debug(f"{ticker}: No trade - EV too low (Yes:{ev_yes:.2f}%, No:{ev_no:.2f}%)")
            return None
        
        # Calculate position size
        risk_dollars = min(
            current_balance * (trading_config.position_size_pct / 100),
            current_balance * (trading_config.max_risk_per_trade_pct / 100)
        )
        
        contracts = calculate_position_size(
            current_balance,
            trading_config.max_risk_per_trade_pct,
            trading_config.position_size_pct,
            risk_dollars
        )
        
        # Calculate exit levels
        if action == 'BUY_YES':
            target = entry_price * (1 + trading_config.take_profit_pct / 100)
            stop = entry_price * (1 - trading_config.stop_loss_pct / 100)
        else:
            target = entry_price * (1 - trading_config.take_profit_pct / 100)
            stop = entry_price * (1 + trading_config.stop_loss_pct / 100)
        
        target = max(1, min(99, target))
        stop = max(1, min(99, stop))
        
        # Determine confidence
        confidence_score = self._calculate_confidence(sentiment, ev, arb_gap)
        
        return TradeRecommendation(
            ticker=ticker,
            title=title,
            action=action,
            entry_price=entry_price,
            target_price=target,
            stop_price=stop,
            contracts=contracts,
            risk_dollars=risk_dollars,
            ev_pct=ev,
            base_prob=market_prob,
            sentiment_shift=sentiment.sentiment_shift,
            news_edge=news_edge,
            fair_prob=fair_prob,
            sentiment=sentiment,
            arb_gap=arb_gap,
            confidence=confidence_score
        )
    
    def _calculate_confidence(self, sentiment: AggregatedSentiment, 
                             ev: float, arb_gap: float) -> str:
        """Calculate trade confidence level"""
        score = 0
        
        # EV contribution
        if ev > 10:
            score += 3
        elif ev > 7:
            score += 2
        else:
            score += 1
        
        # Sentiment confidence
        if sentiment.confidence > 0.7:
            score += 2
        elif sentiment.confidence > 0.4:
            score += 1
        
        # Consensus strength
        if sentiment.consensus_strength == 'strong':
            score += 2
        elif sentiment.consensus_strength == 'moderate':
            score += 1
        
        # Arbitrage boost
        if abs(arb_gap) > 2:
            score += 1
        
        # Penalize contrarian signals slightly
        if sentiment.is_contrarian:
            score -= 1
        
        if score >= 6:
            return "High"
        elif score >= 4:
            return "Med"
        else:
            return "Low"
    
    def format_recommendation(self, rec: TradeRecommendation, 
                             index: int = 1) -> str:
        """Format recommendation in box style"""
        from utils import format_box
        
        width = 62
        
        # Header
        lines = [
            f"TRADE RECOMMENDATION #{index} - {rec.confidence.upper()} CONFIDENCE",
            "",
            f"Market: {rec.title[:50]}{'...' if len(rec.title) > 50 else ''}",
            f"Ticker: {rec.ticker}",
            "",
            "PRICING",
            f"├── Market Yes: {rec.base_prob*100:.0f}¢",
            f"├── Market No:  {(1-rec.base_prob)*100:.0f}¢",
            f"├── Arb Gap:   {rec.arb_gap:+.1f}¢ (exploitable: {'YES' if abs(rec.arb_gap) > 2 else 'NO'})",
            "└── Settlement: [See market details]",
            "",
            "FAIR VALUE CALCULATION",
            f"├── Base Probability: {rec.base_prob*100:.1f}% (market implied)",
            f"├── Sentiment Shift: {rec.sentiment_shift*100:+.1f}% ({rec.sentiment.consensus_strength} consensus)",
            f"├── News Edge: {rec.news_edge*100:+.1f}%",
            f"└── FAIR VALUE: {rec.fair_prob*100:.1f}%",
            "",
            "SENTIMENT BREAKDOWN",
        ]
        
        # Add sentiment breakdown
        for source, result in rec.sentiment.breakdown.items():
            if result:
                pct = result.positive_pct * 100 if result.score > 0 else result.negative_pct * 100
                direction = "positive" if result.score > 0 else "negative"
                star = " ⭐" if source == 'Reddit' else ""
                lines.append(f"├── {source} ({self._get_weight(source)*100:.0f}%): {pct:.0f}% {direction}, score {result.score:+.2f}{star}")
        
        lines.append("")
        lines.append("TRADE DETAILS")
        lines.append(f"├── Action: {rec.action}")
        lines.append(f"├── Entry: {rec.entry_price:.0f}¢")
        lines.append(f"├── Target: {rec.target_price:.0f}¢ ({rec.potential_return_pct:+.0f}%)")
        lines.append(f"├── Stop: {rec.stop_price:.0f}¢ (-{trading_config.stop_loss_pct:.0f}%)")
        lines.append(f"├── Contracts: {rec.contracts}")
        lines.append(f"├── Risk: ${rec.risk_dollars:.2f} ({rec.risk_dollars/current_balance*100:.1f}% of portfolio)" if 'current_balance' in dir() else f"├── Risk: ${rec.risk_dollars:.2f}")
        lines.append(f"└── EV: {rec.ev_pct:+.1f}%")
        
        return format_box(f"TRADE RECOMMENDATION #{index}", lines, width)
    
    def _get_weight(self, source: str) -> float:
        """Get weight for sentiment source"""
        from config import sentiment_weights
        weights = {
            'Twitter': sentiment_weights.twitter,
            'Reddit': sentiment_weights.reddit,
            'Facebook': sentiment_weights.facebook
        }
        return weights.get(source, 0.33)
