import pandas as pd
import numpy as np
import os

# --- CONFIGURATION ---
PATH_MCX = "MCX_data.csv"
PATH_COMEX = "Comex_data.csv"
PATH_USD = "USD_INR.csv"
OUTPUT_FILE = "copper_arb_final.csv"

DUTY = 0.025          # 2.5% Import Duty + Cess
LBS_TO_KG = 2.20462   # Conversion factor

class CopperDataLoader:
    
    def clean_number(self, x):
        """Helper to turn '1,336.00' (str) into 1336.0 (float)"""
        if isinstance(x, str):
            x = x.replace(',', '').strip()
        try:
            return float(x)
        except:
            return np.nan

    def load_smart_csv(self, filepath, col_prefix):
        print(f"[INFO] Loading {col_prefix} Data: {filepath}")
        if not os.path.exists(filepath):
            print(f"[CRITICAL] File not found: {filepath}")
            return pd.DataFrame()

        # 1. DETECT HEADER ROW
        start_row = 0
        try:
            with open(filepath, 'r') as f:
                lines = [f.readline() for _ in range(20)]
            for i, line in enumerate(lines):
                line_upper = line.upper()
                if ("EXCHANGE DATE" in line_upper) or ("CLOSE" in line_upper and "OPEN" in line_upper) or ("BID" in line_upper and "ASK" in line_upper):
                    start_row = i
                    print(f"   >> Found Header at Line {i}")
                    break
        except Exception as e:
            print(f"   >> Error sniffing header: {e}")

        # 2. LOAD DATA
        try:
            df = pd.read_csv(filepath, header=start_row, engine='python')
        except Exception as e:
            print(f"[ERROR] Pandas load crashed: {e}")
            return pd.DataFrame()

        # 3. SMART RENAMING
        df.columns = [str(c).strip().upper() for c in df.columns]
        
        # Handle Duplicate Date/Time Columns
        if "EXCHANGE DATE" in df.columns:
            df.rename(columns={"EXCHANGE DATE": "date"}, inplace=True)
            if "LOCAL DATE" in df.columns: df.drop(columns=["LOCAL DATE"], inplace=True)
        elif "LOCAL DATE" in df.columns:
            df.rename(columns={"LOCAL DATE": "date"}, inplace=True)
            
        if "EXCHANGE TIME" in df.columns:
            df.rename(columns={"EXCHANGE TIME": "time"}, inplace=True)
            if "LOCAL TIME" in df.columns: df.drop(columns=["LOCAL TIME"], inplace=True)
        elif "LOCAL TIME" in df.columns:
            df.rename(columns={"LOCAL TIME": "time"}, inplace=True)

        # Standard Map
        rename_map = {
            "<DTYYYYMMDD>": "date", "DATE": "date",
            "<TIME>": "time", "TIME": "time",
            "CLOSE": "close", "<CLOSE>": "close",
            "BID": "bid", "ASK": "ask",
            "VOL": "volume", "VOLUME": "volume"
        }
        df.rename(columns=rename_map, inplace=True)

        # 4. SANITIZE NUMBERS (The Fix)
        # We iterate through columns that should be numeric and strip commas
        cols_to_fix = ['close', 'bid', 'ask', 'volume']
        for col in cols_to_fix:
            if col in df.columns:
                # Apply the cleaner function to the whole column
                df[col] = df[col].apply(self.clean_number)

        # 5. HANDLE USD_INR
        if 'close' not in df.columns:
            if 'bid' in df.columns and 'ask' in df.columns:
                print(f"   >> [NOTE] Calculating Midpoint Price...")
                df['close'] = (df['bid'] + df['ask']) / 2
            elif 'bid' in df.columns:
                df['close'] = df['bid']
            else:
                print(f"[ERROR] No price data in {filepath}")
                return pd.DataFrame()

        # 6. DATE PARSING
        try:
            if 'time' in df.columns:
                time_str = df['date'].astype(str) + ' ' + df['time'].astype(str)
                df['timestamp'] = pd.to_datetime(time_str, dayfirst=True, errors='coerce')
            else:
                df['timestamp'] = pd.to_datetime(df['date'], dayfirst=True, errors='coerce')

            df.dropna(subset=['timestamp', 'close'], inplace=True)
            df.set_index('timestamp', inplace=True)
            df.sort_index(inplace=True)
            
            # Timezone
            if df.index.tz is None:
                if col_prefix == 'mcx':
                    df.index = df.index.tz_localize('Asia/Kolkata')
                else:
                    df.index = df.index.tz_localize('UTC').tz_convert('Asia/Kolkata')

            clean_df = df[['close']].copy()
            clean_df.columns = [f'{col_prefix}_close']
            
            if 'volume' in df.columns and col_prefix == 'mcx':
                clean_df['mcx_vol'] = df['volume']
                
            return clean_df

        except Exception as e:
            print(f"[CRITICAL] Date parsing failed for {col_prefix}: {e}")
            return pd.DataFrame()

    def synchronize_and_process(self, df_mcx, df_comex, df_usd):
        print("\n[INFO] Synchronizing 3 Datasets...")
        
        # 1. Union Join
        df_sync = df_mcx.join(df_comex, how='outer')
        df_sync = df_sync.join(df_usd, how='outer')
        
        # 2. Forward Fill
        df_sync.fillna(method='ffill', inplace=True)
        df_sync.dropna(inplace=True)
        
        # 3. Resample
        print("[INFO] Resampling to 15-Minute Bars...")
        resample_dict = {'mcx_close': 'last', 'comex_close': 'last', 'usdinr_close': 'last'}
        if 'mcx_vol' in df_sync.columns: resample_dict['mcx_vol'] = 'sum'
            
        df_15m = df_sync.resample('15min', label='right', closed='right').agg(resample_dict)
        df_15m.dropna(inplace=True)
        
        # 4. Spread Calculation
        print("[INFO] Calculating Spread...")
        # Ensure all inputs are float before math (Final Safety Check)
        df_15m = df_15m.astype(float)
        
        df_15m['fair_price'] = (df_15m['comex_close'] * LBS_TO_KG) * df_15m['usdinr_close'] * (1 + DUTY)
        df_15m['spread'] = df_15m['mcx_close'] - df_15m['fair_price']
        
        return df_15m

if __name__ == "__main__":
    loader = CopperDataLoader()
    
    df_mcx = loader.load_smart_csv(PATH_MCX, "mcx")
    df_comex = loader.load_smart_csv(PATH_COMEX, "comex")
    df_usd = loader.load_smart_csv(PATH_USD, "usdinr")
    
    if not df_mcx.empty and not df_comex.empty and not df_usd.empty:
        final_df = loader.synchronize_and_process(df_mcx, df_comex, df_usd)
        final_df.to_csv(OUTPUT_FILE)
        print(f"\n[SUCCESS] Saved {len(final_df)} bars to {OUTPUT_FILE}")
        print(final_df.tail())
    else:
        print("\n[FAIL] One or more datasets could not be loaded.")