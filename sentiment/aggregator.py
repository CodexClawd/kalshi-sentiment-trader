# Weighted Sentiment Aggregator

import asyncio
from typing import List, Optional, Dict
from dataclasses import dataclass
from datetime import datetime

from .analyzer import SentimentResult
from .twitter import TwitterAnalyzer
from .reddit import RedditAnalyzer
from .facebook import FacebookAnalyzer
from config import sentiment_weights
from utils import logger


@dataclass
class AggregatedSentiment:
    """Aggregated sentiment from all platforms"""
    overall_score: float  # -1.0 to 1.0
    confidence: float  # 0.0 to 1.0
    sentiment_shift: float  # Probability shift
    consensus_strength: str
    is_contrarian: bool
    breakdown: Dict[str, SentimentResult]
    total_samples: int
    query: str
    timestamp: datetime
    
    def to_dict(self) -> dict:
        return {
            'overall_score': self.overall_score,
            'confidence': self.confidence,
            'sentiment_shift': self.sentiment_shift,
            'consensus_strength': self.consensus_strength,
            'is_contrarian': self.is_contrarian,
            'total_samples': self.total_samples,
            'breakdown': {k: {
                'score': v.score if v else 0,
                'samples': v.samples if v else 0,
                'positive_pct': v.positive_pct if v else 0,
                'negative_pct': v.negative_pct if v else 0,
            } for k, v in self.breakdown.items()}
        }


class SentimentAggregator:
    """
    Aggregates sentiment from multiple platforms with weighted averaging
    Twitter: 35%, Reddit: 40%, Facebook: 25%
    """
    
    def __init__(self):
        self.twitter = TwitterAnalyzer()
        self.reddit = RedditAnalyzer()
        self.facebook = FacebookAnalyzer()
        
        self.weights = {
            'Twitter': sentiment_weights.twitter,
            'Reddit': sentiment_weights.reddit,
            'Facebook': sentiment_weights.facebook
        }
    
    async def analyze(self, query: str, market_prob: float = 0.5) -> AggregatedSentiment:
        """
        Run sentiment analysis on all enabled platforms
        
        Args:
            query: Search query/topic
            market_prob: Current market implied probability (for contrarian detection)
        """
        logger.info(f"🔍 Analyzing sentiment for: '{query}'")
        
        # Run all analyses concurrently
        tasks = [
            self.twitter.analyze(query, limit=100),
            self.reddit.analyze(query, limit=100),
            self.facebook.analyze(query, limit=50)
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Filter out exceptions and None results
        valid_results = {}
        for i, (source, result) in enumerate(zip(['Twitter', 'Reddit', 'Facebook'], results)):
            if isinstance(result, Exception):
                logger.warning(f"❌ {source} analysis failed: {result}")
            elif result is not None:
                valid_results[source] = result
                logger.sentiment(source, query, result.score, result.samples)
        
        # Calculate weighted aggregate
        return self._aggregate(valid_results, query, market_prob)
    
    def _aggregate(self, results: Dict[str, SentimentResult], 
                   query: str, market_prob: float) -> AggregatedSentiment:
        """Aggregate results with weighting"""
        
        if not results:
            return AggregatedSentiment(
                overall_score=0,
                confidence=0,
                sentiment_shift=0,
                consensus_strength="none",
                is_contrarian=False,
                breakdown={},
                total_samples=0,
                query=query,
                timestamp=datetime.now()
            )
        
        # Calculate weighted score
        weighted_sum = 0
        total_weight = 0
        total_samples = 0
        
        for source, result in results.items():
            weight = self.weights.get(source, 0.33)
            weighted_sum += result.score * weight * result.confidence
            total_weight += weight * result.confidence
            total_samples += result.samples
        
        overall_score = weighted_sum / total_weight if total_weight > 0 else 0
        overall_score = max(-1, min(1, overall_score))
        
        # Calculate confidence
        avg_confidence = sum(r.confidence for r in results.values()) / len(results)
        confidence = avg_confidence * min(1.0, len(results) / 3)
        
        # Determine consensus strength
        consensus_scores = [r.consensus_strength for r in results.values()]
        if 'strong' in consensus_scores:
            consensus_strength = 'strong'
        elif 'moderate' in consensus_scores:
            consensus_strength = 'moderate'
        else:
            consensus_strength = 'weak'
        
        # Calculate sentiment shift
        sentiment_shift = self._calculate_shift(results, overall_score, consensus_strength)
        
        # Detect contrarian signal
        market_bias = (market_prob - 0.5) * 2  # Convert to -1 to 1 scale
        is_contrarian = abs(overall_score - market_bias) > 0.30  # 15% difference
        
        if is_contrarian:
            logger.warning(f"⚠️ Contrarian signal detected! Market: {market_prob:.2f}, Sentiment: {overall_score:.2f}")
        
        return AggregatedSentiment(
            overall_score=overall_score,
            confidence=confidence,
            sentiment_shift=sentiment_shift,
            consensus_strength=consensus_strength,
            is_contrarian=is_contrarian,
            breakdown=results,
            total_samples=total_samples,
            query=query,
            timestamp=datetime.now()
        )
    
    def _calculate_shift(self, results: Dict[str, SentimentResult], 
                        overall_score: float, consensus: str) -> float:
        """
        Calculate probability shift based on sentiment
        
        Strong consensus (>65%): ±4-8%
        Moderate signal (55-65%): ±2-4%
        Weak signal: up to ±2%
        """
        score_abs = abs(overall_score)
        sign = 1 if overall_score > 0 else -1
        
        # Calculate weighted consensus
        weighted_consensus = 0
        for source, result in results.items():
            weight = self.weights.get(source, 0.33)
            dominant = max(result.positive_pct, result.negative_pct)
            weighted_consensus += dominant * weight
        
        if weighted_consensus >= 0.65 or consensus == 'strong':
            # Strong consensus: 4-8% shift
            base_shift = 0.04 + (score_abs * 0.04)
        elif weighted_consensus >= 0.55 or consensus == 'moderate':
            # Moderate: 2-4% shift
            base_shift = 0.02 + (score_abs * 0.02)
        else:
            # Weak: up to 2% shift
            base_shift = score_abs * 0.02
        
        return base_shift * sign


# Convenience function for quick analysis
async def get_sentiment(query: str, market_prob: float = 0.5) -> AggregatedSentiment:
    """Quick sentiment analysis"""
    aggregator = SentimentAggregator()
    return await aggregator.analyze(query, market_prob)
