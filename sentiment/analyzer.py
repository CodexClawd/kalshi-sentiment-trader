# Sentiment Analyzer Base Class

import asyncio
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional, Dict
from datetime import datetime


@dataclass
class SentimentResult:
    """Result of sentiment analysis"""
    source: str
    query: str
    score: float  # -1.0 to 1.0
    confidence: float  # 0.0 to 1.0
    samples: int
    positive_pct: float
    negative_pct: float
    neutral_pct: float
    raw_posts: List[Dict]
    timestamp: datetime
    
    @property
    def consensus_strength(self) -> str:
        """Determine consensus strength"""
        dominant = max(self.positive_pct, self.negative_pct)
        if dominant >= 0.65:
            return "strong"
        elif dominant >= 0.55:
            return "moderate"
        return "weak"
    
    @property
    def sentiment_shift(self) -> float:
        """
        Calculate probability shift based on consensus
        Strong (>65%): ±4-8%
        Moderate (55-65%): ±2-4%
        """
        consensus = self.consensus_strength
        score_abs = abs(self.score)
        
        if consensus == "strong":
            base_shift = 0.04 + (score_abs * 0.04)  # 4-8%
        elif consensus == "moderate":
            base_shift = 0.02 + (score_abs * 0.02)  # 2-4%
        else:
            base_shift = score_abs * 0.02  # Up to 2%
        
        return base_shift if self.score > 0 else -base_shift


class BaseSentimentAnalyzer(ABC):
    """Base class for sentiment analyzers"""
    
    def __init__(self, source_name: str, enabled: bool = True):
        self.source_name = source_name
        self.enabled = enabled
        self.rate_limit_delay = 1.0  # Seconds between requests
    
    @abstractmethod
    async def fetch_posts(self, query: str, limit: int = 100) -> List[Dict]:
        """Fetch posts from the platform"""
        pass
    
    @abstractmethod
    def analyze_sentiment(self, posts: List[Dict]) -> SentimentResult:
        """Analyze sentiment of posts"""
        pass
    
    async def analyze(self, query: str, limit: int = 100) -> Optional[SentimentResult]:
        """Full analysis pipeline"""
        if not self.enabled:
            return None
        
        try:
            posts = await self.fetch_posts(query, limit)
            if not posts:
                return None
            
            result = self.analyze_sentiment(posts)
            await asyncio.sleep(self.rate_limit_delay)
            return result
            
        except Exception as e:
            print(f"❌ {self.source_name} analysis error: {e}")
            return None
    
    def clean_text(self, text: str) -> str:
        """Clean text for analysis"""
        import re
        text = re.sub(r'http\S+', '', text)  # Remove URLs
        text = re.sub(r'@\w+', '', text)     # Remove mentions
        text = re.sub(r'#\w+', '', text)     # Remove hashtags (keep text)
        text = re.sub(r'\s+', ' ', text)     # Normalize whitespace
        return text.strip()
