# Risk Management Module

from dataclasses import dataclass
from typing import List, Dict, Optional
from datetime import datetime

from config import trading_config
from utils import logger


@dataclass
class Position:
    """Trade position tracking"""
    ticker: str
    side: str  # 'YES' or 'NO'
    entry_price: float  # In cents
    contracts: int
    entry_time: datetime
    take_profit: float  # Price target
    stop_loss: float  # Stop price
    
    # Tracking
    current_price: Optional[float] = None
    pnl_pct: float = 0.0
    status: str = "open"  # open, closed, stopped
    exit_price: Optional[float] = None
    exit_time: Optional[datetime] = None
    
    @property
    def entry_value(self) -> float:
        """Total entry value in cents"""
        return self.entry_price * self.contracts
    
    @property
    def current_value(self) -> float:
        """Current value in cents"""
        if self.current_price is None:
            return self.entry_value
        return self.current_price * self.contracts
    
    @property
    def pnl_cents(self) -> float:
        """P&L in cents"""
        if self.side == 'YES':
            return (self.current_price or self.entry_price) - self.entry_price
        else:  # NO
            return self.entry_price - (self.current_price or self.entry_price)
    
    def update_price(self, price: float):
        """Update current price and P&L"""
        self.current_price = price
        
        if self.side == 'YES':
            self.pnl_pct = ((price - self.entry_price) / self.entry_price) * 100
        else:
            self.pnl_pct = ((self.entry_price - price) / self.entry_price) * 100
    
    def check_exit(self) -> Optional[str]:
        """Check if position should exit. Returns exit reason or None"""
        if self.status != "open" or self.current_price is None:
            return None
        
        # Check stop loss
        if self.pnl_pct <= -trading_config.stop_loss_pct:
            return "stop_loss"
        
        # Check take profit
        if self.pnl_pct >= trading_config.take_profit_pct:
            return "take_profit"
        
        return None
    
    def close(self, exit_price: float, reason: str):
        """Close the position"""
        self.exit_price = exit_price
        self.exit_time = datetime.now()
        self.status = reason
        self.update_price(exit_price)


class RiskManager:
    """Manages trading risk and position limits"""
    
    def __init__(self):
        self.positions: Dict[str, Position] = {}
        self.balance: float = 0.0
        self.total_risk: float = 0.0
        
        # Statistics
        self.total_trades = 0
        self.winning_trades = 0
        self.total_pnl = 0.0
    
    def update_balance(self, balance: float):
        """Update account balance"""
        self.balance = balance
    
    def can_open_position(self, ticker: str, risk_amount: float) -> tuple[bool, str]:
        """
        Check if new position can be opened
        
        Returns:
            (can_trade, reason)
        """
        if self.balance <= 0:
            return False, "No available balance"
        
        # Check max positions
        open_count = sum(1 for p in self.positions.values() if p.status == "open")
        if open_count >= trading_config.max_positions:
            return False, f"Max positions ({trading_config.max_positions}) reached"
        
        # Check if already in this market
        if ticker in self.positions and self.positions[ticker].status == "open":
            return False, f"Already have position in {ticker}"
        
        # Calculate risk metrics
        max_risk_amount = self.balance * (trading_config.max_risk_per_trade_pct / 100)
        current_total_risk = self.calculate_total_risk()
        max_total_risk = self.balance * (trading_config.max_total_risk_pct / 100)
        
        if risk_amount > max_risk_amount:
            return False, f"Risk ${risk_amount:.2f} exceeds max ${max_risk_amount:.2f}"
        
        if current_total_risk + risk_amount > max_total_risk:
            return False, f"Total risk would exceed {trading_config.max_total_risk_pct}%"
        
        return True, "OK"
    
    def calculate_total_risk(self) -> float:
        """Calculate total risk of all open positions"""
        total = 0
        for pos in self.positions.values():
            if pos.status == "open":
                # Risk is the entry value (max loss)
                total += pos.entry_value / 100  # Convert to dollars
        return total
    
    def open_position(self, ticker: str, side: str, entry_price: float,
                     contracts: int, current_balance: float) -> Optional[Position]:
        """Open a new position"""
        risk_amount = (entry_price * contracts) / 100  # In dollars
        
        can_trade, reason = self.can_open_position(ticker, risk_amount)
        if not can_trade:
            logger.warning(f"❌ Cannot open {ticker}: {reason}")
            return None
        
        # Calculate exit levels
        if side == 'YES':
            take_profit = entry_price * (1 + trading_config.take_profit_pct / 100)
            stop_loss = entry_price * (1 - trading_config.stop_loss_pct / 100)
        else:  # NO
            take_profit = entry_price * (1 - trading_config.take_profit_pct / 100)
            stop_loss = entry_price * (1 + trading_config.stop_loss_pct / 100)
        
        # Clamp to valid market range
        take_profit = max(1, min(99, take_profit))
        stop_loss = max(1, min(99, stop_loss))
        
        position = Position(
            ticker=ticker,
            side=side,
            entry_price=entry_price,
            contracts=contracts,
            entry_time=datetime.now(),
            take_profit=take_profit,
            stop_loss=stop_loss,
            current_price=entry_price
        )
        
        self.positions[ticker] = position
        self.total_trades += 1
        
        logger.trade("OPEN", ticker, {
            'side': side,
            'entry': entry_price,
            'contracts': contracts,
            'risk': risk_amount
        })
        
        return position
    
    def close_position(self, ticker: str, exit_price: float, reason: str) -> Optional[Position]:
        """Close an existing position"""
        if ticker not in self.positions:
            return None
        
        position = self.positions[ticker]
        position.close(exit_price, reason)
        
        # Update statistics
        if position.pnl_pct > 0:
            self.winning_trades += 1
        self.total_pnl += position.pnl_cents * position.contracts / 100
        
        logger.trade("CLOSE", ticker, {
            'exit': exit_price,
            'pnl_pct': position.pnl_pct,
            'reason': reason
        })
        
        return position
    
    def update_positions(self, market_prices: Dict[str, float]) -> List[tuple]:
        """
        Update all positions with current prices
        
        Returns list of (ticker, exit_reason) for positions that should exit
        """
        exits = []
        
        for ticker, position in self.positions.items():
            if position.status != "open":
                continue
            
            if ticker in market_prices:
                position.update_price(market_prices[ticker])
                
                exit_reason = position.check_exit()
                if exit_reason:
                    exits.append((ticker, exit_reason))
        
        return exits
    
    def get_position_summary(self) -> dict:
        """Get summary of all positions"""
        open_positions = [p for p in self.positions.values() if p.status == "open"]
        closed_positions = [p for p in self.positions.values() if p.status != "open"]
        
        return {
            'open_count': len(open_positions),
            'total_count': len(self.positions),
            'win_rate': (self.winning_trades / self.total_trades * 100) if self.total_trades > 0 else 0,
            'total_pnl': self.total_pnl,
            'current_risk': self.calculate_total_risk(),
            'max_risk': self.balance * (trading_config.max_total_risk_pct / 100),
            'open_positions': open_positions
        }
    
    def emergency_close_all(self, market_prices: Dict[str, float]) -> List[Position]:
        """Emergency close all open positions"""
        closed = []
        
        for ticker, position in self.positions.items():
            if position.status == "open" and ticker in market_prices:
                pos = self.close_position(ticker, market_prices[ticker], "emergency")
                if pos:
                    closed.append(pos)
        
        logger.critical(f"🚨 Emergency closed {len(closed)} positions")
        return closed
