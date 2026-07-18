import pandas as pd
import requests
from datetime import datetime, timedelta
from kiteconnect import KiteConnect
import os

# --- CONFIGURATION ---
  # Replace this
KITE_API_KEY = "u1uzj44hvv3twhmk"          # Replace this
MCX_SYMBOL_TOKEN = "122154759"                   # REPLACE with real MCX Copper Token (e.g., COPPER FUT)                    # MetalPriceAPI symbol for Copper

path_to_comex_file = "Comex_data.csv" 
path_to_usdinr_file = "USD_INR.csv"
MCX_CACHE_FILE = "mcx_cache_1min.csv"
from_date = '2025-11-01'
to_date = datetime.now().strftime('%Y-%m-%d')

DUTY = 0.025          # 2.5% Import Duty + Cess
LBS_TO_KG = 2.20462

class CopperDataLoader:
    

    def __init__(self):
        self.kite = None # Delay initialization until needed

    def _init_kite(self):
        """Loads access token only if we actually need to download data."""
        try:
            with open("access_token.txt", "r") as f:
                access_token = f.read().strip()
            kite = KiteConnect(api_key=KITE_API_KEY)
            kite.set_access_token(access_token)
            print(">> Kite Session Loaded.")
            return kite
        except FileNotFoundError:
            print("!! ERROR: access_token.txt not found. Cannot fetch new data.")
            return None

    def fetch_mcx_copper(self, token, start_date, end_date):
        """
        SMART FETCH: Checks cache first. 
        If missing, loops through dates in 30-day chunks to bypass Kite's 60-day limit.
        """
        # 1. CHECK CACHE
        if os.path.exists(MCX_CACHE_FILE):
            print(f"[CACHE] Found local file '{MCX_CACHE_FILE}'. Loading...")
            try:
                df = pd.read_csv(MCX_CACHE_FILE)
                if 'date' in df.columns:
                    df['date'] = pd.to_datetime(df['date'])
                    df.set_index('date', inplace=True)
                
                # Ensure Timezone
                if df.index.tz is None:
                    df.index = df.index.tz_localize('Asia/Kolkata')
                else:
                    df.index = df.index.tz_convert('Asia/Kolkata')
                    
                print(f"[CACHE] Loaded {len(df)} bars from disk.")
                return df[['close', 'volume']]
            except Exception as e:
                print(f"[CACHE] Error reading cache: {e}. Re-downloading...")

        # 2. INITIALIZE KITE
        print(f"[DOWNLOAD] Cache not found. Connecting to Kite API...")
        self.kite = self._init_kite()
        if not self.kite:
            print("[CRITICAL] Could not connect to Kite. Aborting.")
            return pd.DataFrame()

        # 3. LOOPING LOGIC (The Fix)
        # Convert strings to datetime objects if needed
        dt_start = pd.to_datetime(start_date)
        dt_end = pd.to_datetime(end_date)
        
        all_dfs = []
        current_start = dt_start

        print(f"[INFO] Fetching data from {dt_start.date()} to {dt_end.date()} in chunks...")

        while current_start < dt_end:
            # We take 30 days at a time to be safe (limit is 60)
            current_end = current_start + timedelta(days=30)
            if current_end > dt_end:
                current_end = dt_end

            print(f"   >> Fetching: {current_start.date()} to {current_end.date()}")
            
            try:
                records = self.kite.historical_data(
                    token, 
                    current_start.strftime('%Y-%m-%d'), 
                    current_end.strftime('%Y-%m-%d'), 
                    interval='minute'
                )
                if records:
                    chunk_df = pd.DataFrame(records)
                    all_dfs.append(chunk_df)
            except Exception as e:
                print(f"   !! [ERROR] Chunk failed: {e}")
            
            # Move to next chunk
            current_start = current_end + timedelta(days=1) # Avoid overlap

        # 4. MERGE & SAVE
        if not all_dfs:
            print("[ERROR] No data fetched from API.")
            return pd.DataFrame()

        final_df = pd.concat(all_dfs)
        
        # Deduplicate just in case
        final_df.drop_duplicates(subset=['date'], inplace=True)
        
        # Process
        final_df['date'] = pd.to_datetime(final_df['date'])
        if final_df['date'].dt.tz is None:
            final_df['date'] = final_df['date'].dt.tz_localize('Asia/Kolkata')
        else:
            final_df['date'] = final_df['date'].dt.tz_convert('Asia/Kolkata')
        
        final_df.set_index('date', inplace=True)
        final_df.sort_index(inplace=True)

        print(f"[SAVE] Saving {len(final_df)} bars to {MCX_CACHE_FILE}...")
        final_df.to_csv(MCX_CACHE_FILE)

        return final_df[['close', 'volume']]

    def load_csv_data(self, filepath, col_name_prefix):
        """Generic loader with auto-encoding detection."""
        print(f"[INFO] Loading {col_name_prefix} Data: {filepath}")
        if not os.path.exists(filepath):
            print(f"[ERROR] File not found: {filepath}")
            return pd.DataFrame()

        # TRY READING WITH DIFFERENT ENCODINGS
        try:
            # Standard attempt
            df = pd.read_csv(filepath)
        except UnicodeDecodeError:
            try:
                print(f"[WARN] UTF-8 failed. Trying 'utf-16' (Common for LSEG/Metastock)...")
                df = pd.read_csv(filepath, encoding='utf-16', sep='\t') # LSEG often uses Tab separation with UTF-16
            except:
                print(f"[WARN] UTF-16 failed. Trying 'ISO-8859-1' (Windows Excel)...")
                df = pd.read_csv(filepath, encoding='ISO-8859-1')

        # Header Cleaning
        rename_map = {
                "<TICKER>": "ticker",
                "<DTYYYYMMDD>": "date",
                "<TIME>": "time",
                "<OPEN>": "open",
                "<HIGH>": "high",
                "<LOW>": "low",
                "<CLOSE>": "close",
                "<VOL>": "volume",
                "<OPENINT>": "open_interest"}

        # Normalize column names to upper case to match mapping above
        df.columns = [c.upper() for c in df.columns] 
        df.rename(columns=rename_map, inplace=True)
        
        # Timestamp Construction
        try:
            if 'date' in df.columns and 'time' in df.columns:
                # Convert 20240101 integers to string if necessary
                df['date'] = df['date'].astype(str)
                # Sometimes LSEG time is 900 (9:00) or 143000. Pad it.
                df['timestamp'] = pd.to_datetime(df['date'] + ' ' + df['time'].astype(str))
            elif 'date' in df.columns:
                df['timestamp'] = pd.to_datetime(df['date'].astype(str))
        except Exception as e:
            print(f"[CRITICAL] Date parsing failed: {e}")
            return pd.DataFrame()
        
        df.set_index('timestamp', inplace=True)
        
        # Timezone Handling
        if df.index.tz is None:
            df.index = df.index.tz_localize('UTC')
        df.index = df.index.tz_convert('Asia/Kolkata')
        
        # Select/Rename
        clean_df = df[['close']].copy()
        clean_df.columns = [f'{col_name_prefix}_close']
        
        return clean_df
    
    def synchronize_and_process(self, df_mcx, df_comex, df_usd):
        """Chan-Style Synchronization (3-Way)"""
        print("[INFO] Synchronizing 3 Datasets (Union + Forward Fill)...")
        
        # Standardize Names
        df_mcx = df_mcx.copy()
        df_mcx.columns = ['mcx_close', 'mcx_vol']
        
        # 1. Outer Join
        df_sync = df_mcx.join(df_comex, how='outer')
        df_sync = df_sync.join(df_usd, how='outer')
        
        # 2. Forward Fill
        df_sync.fillna(method='ffill', inplace=True)
        df_sync.dropna(inplace=True)
        
        # 3. Resample (15 Min)
        print("[INFO] Resampling to 15-Minute Bars...")
        df_15m = df_sync.resample('15min', label='right', closed='right').agg({
            'mcx_close': 'last',
            'comex_close': 'last',
            'usdinr_close': 'last',
            'mcx_vol': 'sum' 
        })
        df_15m.dropna(inplace=True)
        
        # 4. Spread Calculation
        print("[INFO] Calculating Arbitrage Spread...")
        df_15m['fair_price'] = (df_15m['comex_close'] * LBS_TO_KG) * df_15m['usdinr_close'] * (1 + DUTY)
        df_15m['spread'] = df_15m['mcx_close'] - df_15m['fair_price']
        
        return df_15m

# --- MAIN BLOCK ---
if __name__ == "__main__":
    loader = CopperDataLoader()
    
    # 1. Load Data (Will use Cache if available)
    df_mcx = loader.fetch_mcx_copper(MCX_SYMBOL_TOKEN, from_date, to_date)
    
    # 2. Load Others
    df_comex = loader.load_csv_data(path_to_comex_file, "comex")
    df_usd = loader.load_csv_data(path_to_usdinr_file, "usdinr")
    
    # 3. Process
    if df_mcx.empty or df_comex.empty or df_usd.empty:
        print("[CRITICAL] Missing Data. Fix files/token and retry.")
    else:
        final_df = loader.synchronize_and_process(df_mcx, df_comex, df_usd)
        
        # 4. Save Final Output
        output_file = "copper_arb_final.csv"
        final_df.to_csv(output_file)
        print(f"\n[SUCCESS] Saved {len(final_df)} bars to {output_file}")
        print(final_df[['mcx_close', 'usdinr_close', 'spread']].tail())


