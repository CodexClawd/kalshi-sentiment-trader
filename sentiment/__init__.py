# Sentiment package initializer

from .analyzer import BaseSentimentAnalyzer, SentimentResult
from .twitter import TwitterAnalyzer
from .reddit import RedditAnalyzer
from .facebook import FacebookAnalyzer
from .aggregator import SentimentAggregator, AggregatedSentiment, get_sentiment

__all__ = [
    'BaseSentimentAnalyzer',
    'SentimentResult',
    'TwitterAnalyzer',
    'RedditAnalyzer',
    'FacebookAnalyzer',
    'SentimentAggregator',
    'AggregatedSentiment',
    'get_sentiment'
]
