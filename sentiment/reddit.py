# Reddit Sentiment Analyzer

import asyncio
from typing import List, Dict, Optional, Tuple
from datetime import datetime
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

try:
    import praw
    PRAW_AVAILABLE = True
except ImportError:
    PRAW_AVAILABLE = False

from .analyzer import BaseSentimentAnalyzer, SentimentResult
from config import reddit_config
from utils import logger, is_niche_topic


class RedditAnalyzer(BaseSentimentAnalyzer):
    """Reddit sentiment analyzer with niche detection"""
    
    # Subreddits by niche for targeted searches
    NICHE_SUBREDDITS = {
        'finance': ['wallstreetbets', 'investing', 'stocks', 'finance', 'economy', 
                   'personalfinance', 'stockmarket', 'options'],
        'politics': ['politics', 'PoliticalDiscussion', 'news', 'worldnews',
                    'conservative', 'liberal', 'moderatepolitics'],
        'sports': ['sports', 'nfl', 'nba', 'soccer', 'baseball', 'hockey',
                  'sportsbetting', 'Gambling'],
        'tech': ['technology', 'apple', 'google', 'teslamotors', 'artificial',
                'OpenAI', 'ChatGPT', 'SiliconValley']
    }
    
    def __init__(self):
        super().__init__("Reddit", reddit_config.enabled)
        self.analyzer = SentimentIntensityAnalyzer()
        self.reddit = None
        
        if PRAW_AVAILABLE and self.enabled:
            self._init_client()
    
    def _init_client(self):
        """Initialize Reddit API client"""
        try:
            self.reddit = praw.Reddit(
                client_id=reddit_config.client_id,
                client_secret=reddit_config.client_secret,
                user_agent=reddit_config.user_agent
            )
            logger.info("✅ Reddit client initialized")
            
        except Exception as e:
            logger.error(f"Failed to init Reddit client: {e}")
            self.enabled = False
    
    def get_target_subreddits(self, query: str) -> List[str]:
        """Get relevant subreddits based on topic"""
        is_niche, niche_type = is_niche_topic(query)
        
        if is_niche and niche_type in self.NICHE_SUBREDDITS:
            return self.NICHE_SUBREDDITS[niche_type]
        
        # Default subreddits for general topics
        return ['news', 'worldnews', 'OutOfTheLoop', 'explainlikeimfive']
    
    async def fetch_posts(self, query: str, limit: int = 100) -> List[Dict]:
        """Fetch Reddit posts with niche targeting"""
        if not self.reddit:
            return []
        
        try:
            posts = []
            subreddits = self.get_target_subreddits(query)
            per_sub_limit = max(10, limit // len(subreddits))
            
            # Search in target subreddits
            for subreddit_name in subreddits[:4]:  # Limit to 4 subs
                try:
                    subreddit = self.reddit.subreddit(subreddit_name)
                    
                    # Search submissions
                    for submission in subreddit.search(query, limit=per_sub_limit, sort='relevance'):
                        # Combine title and body for analysis
                        text = f"{submission.title} {submission.selftext}"
                        
                        posts.append({
                            'text': text,
                            'title': submission.title,
                            'score': submission.score,
                            'comments': submission.num_comments,
                            'subreddit': subreddit_name,
                            'upvote_ratio': submission.upvote_ratio,
                            'timestamp': datetime.fromtimestamp(submission.created_utc)
                        })
                        
                except Exception as e:
                    logger.debug(f"Reddit search error in r/{subreddit_name}: {e}")
                    continue
            
            # Also do a general search
            try:
                for submission in self.reddit.subreddit('all').search(query, limit=per_sub_limit):
                    text = f"{submission.title} {submission.selftext}"
                    
                    # Avoid duplicates
                    if not any(p['title'] == submission.title for p in posts):
                        posts.append({
                            'text': text,
                            'title': submission.title,
                            'score': submission.score,
                            'comments': submission.num_comments,
                            'subreddit': str(submission.subreddit),
                            'upvote_ratio': submission.upvote_ratio,
                            'timestamp': datetime.fromtimestamp(submission.created_utc)
                        })
            except Exception as e:
                logger.debug(f"Reddit general search error: {e}")
            
            return posts[:limit]
            
        except Exception as e:
            logger.error(f"Reddit fetch error: {e}")
            return []
    
    def analyze_sentiment(self, posts: List[Dict]) -> SentimentResult:
        """Analyze sentiment with Reddit-specific weighting"""
        scores = []
        pos_count = neg_count = neu_count = 0
        
        for post in posts:
            text = self.clean_text(post['text'])
            if not text:
                continue
            
            # VADER sentiment
            vs = self.analyzer.polarity_scores(text)
            compound = vs['compound']
            
            # Reddit-specific weighting factors
            base_weight = 1.0
            
            # Upvote ratio weighting (0.5 to 1.5 range)
            upvote_ratio = post.get('upvote_ratio', 0.5)
            upvote_weight = 0.5 + upvote_ratio
            
            # Score weighting (log scale)
            score = post.get('score', 0)
            score_weight = 1 + (0.3 * min(import_math_log1p(score) / 5, 2)) if score > 0 else 1
            
            # Engagement weighting
            comments = post.get('comments', 0)
            comment_weight = 1 + (0.2 * min(import_math_log1p(comments) / 3, 1.5)) if comments > 0 else 1
            
            total_weight = base_weight * upvote_weight * score_weight * comment_weight
            weighted_score = compound * total_weight
            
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
        
        # Confidence calculation
        variance = sum((s - avg_score) ** 2 for s in scores) / len(scores) if len(scores) > 1 else 0
        confidence = min(1.0, (len(scores) / 30) * (1 - variance * 0.5))
        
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


# Helper import for math.log1p
def import_math_log1p(x):
    import math
    return math.log1p(x)
