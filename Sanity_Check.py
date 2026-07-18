import pandas as pd
import numpy as np

# --- CONFIGURATION ---
INPUT_FILE = "copper_arb_final.csv"

def run_sanity_check():
    print("--- [ PHASE 1.5: DATA SANITY CHECK ] ---\n")
    
    # 1. Load the Data
    try:
        df = pd.read_csv(INPUT_FILE, index_col=0, parse_dates=True)
        print(f"[INFO] Loaded {len(df)} synced bars.")
    except FileNotFoundError:
        print(f"[CRITICAL] Could not find {INPUT_FILE}. Run Final_Data.py first!")
        return

    if df.empty:
        print("[CRITICAL] Dataframe is empty.")
        return

    # 2. THE CORRELATION TEST (Apples to Apples?)
    # We compare MCX Close vs. The "Fair Price" (which is COMEX converted to INR)
    corr = df['mcx_close'].corr(df['fair_price'])
    
    print(f"1. Correlation (MCX vs Fair Price): {corr:.4f}")
    if corr > 0.95:
        print("   >> [PASS] Excellent. Instruments are tightly coupled.")
    elif corr > 0.90:
        print("   >> [PASS] Good. Acceptable for arbitrage.")
    elif corr > 0.80:
        print("   >> [WARNING] Correlation is weak. Check Expiry months.")
    else:
        print("   >> [FAIL] Correlation is broken. Do NOT proceed.")
        print("      Likely Cause: Timezone Mismatch (comparing 9am to 4am).")

    # 3. THE SPREAD REALITY TEST (Physics Check)
    mean_spread = df['spread'].mean()
    std_spread = df['spread'].std()
    mcx_price = df['mcx_close'].mean()
    
    print(f"\n2. Spread Statistics")
    print(f"   Avg MCX Price: ₹{mcx_price:.2f}")
    print(f"   Avg Spread:    ₹{mean_spread:.2f}")
    print(f"   Spread StdDev: ₹{std_spread:.2f}")
    
    # Heuristic: Spread shouldn't be > 5% of the asset price usually
    if abs(mean_spread) > (mcx_price * 0.05):
        print(f"   >> [WARNING] Spread is massive ({mean_spread:.2f}).")
        print("      Check: Did you double-count GST? Or use the wrong Lbs->Kg factor?")
    else:
        print("   >> [PASS] Spread magnitude looks realistic.")

    # 4. THE TIMEZONE / LIQUIDITY CHECK
    # We check how many times the spread didn't move (Stale Data)
    df['spread_change'] = df['spread'].diff()
    zeros = (df['spread_change'] == 0).sum()
    percent_stale = (zeros / len(df)) * 100
    
    print(f"\n3. Liquidity/Sync Check")
    print(f"   Stale Bars (No spread movement): {percent_stale:.2f}%")
    
    if percent_stale > 30:
        print("   >> [WARNING] High % of stale data.")
        print("      Cause: One market might be closed while the other is open.")
        print("      Action: Check your Timezone logic in Final_Data.py.")
    else:
        print("   >> [PASS] Data looks alive and liquid.")

    print("\n---------------------------------------")
    if corr > 0.9 and abs(mean_spread) < 50:
        print("RESULT: GREEN LIGHT. Proceed to Quant Analysis (Phase 2).")
    else:
        print("RESULT: RED LIGHT. Fix Data Issues before Math.")

if __name__ == "__main__":
    run_sanity_check()