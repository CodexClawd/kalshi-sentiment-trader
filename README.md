# Kalshi Sentiment Trading Bot v2.0

An enhanced prediction market trading bot for Kalshi with arbitrage detection, cross-platform analysis (Polymarket), and multi-platform social sentiment analysis.

## Features

### 🤖 Automated Trading
- **EV-Based Strategy**: Only enters trades with Expected Value > 6%
- **Position Sizing**: 1-2% of balance per trade, max 5 open positions
- **Auto Exit**: +15% take profit, -10% stop loss
- **Demo Mode**: Test without risking real money (default)

### 🔍 Market Scanning
- Runs every 5-15 minutes
- Filters: Volume >$10K, OI >$1K, Settlement <7 days
- Priority on markets settling within 72 hours
- Opportunity scoring algorithm

### 💰 Arbitrage Detection
- **Internal Arbitrage**: Detects when Yes + No ≠ 100%
- **Cross-Platform**: Compares prices with Polymarket
- Automatic profit calculation after 0.7% fees

### 📊 Multi-Platform Sentiment
- **Twitter (35%)**: With engagement weighting
- **Reddit (40%)**: With niche detection for finance/politics/sports
- **Facebook (25%)**: Page-based analysis
- **Sentiment Adjustment**:
  - Strong consensus (>65%): ±4-8% shift
  - Moderate (55-65%): ±2-4% shift
  - Contrarian detection for high-priority flags

### 🛡️ Risk Management
- Max 10% risk per trade
- Max 50% total account risk
- No martingale or revenge trading
- Comprehensive trade logging

### 📡 Real-Time Monitoring
- WebSocket position tracking
- Real-time P&L updates
- Automatic exit execution

## Installation

```bash
# Clone the repository
cd kalshi-sentiment-trader

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Download NLTK data (for sentiment analysis)
python -c "import nltk; nltk.download('vader_lexicon'); nltk.download('punkt')"
```

## Configuration

Copy `.env.example` to `.env` and fill in your credentials:

```bash
cp .env.example .env
```

### Required Environment Variables

```env
# Kalshi (Required)
KALSHI_EMAIL=your_email@example.com
KALSHI_PASSWORD=your_password
KALSHI_DEMO=true  # Set to false for live trading

# Twitter/X (Optional, but recommended)
TWITTER_BEARER_TOKEN=your_bearer_token

# Reddit (Optional, but recommended)
REDDIT_CLIENT_ID=your_client_id
REDDIT_CLIENT_SECRET=your_client_secret

# Facebook (Optional)
FB_APP_ID=your_app_id
FB_APP_SECRET=your_app_secret

# Trading Settings
MAX_RISK_PER_TRADE_PCT=10
MAX_TOTAL_RISK_PCT=50
POSITION_SIZE_PCT=1.5
MAX_POSITIONS=5
MIN_EV_PCT=6.0
AUTO_TRADE=false
SCAN_INTERVAL_MINUTES=10
```

## Usage

### Basic Startup

```bash
python main.py
```

The bot will:
1. Login to Kalshi (demo mode by default)
2. Display balance and open positions
3. Scan markets with configured filters
4. Run sentiment analysis on top candidates
5. Output 1-3 best trade ideas
6. Prompt for user approval (unless auto-trade enabled)

### Demo Mode

By default, the bot runs in demo mode (`KALSHI_DEMO=true`). No real trades are executed.

To enable live trading:
```env
KALSHI_DEMO=false
```

⚠️ **WARNING**: Only disable demo mode after thorough testing and when you understand all risks.

### Auto-Trading

To enable automatic trade execution without user prompts:
```env
AUTO_TRADE=true
```

## Project Structure

```
kalshi-sentiment-trader/
├── main.py                    # Entry point
├── config.py                  # Configuration management
├── scanner.py                 # Market scanner
├── kalshi_client.py           # Kalshi API client
├── polymarket_client.py       # Polymarket comparison
├── position_monitor.py        # WebSocket position tracking
├── websocket_client.py        # Real-time data
├── sentiment/                 # Sentiment analysis
│   ├── analyzer.py            # Base analyzer
│   ├── twitter.py             # Twitter/X analysis
│   ├── reddit.py              # Reddit analysis
│   ├── facebook.py            # Facebook analysis
│   └── aggregator.py          # Weighted aggregation
├── trading/                   # Trading logic
│   ├── risk.py                # Risk management
│   ├── strategy.py            # EV-based strategy
│   └── arb_detector.py        # Arbitrage detection
├── utils/                     # Utilities
│   ├── logger.py              # Structured logging
│   ├── helpers.py             # Helper functions
│   └── arbitrage.py           # Arbitrage utilities
├── .env.example               # Environment template
├── requirements.txt           # Python dependencies
└── README.md                  # This file
```

## Trading Strategy

### Fair Value Calculation
```
Fair Probability = Market Implied + Sentiment Shift + News Edge
```

### Expected Value
```
EV = (Fair_Prob × Payout) - (1 - Fair_Prob) × Cost - Fees
```

Only trades with EV > 6% are considered.

### Sentiment Weighting
- Twitter: 35%
- Reddit: 40% (boosted for finance/politics/sports)
- Facebook: 25%

### Position Management
- Entry: Limit orders at recommended price
- Take Profit: +15%
- Stop Loss: -10%
- Position Size: 1-2% of balance

## Risk Management

- Maximum 10% risk per trade
- Maximum 50% total account exposure
- Maximum 5 concurrent positions
- No averaging down (martingale)
- Demo mode enforced by default

## Logs

Logs are stored in the `logs/` directory:
- `kalshi_trader_YYYYMMDD.log` - General bot activity
- `trades_YYYYMMDD.log` - Trade-specific events

## API Keys

### Kalshi
Get your credentials from https://kalshi.com

### Twitter/X
1. Go to https://developer.twitter.com
2. Create a new app
3. Generate Bearer Token

### Reddit
1. Go to https://www.reddit.com/prefs/apps
2. Create a new app (script type)
3. Copy Client ID and Secret

### Facebook
1. Go to https://developers.facebook.com
2. Create a new app
3. Get App ID and Secret

## Troubleshooting

### No Markets Found
- Check your filter settings in config.py
- Verify Kalshi API connectivity
- Check demo/live mode settings

### Sentiment Analysis Not Working
- Verify API credentials
- Check rate limits
- Review logs for errors

### WebSocket Disconnects
- The bot auto-reconnects
- Check network stability
- Verify Kalshi token validity

## Disclaimer

⚠️ **IMPORTANT**: This bot is for educational purposes. Trading prediction markets involves significant risk. Never trade with money you cannot afford to lose. Past performance does not guarantee future results.

The bot defaults to demo mode to prevent accidental live trading. Always test thoroughly before enabling live mode.

## License

MIT License - Use at your own risk.

## Contributing

Contributions welcome! Please:
1. Fork the repository
2. Create a feature branch
3. Submit a pull request

## Support

For issues and questions:
1. Check the logs in `logs/`
2. Review error messages
3. Verify configuration
4. Open an issue on GitHub
