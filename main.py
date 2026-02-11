#!/usr/bin/env python3
"""
Kalshi Sentiment Trading Bot v2.0
Enhanced with arbitrage detection, cross-platform analysis, and refined sentiment weighting
"""

import asyncio
import sys
import os
from datetime import datetime
from typing import List, Optional
from colorama import init, Fore, Style

# Initialize colorama
init(autoreset=True)

# Import project modules
from config import (
    validate_config, kalshi_config, trading_config, 
    sentiment_weights, scanner_config
)
from utils import logger, format_currency
from kalshi_client import KalshiClient
from polymarket_client import PolymarketClient
from scanner import MarketScanner, OpportunityFinder
from sentiment.aggregator import SentimentAggregator, AggregatedSentiment
from trading.risk import RiskManager
from trading.strategy import TradingStrategy, TradeRecommendation
from trading.arb_detector import ArbitrageDetector
from position_monitor import PositionMonitor


class KalshiTradingBot:
    """Main trading bot class"""
    
    def __init__(self):
        self.kalshi: Optional[KalshiClient] = None
        self.polymarket: Optional[PolymarketClient] = None
        self.scanner: Optional[MarketScanner] = None
        self.sentiment: Optional[SentimentAggregator] = None
        self.strategy: Optional[TradingStrategy] = None
        self.risk: Optional[RiskManager] = None
        self.monitor: Optional[PositionMonitor] = None
        
        self.balance: float = 0.0
        self.running = False
    
    async def initialize(self) -> bool:
        """Initialize all bot components"""
        print("\n" + "="*70)
        print(f"{Fore.CYAN}{Style.BRIGHT}  🚀 Kalshi Sentiment Trading Bot v2.0")
        print("="*70 + "\n")
        
        # Validate configuration
        print(f"{Fore.YELLOW}⚙️  Validating configuration...")
        valid, errors = validate_config()
        if not valid:
            for error in errors:
                print(f"{Fore.RED}❌ {error}")
            return False
        print(f"{Fore.GREEN}✅ Configuration valid\n")
        
        # Initialize clients
        print(f"{Fore.YELLOW}🔌 Initializing API clients...")
        
        # Kalshi
        self.kalshi = KalshiClient()
        if not self.kalshi.login():
            print(f"{Fore.RED}❌ Kalshi login failed")
            return False
        print(f"{Fore.GREEN}✅ Kalshi connected ({'DEMO' if kalshi_config.demo else 'LIVE'})\n")
        
        # Polymarket (optional)
        self.polymarket = PolymarketClient()
        print(f"{Fore.GREEN}✅ Polymarket client initialized\n")
        
        # Initialize components
        self.scanner = MarketScanner(self.kalshi, self.polymarket)
        self.sentiment = SentimentAggregator()
        self.strategy = TradingStrategy()
        self.risk = RiskManager()
        
        return True
    
    async def startup_sequence(self):
        """
        Execute startup sequence:
        1. Print balance & positions
        2. Scan markets
        3. Analyze top candidates
        4. Output trade ideas
        5. User approval or auto-trade
        """
        print(f"\n{Fore.CYAN}{Style.BRIGHT}📊 STARTUP SEQUENCE")
        print("-"*70)
        
        # 1. Get balance and positions
        await self._show_account_status()
        
        # 2. Scan markets
        print(f"\n{Fore.YELLOW}🔍 Scanning markets for opportunities...")
        candidates = await self.scanner.scan(limit=scanner_config.max_candidates)
        
        if not candidates:
            print(f"{Fore.RED}❌ No suitable markets found")
            return
        
        print(f"{Fore.GREEN}✅ Found {len(candidates)} candidate markets\n")
        
        # 3. Analyze top candidates
        print(f"{Fore.YELLOW}🧠 Running sentiment analysis on top candidates...")
        recommendations = await self._analyze_candidates(candidates[:10])
        
        if not recommendations:
            print(f"{Fore.YELLOW}⚠️ No trade recommendations above EV threshold")
            print(f"   Minimum EV required: {trading_config.min_ev_pct}%")
            return
        
        # 4. Output trade ideas
        print(f"\n{Fore.GREEN}{Style.BRIGHT}🎯 TRADE RECOMMENDATIONS")
        print("="*70)
        
        for i, rec in enumerate(recommendations[:3], 1):
            await self._display_trade_idea(rec, i)
        
        # 5. User approval or auto-trade
        if trading_config.auto_trade:
            print(f"\n{Fore.YELLOW}🤖 AUTO-TRADE ENABLED - Executing trades...")
            await self._execute_recommendations(recommendations[:3])
        else:
            await self._prompt_user_action(recommendations[:3])
    
    async def _show_account_status(self):
        """Display current account status"""
        print(f"{Fore.CYAN}💰 Account Status")
        print("-"*40)
        
        # Balance
        balance_data = self.kalshi.get_balance()
        if balance_data:
            self.balance = balance_data.get('balance', 0) / 100  # Convert cents to dollars
            self.risk.update_balance(self.balance)
            print(f"  Balance: {Fore.GREEN}{format_currency(int(self.balance * 100))}")
            print(f"  Available: {format_currency(balance_data.get('available', 0))}")
        else:
            print(f"  {Fore.YELLOW}⚠️ Could not retrieve balance")
            self.balance = 10000  # Default for demo
            self.risk.update_balance(self.balance)
        
        # Positions
        positions = self.kalshi.get_positions(status="open")
        print(f"\n{Fore.CYAN}📂 Open Positions: {len(positions)}")
        
        if positions:
            for pos in positions[:5]:  # Show first 5
                ticker = pos.get('ticker', 'UNKNOWN')
                side = pos.get('side', '?')
                contracts = pos.get('count', 0)
                price = pos.get('price', 0)
                print(f"  • {ticker}: {side} {contracts}@{price}¢")
        else:
            print(f"  {Fore.GRAY}No open positions")
        
        print()
    
    async def _analyze_candidates(self, candidates: List[dict]) -> List[TradeRecommendation]:
        """Analyze candidates and generate recommendations"""
        recommendations = []
        
        for i, market in enumerate(candidates, 1):
            ticker = market.get('ticker', 'UNKNOWN')
            title = market.get('title', '')
            
            print(f"  [{i}/{len(candidates)}] Analyzing {ticker}...", end=' ')
            
            try:
                # Get market price
                yes_price = market.get('yes_ask', 50)
                market_prob = yes_price / 100
                
                # Run sentiment analysis
                query = self._extract_query(title)
                sentiment = await self.sentiment.analyze(query, market_prob)
                
                # Check for arbitrage
                from trading.arb_detector import ArbitrageDetector
                arb_detector = ArbitrageDetector()
                arb_result = arb_detector.check_internal_arbitrage(market)
                arb_gap = arb_result.gap if arb_result else 0
                
                # Generate recommendation
                rec = self.strategy.evaluate(market, sentiment, self.balance, arb_gap)
                
                if rec:
                    recommendations.append(rec)
                    print(f"{Fore.GREEN}✓ EV={rec.ev_pct:+.1f}%")
                else:
                    print(f"{Fore.GRAY}- No trade")
                
            except Exception as e:
                print(f"{Fore.RED}✗ Error: {e}")
                continue
        
        # Sort by EV
        recommendations.sort(key=lambda x: x.ev_pct, reverse=True)
        return recommendations
    
    def _extract_query(self, title: str) -> str:
        """Extract search query from market title"""
        from utils import extract_keywords
        return extract_keywords(title, max_words=5)
    
    async def _display_trade_idea(self, rec: TradeRecommendation, index: int):
        """Display formatted trade recommendation"""
        width = 64
        
        # Header color based on confidence
        conf_color = {
            'High': Fore.GREEN,
            'Med': Fore.YELLOW,
            'Low': Fore.RED
        }.get(rec.confidence, Fore.WHITE)
        
        print(f"\n{'╔' + '═'*width + '╗'}")
        print(f"║  {conf_color}{Style.BRIGHT}TRADE RECOMMENDATION #{index} - {rec.confidence.upper()} CONFIDENCE{' '*20}{Style.RESET_ALL}  ║")
        print(f"{'╠' + '═'*width + '╣'}")
        
        # Market info
        title_display = rec.title[:58] + '...' if len(rec.title) > 58 else rec.title
        print(f"║  {Fore.CYAN}Market:{Style.RESET_ALL} {title_display:<{width-10}} ║")
        print(f"║  {Fore.CYAN}Ticker:{Style.RESET_ALL} {rec.ticker:<{width-10}} ║")
        print(f"║  {' '*width} ║")
        
        # Pricing
        print(f"║  {Fore.YELLOW}PRICING{Style.RESET_ALL}{' '*(width-9)} ║")
        print(f"║  ├── Market Yes: {rec.base_prob*100:.0f}¢{' '*40} ║")
        print(f"║  ├── Market No:  {(1-rec.base_prob)*100:.0f}¢{' '*40} ║")
        exploitable = "YES" if abs(rec.arb_gap) > 2 else "NO"
        print(f"║  ├── Arb Gap:   {rec.arb_gap:+.1f}¢ (exploitable: {exploitable}){' '*24} ║")
        print(f"║  └── Settlement: [See market for details]{' '*22} ║")
        print(f"║  {' '*width} ║")
        
        # Fair value
        print(f"║  {Fore.YELLOW}FAIR VALUE CALCULATION{Style.RESET_ALL}{' '*(width-24)} ║")
        print(f"║  ├── Base Probability: {rec.base_prob*100:.1f}% (market implied){' '*14} ║")
        shift_desc = f"{rec.sentiment.consensus_strength} consensus"
        print(f"║  ├── Sentiment Shift: {rec.sentiment_shift*100:+.1f}% ({shift_desc}){' '*16} ║")
        print(f"║  ├── News Edge: {rec.news_edge*100:+.1f}%{' '*42} ║")
        print(f"║  └── {Fore.GREEN}FAIR VALUE: {rec.fair_prob*100:.1f}%{Style.RESET_ALL}{' '*39} ║")
        print(f"║  {' '*width} ║")
        
        # Sentiment breakdown
        print(f"║  {Fore.YELLOW}SENTIMENT BREAKDOWN{Style.RESET_ALL}{' '*(width-21)} ║")
        weights = {'Twitter': 0.35, 'Reddit': 0.40, 'Facebook': 0.25}
        for source, result in rec.sentiment.breakdown.items():
            if result:
                pct = result.positive_pct * 100 if result.score > 0 else result.negative_pct * 100
                direction = "positive" if result.score > 0 else "negative"
                star = " ⭐" if source == 'Reddit' else ""
                line = f"├── {source} ({weights.get(source, 0.33)*100:.0f}%): {pct:.0f}% {direction}, score {result.score:+.2f}{star}"
                print(f"║  {line:<{width-2}} ║")
        
        print(f"║  {' '*width} ║")
        
        # Trade details
        print(f"║  {Fore.YELLOW}TRADE DETAILS{Style.RESET_ALL}{' '*(width-15)} ║")
        print(f"║  ├── Action: {Fore.GREEN}{Style.BRIGHT}{rec.action}{Style.RESET_ALL}{' '*45} ║")
        print(f"║  ├── Entry: {rec.entry_price:.0f}¢{' '*50} ║")
        print(f"║  ├── Target: {rec.target_price:.0f}¢ ({trading_config.take_profit_pct:+.0f}%){' '*38} ║")
        print(f"║  ├── Stop: {rec.stop_price:.0f}¢ (-{trading_config.stop_loss_pct:.0f}%){' '*40} ║")
        print(f"║  ├── Contracts: {rec.contracts}{' '*47} ║")
        risk_pct = rec.risk_dollars / self.balance * 100 if self.balance > 0 else 0
        print(f"║  ├── Risk: ${rec.risk_dollars:.2f} ({risk_pct:.1f}% of portfolio){' '*26} ║")
        ev_color = Fore.GREEN if rec.ev_pct > 0 else Fore.RED
        print(f"║  └── EV: {ev_color}{rec.ev_pct:+.1f}%{Style.RESET_ALL}{' '*51} ║")
        
        print(f"{'╚' + '═'*width + '╝'}")
    
    async def _prompt_user_action(self, recommendations: List[TradeRecommendation]):
        """Prompt user for action on recommendations"""
        print(f"\n{Fore.CYAN}What would you like to do?")
        print(f"  {Fore.GREEN}1-3{Style.RESET_ALL} - Execute specific trade")
        print(f"  {Fore.GREEN}a{Style.RESET_ALL}   - Execute all recommendations")
        print(f"  {Fore.YELLOW}n{Style.RESET_ALL}   - Skip and continue scanning")
        print(f"  {Fore.RED}q{Style.RESET_ALL}   - Quit")
        
        try:
            choice = input(f"\n{Fore.CYAN}Enter choice: {Style.RESET_ALL}").strip().lower()
            
            if choice == 'q':
                await self.shutdown()
                sys.exit(0)
            elif choice == 'n':
                print(f"{Fore.YELLOW}⏭️  Skipping trades, continuing to monitor...")
                return
            elif choice == 'a':
                await self._execute_recommendations(recommendations)
            elif choice.isdigit() and 1 <= int(choice) <= len(recommendations):
                await self._execute_recommendations([recommendations[int(choice)-1]])
            else:
                print(f"{Fore.YELLOW}⚠️ Invalid choice, skipping...")
                
        except KeyboardInterrupt:
            await self.shutdown()
            sys.exit(0)
    
    async def _execute_recommendations(self, recommendations: List[TradeRecommendation]):
        """Execute trade recommendations"""
        print(f"\n{Fore.YELLOW}📝 Executing {len(recommendations)} trades...")
        
        for rec in recommendations:
            # Check risk limits
            can_trade, reason = self.risk.can_open_position(
                rec.ticker, 
                rec.risk_dollars
            )
            
            if not can_trade:
                print(f"  {Fore.RED}❌ {rec.ticker}: {reason}")
                continue
            
            # Open position
            side = rec.side
            price = int(rec.entry_price)
            
            print(f"  {Fore.YELLOW}➡️  Placing order: {rec.action} {rec.contracts}@{price}¢ on {rec.ticker}")
            
            if kalshi_config.demo:
                print(f"  {Fore.GREEN}✅ DEMO ORDER PLACED")
                # Track in risk manager
                self.risk.open_position(
                    rec.ticker, side, price, rec.contracts, self.balance
                )
            else:
                # Real order
                result = self.kalshi.place_order(
                    rec.ticker,
                    side.lower(),
                    'buy',
                    price,
                    rec.contracts
                )
                
                if result:
                    print(f"  {Fore.GREEN}✅ Order placed: {result.get('order_id')}")
                    self.risk.open_position(
                        rec.ticker, side, price, rec.contracts, self.balance
                    )
                else:
                    print(f"  {Fore.RED}❌ Order failed")
        
        print(f"\n{Fore.GREEN}✅ Trade execution complete")
    
    async def run_main_loop(self):
        """Main bot loop"""
        print(f"\n{Fore.CYAN}{Style.BRIGHT}🔄 MAIN TRADING LOOP")
        print("-"*70)
        
        self.running = True
        
        # Start position monitor
        self.monitor = PositionMonitor(self.kalshi, self.risk)
        self.monitor.start(self.kalshi.token)
        
        while self.running:
            try:
                print(f"\n{Fore.YELLOW}⏰ Next scan in {scanner_config.interval_minutes} minutes...")
                await asyncio.sleep(scanner_config.interval_minutes * 60)
                
                # Run startup sequence again
                await self.startup_sequence()
                
            except KeyboardInterrupt:
                print(f"\n{Fore.YELLOW}⚠️ Interrupted by user")
                break
            except Exception as e:
                logger.error(f"Main loop error: {e}")
                await asyncio.sleep(60)
        
        await self.shutdown()
    
    async def shutdown(self):
        """Graceful shutdown"""
        print(f"\n{Fore.YELLOW}🛑 Shutting down...")
        
        self.running = False
        
        if self.monitor:
            self.monitor.stop()
        
        # Show final stats
        summary = self.risk.get_position_summary()
        print(f"\n{Fore.CYAN}📊 Final Statistics:")
        print(f"  Total trades: {summary['total_count']}")
        print(f"  Open positions: {summary['open_count']}")
        print(f"  Total P&L: ${summary['total_pnl']:.2f}")
        
        print(f"\n{Fore.GREEN}👋 Goodbye!\n")


async def main():
    """Main entry point"""
    bot = KalshiTradingBot()
    
    try:
        # Initialize
        if not await bot.initialize():
            print(f"{Fore.RED}❌ Initialization failed")
            sys.exit(1)
        
        # Run startup sequence
        await bot.startup_sequence()
        
        # If no trades executed and auto-trade is off, enter main loop
        if not trading_config.auto_trade:
            choice = input(f"\n{Fore.CYAN}Enter main loop for continuous scanning? (y/n): {Style.RESET_ALL}").strip().lower()
            if choice == 'y':
                await bot.run_main_loop()
        else:
            await bot.run_main_loop()
        
    except Exception as e:
        logger.critical(f"Fatal error: {e}")
        raise


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}Interrupted")
        sys.exit(0)
