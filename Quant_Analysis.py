import pandas as pd
import numpy as np
import statsmodels.api as sm
from statsmodels.tsa.stattools import adfuller

# --- CONFIGURATION ---
INPUT_FILE = "copper_arb_final.csv"

def calculate_hurst(series):
    """
    Calculates the Hurst Exponent to determine mean reversion nature.
    H < 0.5 = Mean Reverting
    H = 0.5 = Random Walk
    H > 0.5 = Trending
    """
    lags = range(2, 100)
    tau = [np.sqrt(np.std(np.subtract(series[lag:], series[:-lag]))) for lag in lags]
    poly = np.polyfit(np.log(lags), np.log(tau), 1)
    return poly[0] * 2.0

def analyze_spread():
    print("--- [ PHASE 2: QUANTITATIVE ANALYSIS ] ---\n")
    
    # 1. Load Data
    try:
        df = pd.read_csv(INPUT_FILE, index_col=0, parse_dates=True)
        # Drop any NaN values that might have sneaked in
        df = df.dropna() 
        spread = df['spread']
        print(f"[INFO] Loaded {len(spread)} bars of Spread Data.")
    except FileNotFoundError:
        print(f"[CRITICAL] {INPUT_FILE} not found. Run Phase 1 first.")
        return

    # 2. ADF TEST (Stationarity)
    # The most critical "Go/No-Go" metric.
    print("\n1. Augmented Dickey-Fuller (ADF) Test")
    adf_result = adfuller(spread)
    adf_stat = adf_result[0]
    p_value = adf_result[1]
    
    print(f"   ADF Statistic: {adf_stat:.4f}")
    print(f"   P-Value:       {p_value:.6f}")
    
    if p_value < 0.05:
        print("   >> [PASS] Spread is STATIONARY (It Mean Reverts).")
    else:
        print("   >> [FAIL] Spread is NON-STATIONARY (Random Walk).")
        print("      Action: Do not trade this. It will blow up.")

    # 3. HALF-LIFE CALCULATION
    # How long do we hold the trade?
    # Formula: d(Spread) = -lambda * (Spread_lag - Mean)
    print("\n2. Half-Life Analysis")
    spread_lag = spread.shift(1)
    spread_ret = spread - spread_lag
    spread_lag = spread_lag.iloc[1:]
    spread_ret = spread_ret.iloc[1:]
    
    # Run OLS Regression
    model = sm.OLS(spread_ret, sm.add_constant(spread_lag))
    res = model.fit()
    lambda_param = res.params.iloc[1] # The slope coefficient
    
    if lambda_param >= 0:
        print("   >> [ERROR] Spread is diverting (Explosive). Half-Life infinite.")
    else:
        half_life = -np.log(2) / lambda_param
        print(f"   Lambda (Mean Reversion Speed): {lambda_param:.4f}")
        print(f"   Half-Life: {half_life:.2f} Bars (Approx {half_life*15:.0f} Minutes)")
        
        if half_life < 100:
            print("   >> [PASS] Fast reversion. Good for intraday/swing.")
        else:
            print("   >> [WARNING] Slow reversion. Beware of holding costs.")

    # 4. HURST EXPONENT
    print("\n3. Hurst Exponent")
    hurst = calculate_hurst(spread.values)
    print(f"   Hurst (H): {hurst:.4f}")
    
    if hurst < 0.5:
        print(f"   >> [PASS] Strong Mean Reverting Signature (Distance from 0.5: {0.5 - hurst:.2f})")
    elif hurst == 0.5:
        print("   >> [FAIL] Pure Random Walk.")
    else:
        print("   >> [FAIL] Trending Behavior. Do not trade mean reversion.")

    print("\n---------------------------------------")
    if p_value < 0.05 and hurst < 0.5:
        print("VERDICT: STRATEGY IS VIABLE. Proceed to Phase 3 (Backtest).")
    else:
        print("VERDICT: STRATEGY FAILED. Do not risk money.")

if __name__ == "__main__":
    analyze_spread()