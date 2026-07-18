import pandas as pd
import numpy as np
import statsmodels.api as sm
from statsmodels.tsa.stattools import adfuller
import matplotlib.pyplot as plt

# --- CONFIGURATION ---
INPUT_FILE = "copper_arb_final.csv"

def optimize_lookback():
    print("--- [ PHASE 2.5: WINDOW OPTIMIZATION ] ---\n")
    
    # 1. Load Data
    try:
        df = pd.read_csv(INPUT_FILE, index_col=0, parse_dates=True)
        df = df.dropna()
        spread = df['spread']
    except FileNotFoundError:
        print("[CRITICAL] File not found.")
        return

    print(f"[INFO] Testing Window Sizes on {len(spread)} bars...")
    
    # 2. THE SWEEP
    # We test windows from 10 bars (2.5 hours) to 300 bars (3 days)
    windows = [10, 20, 30, 45, 60, 90, 120, 180, 240, 300]
    results = []

    print(f"{'WINDOW':<10} | {'ADF STAT':<10} | {'P-VALUE':<10} | {'VERDICT':<10}")
    print("-" * 50)

    best_window = None
    lowest_p_value = 1.0

    for w in windows:
        # Calculate Rolling Z-Score for this window
        # Z = (Spread - RollingMean) / RollingStd
        rolling_mean = spread.rolling(window=w).mean()
        rolling_std = spread.rolling(window=w).std()
        
        z_score = (spread - rolling_mean) / rolling_std
        
        # Drop NaN (the start of the file)
        z_score_clean = z_score.dropna()
        
        # Replace infinite values if any
        z_score_clean = z_score_clean.replace([np.inf, -np.inf], np.nan).dropna()

        # Run ADF on the Z-SCORE, not the raw spread
        try:
            adf_res = adfuller(z_score_clean)
            p_val = adf_res[1]
            
            verdict = "PASS" if p_val < 0.05 else "FAIL"
            print(f"{w:<10} | {adf_res[0]:<10.4f} | {p_val:<10.6f} | {verdict}")
            
            if p_val < lowest_p_value:
                lowest_p_value = p_val
                best_window = w
                
        except Exception as e:
            print(f"{w:<10} | ERROR: {e}")

    print("-" * 50)
    
    # 3. RECOMMENDATION
    if best_window and lowest_p_value < 0.05:
        print(f"\n>> SOLUTION FOUND: Use a Rolling Window of {best_window} Bars.")
        print(f"   This creates a Stationary Z-Score (P-Value: {lowest_p_value:.6f}).")
        print("   Proceed to Phase 3 (Backtest) using this window.")
    else:
        print("\n>> CRITICAL FAILURE: No window size produces stationarity.")
        print("   The data is fundamentally broken or de-synced.")
        print("   Action: Check Timezones in Final_Data.py again.")

if __name__ == "__main__":
    optimize_lookback()