import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from statsmodels.tsa.stattools import adfuller

# --- CONFIGURATION ---
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_FILE = os.path.join(SCRIPT_DIR, "copper_arb_final.csv")
TRAIN_SPLIT = 0.70      # 70% Training, 30% Testing
COST_PER_TRADE = 800    # Strict costs
LOT_SIZE = 2500

def optimize_window(series):
    """Finds best window on TRAINING data only"""
    best_w = 20
    best_p = 1.0
    
    # Quick sweep
    for w in [15, 30, 45, 60, 90, 120]:
        z = (series - series.rolling(w).mean()) / series.rolling(w).std()
        z = z.dropna()
        try:
            p = adfuller(z)[1]
            if p < best_p:
                best_p = p
                best_w = w
        except:
            continue
    return best_w, best_p

def run_walk_forward():
    print("--- [ PHASE 3.5: WALK-FORWARD VALIDATION ] ---\n")
    
    # 1. Load & Split
    try:
        df = pd.read_csv(INPUT_FILE, index_col=0, parse_dates=True).dropna()
    except Exception as e:
        print(f"[CRITICAL] Error loading data file: {e}")
        return

    split_idx = int(len(df) * TRAIN_SPLIT)
    train_df = df.iloc[:split_idx].copy()
    test_df = df.iloc[split_idx:].copy()
    
    print(f"[INFO] Data Split: {len(train_df)} Train Bars | {len(test_df)} Test Bars")
    
    # 2. OPTIMIZE (On Train Only)
    print(">> Optimizing Window on Training Data...")
    best_window, p_val = optimize_window(train_df['spread'])
    print(f"   Best Window Found: {best_window} Bars (P-Value: {p_val:.6f})")
    
    # 3. BACKTEST (On Test Only) with Lagged Execution
    print(f">> Running Reality Backtest on UNSEEN Test Data (Window={best_window})...")
    
    # Calculate Z-score on Test Data using the optimized window
    test_df['mean'] = test_df['spread'].rolling(window=best_window).mean()
    test_df['std'] = test_df['spread'].rolling(window=best_window).std()
    test_df['z_score'] = (test_df['spread'] - test_df['mean']) / test_df['std']
    
    # Trading Loop (Lagged)
    position = 0
    entry_price = 0.0
    trades = []
    
    for i in range(len(test_df) - 1):
        z = test_df['z_score'].iloc[i]
        fill_price = test_df['spread'].iloc[i+1] # Lagged Fill
        timestamp = test_df.index[i+1]
        
        # Exit
        if position == 1:
            if z >= 0 or z <= -4.0:
                pnl = (fill_price - entry_price) * LOT_SIZE - COST_PER_TRADE
                trades.append(pnl)
                position = 0
        elif position == -1:
            if z <= 0 or z >= 4.0:
                pnl = (entry_price - fill_price) * LOT_SIZE - COST_PER_TRADE
                trades.append(pnl)
                position = 0
                
        # Entry
        if position == 0:
            if z < -2.0:
                position = 1
                entry_price = fill_price
            elif z > 2.0:
                position = -1
                entry_price = fill_price

    # 4. RESULTS
    if not trades:
        print("[FAIL] No trades in Test period.")
    else:
        df_trades = pd.DataFrame(trades, columns=['PnL'])
        win_rate = len(df_trades[df_trades['PnL'] > 0]) / len(df_trades) * 100
        total_pnl = df_trades['PnL'].sum()
        
        print("\n" + "="*40)
        print(f" OUT-OF-SAMPLE RESULTS (The Truth)")
        print(f" Window Used:      {best_window}")
        print(f" Total P&L:        ₹ {total_pnl:,.2f}")
        print(f" Trade Count:      {len(trades)}")
        print(f" Win Rate:         {win_rate:.2f}%")
        print("="*40)
        
        if total_pnl > 0 and win_rate > 55:
            print(">> VERDICT: ROBUST. The strategy works on unseen data.")
        else:
            print(">> VERDICT: OVERFITTED. The edge disappeared in testing.")

if __name__ == "__main__":
    run_walk_forward()