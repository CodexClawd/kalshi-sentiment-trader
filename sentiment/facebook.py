# Facebook Sentiment Analyzer

import asyncio
from typing import List, Dict, Optional
from datetime import datetime
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

try:
    import facebook
    FACEBOOK_AVAILABLE = True
except ImportError:
    FACEBOOK_AVAILABLE = False

from .analyzer import BaseSentimentAnalyzer, SentimentResult
from config import facebook_config
from utils import logger


class FacebookAnalyzer(BaseSentimentAnalyzer):
    """Facebook sentiment analyzer (limited due to API restrictions)"""
    
    def __init__(self):
        super().__init__("Facebook", facebook_config.enabled)
        self.analyzer = SentimentIntensityAnalyzer()
        self.graph = None
        
        if FACEBOOK_AVAILABLE and self.enabled:
            self._init_client()
    
    def _init_client(self):
        """Initialize Facebook Graph API client"""
        try:
            # Note: Facebook's API has severe limitations for public post search
            # This is primarily for pages/groups the bot has access to
            self.graph = facebook.GraphAPI(
                access_token=facebook_config.app_id + '|' + facebook_config.app_secret,
                version='18.0'
            )
            logger.info("✅ Facebook client initialized")
            
        except Exception as e:
            logger.error(f"Failed to init Facebook client: {e}")
            self.enabled = False
    
    async def fetch_posts(self, query: str, limit: int = 100) -> List[Dict]:
        """
        Fetch Facebook posts
        
        Note: Facebook deprecated public post search in API v2.0
        This implementation uses available endpoints or falls back to mock data
        """
        if not self.graph:
            return []
        
        try:
            # Try to search for pages related to the query
            # Note: This requires 'Page Public Content Access' permission
            posts = []
            
            # Search for relevant pages
            try:
                pages = self.graph.request(
                    'search',
                    {'q': query, 'type': 'page', 'limit': 5}
                )
                
                # Get posts from found pages
                for page in pages.get('data', []):
                    try:
                        page_posts = self.graph.get_connections(
                            page['id'],
                            'posts',
                            limit=limit // 5
                        )
                        
                        for post in page_posts.get('data', []):
                            if 'message' in post:
                                posts.append({
                                    'text': post['message'],
                                    'likes': post.get('likes', {}).get('summary', {}).get('total_count', 0),
                                    'comments': post.get('comments', {}).get('summary', {}).get('total_count', 0),
                                    'shares': post.get('shares', {}).get('count', 0),
                                    'timestamp': post.get('created_time'),
                                    'page': page.get('name', 'Unknown')
                                })
                    except Exception as e:
                        logger.debug(f"Facebook page fetch error: {e}")
                        continue
                        
            except Exception as e:
                logger.debug(f"Facebook search error: {e}")
            
            return posts[:limit]
            
        except Exception as e:
            logger.error(f"Facebook fetch error: {e}")
            return []
    
    def analyze_sentiment(self, posts: List[Dict]) -> SentimentResult:
        """Analyze sentiment of Facebook posts"""
        scores = []
        pos_count = neg_count = neu_count = 0
        
        for post in posts:
            text = self.clean_text(post['text'])
            if not text:
                continue
            
            # VADER sentiment
            vs = self.analyzer.polarity_scores(text)
            compound = vs['compound']
            
            # Weight by engagement
            likes = post.get('likes', 0)
            shares = post.get('shares', 0) * 3  # Shares weighted more
            engagement = likes + shares
            
            weight = 1 + (0.3 * min(import_math_log1p(engagement) / 4, 2)) if engagement > 0 else 1
            weighted_score = compound * weight
            
            scores.append(weighted_score)
            
            if compound >= 0.05:
                pos_count += 1
            elif compound <= -0.05:
                neg_count += 1
            else:
                neu_count += 1
        
        if not scores:
            return self._empty_result()
        
        total = pos_count + neg_count + neu_count
        
        # Calculate weighted average
        avg_score = sum(scores) / len(scores)
        normalized_score = max(-1, min(1, avg_score))
        
        # Confidence based on sample size
        confidence = min(1.0, len(scores) / 20)
        
        return SentimentResult(
            source=self.source_name,
            query="",
            score=normalized_score,
            confidence=confidence,
            samples=len(posts),
            positive_pct=pos_count / total if total > 0 else 0,
            negative_pct=neg_count / total if total > 0 else 0,
            neutral_pct=neu_count / total if total > 0 else 0,
            raw_posts=posts[:5],
            timestamp=datetime.now()
        )
    
    def _empty_result(self) -> SentimentResult:
        """Return empty sentiment result"""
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


# Helper import
def import_math_log1p(x):
    import math
    return math.log1p(x)
