import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

# --- CONFIGURATION ---
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_FILE = os.path.join(SCRIPT_DIR, "copper_arb_final.csv")
WINDOW = 45             # The "Goldilocks" Window from Phase 2
ENTRY_THRESH = 2.0      # Enter at 2 Sigma
EXIT_THRESH = 0.0       # Exit at Mean
STOP_LOSS = 4.0         # Kill trade if regime breaks

# COSTS (The Dream Killer)
LOT_SIZE = 2500         # MCX Copper Lot Size (kg)
COMMISSION = 200        # Brokerage per leg
SLIPPAGE = 200          # Estimated slippage per leg
TAXES = 400             # CTT/GST estimate
COST_PER_TRADE = COMMISSION + SLIPPAGE + TAXES # Total round trip cost
INITIAL_CAPITAL = 1000000 # Starting Capital in INR

def run_backtest():
    print("--- [ PHASE 3: BACKTEST SIMULATION ] ---\n")
    
    # 1. Load Data
    try:
        df = pd.read_csv(INPUT_FILE, index_col=0, parse_dates=True)
        df = df.dropna()
    except FileNotFoundError:
        print("[CRITICAL] Data file not found.")
        return

    print(f"[INFO] Running Backtest on {len(df)} bars.")
    print(f"[INFO] Window: {WINDOW} | Entry: {ENTRY_THRESH} | Cost/Trade: ₹{COST_PER_TRADE}")

    # 2. CALCULATE Z-SCORE
    # Z = (Spread - RollingMean) / RollingStd
    df['mean'] = df['spread'].rolling(window=WINDOW).mean()
    df['std'] = df['spread'].rolling(window=WINDOW).std()
    df['z_score'] = (df['spread'] - df['mean']) / df['std']
    
    # Drop startup NaNs
    df = df.dropna()

# ... (Keep the setup code same as before) ...

    # 3. REALITY MODE TRADING LOGIC (Lagged Entry)
    print("[INFO] Running 'Reality Mode' (Execution at Next Bar)...")
    
    position = 0
    entry_price = 0.0
    entry_date = None
    entry_z = 0.0
    trades = []
    
    # We iterate up to len(df) - 1 because we trade on "Next Bar"
    for i in range(len(df) - 1):
        # SIGNAL GENERATION (Observed at current bar Close)
        z_signal = df['z_score'].iloc[i]
        
        # EXECUTION PRICE (The "Next" Bar)
        # We assume we get filled at the Next Bar's Price (Simulating lag)
        fill_price = df['spread'].iloc[i+1]
        timestamp = df.index[i+1]
        
        # LOGIC: EXIT (Check if we are already in a position)
        if position == 1:
            # If Signal says Exit (Mean Reversion or Stop Loss)
            if z_signal >= EXIT_THRESH or z_signal <= -STOP_LOSS:
                pnl = (fill_price - entry_price) * LOT_SIZE - COST_PER_TRADE
                exit_reason = "Stop Loss" if z_signal <= -STOP_LOSS else "Mean Reversion"
                trades.append({
                    'Entry_Date': entry_date,
                    'Entry_Type': 'Long',
                    'Entry_Price': entry_price,
                    'Entry_Z': entry_z,
                    'Exit_Date': timestamp,
                    'Exit_Price': fill_price,
                    'Exit_Z': z_signal,
                    'Exit_Reason': exit_reason,
                    'PnL': pnl
                })
                position = 0
                continue # Trade done, move to next bar

        elif position == -1:
            if z_signal <= -EXIT_THRESH or z_signal >= STOP_LOSS:
                pnl = (entry_price - fill_price) * LOT_SIZE - COST_PER_TRADE
                exit_reason = "Stop Loss" if z_signal >= STOP_LOSS else "Mean Reversion"
                trades.append({
                    'Entry_Date': entry_date,
                    'Entry_Type': 'Short',
                    'Entry_Price': entry_price,
                    'Entry_Z': entry_z,
                    'Exit_Date': timestamp,
                    'Exit_Price': fill_price,
                    'Exit_Z': z_signal,
                    'Exit_Reason': exit_reason,
                    'PnL': pnl
                })
                position = 0
                continue

        # LOGIC: ENTRY (Only if flat)
        if position == 0:
            if z_signal < -ENTRY_THRESH:
                position = 1 # Long Spread
                entry_price = fill_price # Filled at i+1
                entry_date = timestamp
                entry_z = z_signal
            elif z_signal > ENTRY_THRESH:
                position = -1 # Short Spread
                entry_price = fill_price # Filled at i+1
                entry_date = timestamp
                entry_z = z_signal
                
    # 4. PERFORMANCE ANALYTICS
    if not trades:
        print("\n[RESULT] No trades triggered. Strategy is too conservative.")
        return

    trade_df = pd.DataFrame(trades)
    total_pnl = trade_df['PnL'].sum()
    win_rate = len(trade_df[trade_df['PnL'] > 0]) / len(trade_df) * 100
    
    # Drawdown Calc
    trade_df['Cumulative'] = trade_df['PnL'].cumsum()
    trade_df['Peak'] = trade_df['Cumulative'].cummax()
    trade_df['Drawdown'] = trade_df['Cumulative'] - trade_df['Peak']
    max_dd = trade_df['Drawdown'].min()
    
    # Drawdown % Calc
    trade_df['Equity'] = INITIAL_CAPITAL + trade_df['Cumulative']
    trade_df['Peak_Equity'] = trade_df['Equity'].cummax()
    trade_df['Drawdown_Pct'] = (trade_df['Equity'] - trade_df['Peak_Equity']) / trade_df['Peak_Equity'] * 100
    max_dd_pct = trade_df['Drawdown_Pct'].min()

    print("\n" + "="*40)
    print(f" FINAL P&L:        ₹ {total_pnl:,.2f}")
    print(f" Total Trades:     {len(trade_df)}")
    print(f" Win Rate:         {win_rate:.2f}%")
    print(f" Avg PnL/Trade:    ₹ {trade_df['PnL'].mean():,.2f}")
    print(f" Max Drawdown:     ₹ {max_dd:,.2f}")
    print(f" Max Drawdown %:   {max_dd_pct:.2f}%")
    print("="*40)

    # Save trades to CSV file
    output_path = os.path.join(SCRIPT_DIR, "backtest_trades_log.csv")
    trade_df.to_csv(output_path, index=False)
    print(f"[SUCCESS] Detailed trade logs saved to: {output_path}")

    # 5. VISUALIZATION
    plt.figure(figsize=(12, 6))
    plt.plot(trade_df['Exit_Date'], trade_df['Cumulative'], label='Equity Curve', color='green')
    plt.title(f"Copper Arb Performance (Window={WINDOW})")
    plt.xlabel("Date")
    plt.ylabel("INR Profit")
    plt.legend()
    plt.grid(True)
    plt.show()

    # The "Go/No-Go" Verdict
    if total_pnl > 0 and win_rate > 55:
        print("\n>> VERDICT: SYSTEM PROFITABLE. Ready for Live Deployment.")
    else:
        print("\n>> VERDICT: FAILED. Costs are too high or signal is weak.")

if __name__ == "__main__":
    run_backtest()