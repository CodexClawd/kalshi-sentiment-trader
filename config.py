# Kalshi Trading Bot Configuration

import os
from dataclasses import dataclass
from typing import Optional
from dotenv import load_dotenv

load_dotenv()


@dataclass
class KalshiConfig:
    """Kalshi API configuration"""
    email: str = os.getenv("KALSHI_EMAIL", "")
    password: str = os.getenv("KALSHI_PASSWORD", "")
    demo: bool = os.getenv("KALSHI_DEMO", "true").lower() == "true"
    api_key: Optional[str] = os.getenv("KALSHI_API_KEY")
    
    @property
    def base_url(self) -> str:
        return "https://demo-api.kalshi.co/trade-api/v2" if self.demo else "https://api.kalshi.co/trade-api/v2"


@dataclass
class TwitterConfig:
    """Twitter/X API configuration"""
    bearer_token: str = os.getenv("TWITTER_BEARER_TOKEN", "")
    api_key: str = os.getenv("TWITTER_API_KEY", "")
    api_secret: str = os.getenv("TWITTER_API_SECRET", "")
    access_token: str = os.getenv("TWITTER_ACCESS_TOKEN", "")
    access_secret: str = os.getenv("TWITTER_ACCESS_SECRET", "")
    
    @property
    def enabled(self) -> bool:
        return bool(self.bearer_token or (self.api_key and self.api_secret))


@dataclass
class RedditConfig:
    """Reddit API configuration"""
    client_id: str = os.getenv("REDDIT_CLIENT_ID", "")
    client_secret: str = os.getenv("REDDIT_CLIENT_SECRET", "")
    user_agent: str = os.getenv("REDDIT_USER_AGENT", "KalshiTraderBot/1.0")
    
    @property
    def enabled(self) -> bool:
        return bool(self.client_id and self.client_secret)


@dataclass
class FacebookConfig:
    """Facebook API configuration"""
    app_id: str = os.getenv("FB_APP_ID", "")
    app_secret: str = os.getenv("FB_APP_SECRET", "")
    
    @property
    def enabled(self) -> bool:
        return bool(self.app_id and self.app_secret)


@dataclass
class SentimentWeights:
    """Sentiment platform weights (must sum to 1.0)"""
    twitter: float = 0.35
    reddit: float = 0.40
    facebook: float = 0.25
    
    def validate(self) -> bool:
        total = self.twitter + self.reddit + self.facebook
        return abs(total - 1.0) < 0.001


@dataclass
class TradingConfig:
    """Trading parameters"""
    max_risk_per_trade_pct: float = float(os.getenv("MAX_RISK_PER_TRADE_PCT", "10"))
    max_total_risk_pct: float = float(os.getenv("MAX_TOTAL_RISK_PCT", "50"))
    position_size_pct: float = float(os.getenv("POSITION_SIZE_PCT", "1.5"))
    max_positions: int = int(os.getenv("MAX_POSITIONS", "5"))
    min_ev_pct: float = float(os.getenv("MIN_EV_PCT", "6.0"))
    auto_trade: bool = os.getenv("AUTO_TRADE", "false").lower() == "true"
    scan_interval_minutes: int = int(os.getenv("SCAN_INTERVAL_MINUTES", "10"))
    
    # Fee structure
    round_trip_fee_pct: float = 0.7  # 0.7% round-trip
    
    # Exit thresholds
    take_profit_pct: float = 15.0
    stop_loss_pct: float = 10.0
    
    # Market filters
    min_volume: int = 10000  # $10,000
    min_open_interest: int = 1000  # $1,000
    max_days_to_settlement: int = 7
    priority_days_threshold: int = 3  # Prioritize <72 hours
    
    # Arbitrage settings
    min_arb_gap_pct: float = 2.0  # Exploit gaps >2%


@dataclass
class ScannerConfig:
    """Market scanner configuration"""
    interval_minutes: int = int(os.getenv("SCAN_INTERVAL_MINUTES", "10"))
    min_candidates: int = 5
    max_candidates: int = 10
    
    # Opportunity scoring weights
    volume_weight: float = 0.25
    time_weight: float = 0.30
    sentiment_weight: float = 0.25
    arb_weight: float = 0.20


# Global configuration instances
kalshi_config = KalshiConfig()
twitter_config = TwitterConfig()
reddit_config = RedditConfig()
facebook_config = FacebookConfig()
sentiment_weights = SentimentWeights()
trading_config = TradingConfig()
scanner_config = ScannerConfig()


def validate_config() -> tuple[bool, list[str]]:
    """Validate all configuration settings"""
    errors = []
    
    if not kalshi_config.email or not kalshi_config.password:
        errors.append("KALSHI_EMAIL and KALSHI_PASSWORD required")
    
    if not sentiment_weights.validate():
        errors.append(f"Sentiment weights must sum to 1.0, got {sentiment_weights}")
    
    if trading_config.max_risk_per_trade_pct > 100 or trading_config.max_risk_per_trade_pct <= 0:
        errors.append("MAX_RISK_PER_TRADE_PCT must be between 0 and 100")
    
    if trading_config.min_ev_pct < 0:
        errors.append("MIN_EV_PCT must be non-negative")
    
    if kalshi_config.demo:
        print("⚠️  DEMO MODE ENABLED - No real trades will be executed")
    
    return len(errors) == 0, errors
