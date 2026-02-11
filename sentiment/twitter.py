# Twitter/X Sentiment Analyzer

import asyncio
from typing import List, Dict, Optional
from datetime import datetime
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

try:
    import tweepy
    TWEEPY_AVAILABLE = True
except ImportError:
    TWEEPY_AVAILABLE = False

from .analyzer import BaseSentimentAnalyzer, SentimentResult
from config import twitter_config
from utils import logger


class TwitterAnalyzer(BaseSentimentAnalyzer):
    """Twitter/X sentiment analyzer with engagement filters"""
    
    def __init__(self):
        super().__init__("Twitter", twitter_config.enabled)
        self.analyzer = SentimentIntensityAnalyzer()
        self.client = None
        
        if TWEEPY_AVAILABLE and self.enabled:
            self._init_client()
    
    def _init_client(self):
        """Initialize Twitter API client"""
        try:
            if twitter_config.bearer_token:
                self.client = tweepy.Client(
                    bearer_token=twitter_config.bearer_token,
                    wait_on_rate_limit=True
                )
            elif twitter_config.api_key and twitter_config.api_secret:
                auth = tweepy.OAuthHandler(
                    twitter_config.api_key,
                    twitter_config.api_secret
                )
                auth.set_access_token(
                    twitter_config.access_token,
                    twitter_config.access_secret
                )
                self.client = tweepy.API(auth)
            
            logger.info("✅ Twitter client initialized")
            
        except Exception as e:
            logger.error(f"Failed to init Twitter client: {e}")
            self.enabled = False
    
    async def fetch_posts(self, query: str, limit: int = 100) -> List[Dict]:
        """Fetch tweets with engagement filters"""
        if not self.client:
            return []
        
        try:
            # Search recent tweets
            tweets = tweepy.Paginator(
                self.client.search_recent_tweets,
                query=query,
                tweet_fields=['public_metrics', 'created_at', 'lang'],
                max_results=min(limit, 100)
            ).flatten(limit=limit)
            
            posts = []
            for tweet in tweets:
                metrics = tweet.public_metrics or {}
                
                # Filter: minimum engagement threshold
                engagement = metrics.get('like_count', 0) + metrics.get('retweet_count', 0)
                min_engagement = 2  # Minimum likes + retweets
                
                if engagement >= min_engagement or metrics.get('impression_count', 0) > 100:
                    posts.append({
                        'text': tweet.text,
                        'likes': metrics.get('like_count', 0),
                        'retweets': metrics.get('retweet_count', 0),
                        'timestamp': tweet.created_at,
                        'lang': tweet.lang
                    })
            
            return posts
            
        except Exception as e:
            logger.error(f"Twitter fetch error: {e}")
            return []
    
    def analyze_sentiment(self, posts: List[Dict]) -> SentimentResult:
        """Analyze sentiment with engagement weighting"""
        scores = []
        pos_count = neg_count = neu_count = 0
        
        for post in posts:
            text = self.clean_text(post['text'])
            if not text:
                continue
            
            # VADER sentiment
            vs = self.analyzer.polarity_scores(text)
            compound = vs['compound']
            
            # Weight by engagement (log scale to prevent dominance)
            engagement = post.get('likes', 0) + post.get('retweets', 0) * 2
            weight = 1 + (0.5 * min(math.log1p(engagement), 3)) if engagement > 0 else 1
            
            weighted_score = compound * weight
            scores.append(weighted_score)
            
            if compound >= 0.05:
                pos_count += 1
            elif compound <= -0.05:
                neg_count += 1
            else:
                neu_count += 1
        
        if not scores:
            return SentimentResult(
                source=self.source_name,
                query="",
                score=0,
                confidence=0,
                samples=0,
                positive_pct=0,
                negative_pct=0,
                neutral_pct=0,
                raw_posts=[],
                timestamp=datetime.now()
            )
        
        total = pos_count + neg_count + neu_count
        
        # Calculate weighted average
        avg_score = sum(scores) / len(scores)
        
        # Normalize to -1 to 1
        normalized_score = max(-1, min(1, avg_score))
        
        # Confidence based on sample size and variance
        variance = sum((s - avg_score) ** 2 for s in scores) / len(scores) if len(scores) > 1 else 0
        confidence = min(1.0, (len(scores) / 50) * (1 - variance))
        
        return SentimentResult(
            source=self.source_name,
            query="",
            score=normalized_score,
            confidence=confidence,
            samples=len(posts),
            positive_pct=pos_count / total if total > 0 else 0,
            negative_pct=neg_count / total if total > 0 else 0,
            neutral_pct=neu_count / total if total > 0 else 0,
            raw_posts=posts[:10],  # Keep sample
            timestamp=datetime.now()
        )


# Import math for log
import math
