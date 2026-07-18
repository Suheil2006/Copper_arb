# COMEX-MCX Copper Statistical Arbitrage

Python framework for backtesting cross-exchange statistical arbitrage between COMEX and MCX copper futures using minute-level data. The codebase handles USD-INR currency normalization, Panama stitching for continuous contract rollovers, and mean-reversion signal generation.

## ⚙️ Core Architecture

This repository is structured to separate data processing, statistical validation, and trade execution to prevent forward-looking biases.

*   **`Final_Data.py`**: Ingests raw minute-level CSVs, handles missing timestamps, and normalizes COMEX pricing (USD/lb) against MCX pricing (INR/kg) using FX spot data.
*   **`Rolling_check.py`**: Implements price back-adjustment (Panama stitching) for contract rollovers to eliminate artificial gaps during expiry transitions.
*   **`Data_Half_Life.py`**: Calculates the Ornstein-Uhlenbeck half-life of the spread to dynamically optimize rolling lookback windows and determine the expected holding period of trades.
*   **`Quant_Analysis.py`**: Generates rolling z-scores, tracks spread deviations, and defines entry/exit thresholds based on historical volatility.
*   **`Sanity_Check.py`**: Validates data integrity, tests for look-ahead bias, and filters out non-tradeable spread anomalies caused by exchange maintenance windows (e.g., 03:45–04:30 AM IST).
*   **`Backtest.py`** & **`More_backtest.py`**: Execution engines that simulate trades over historical data, factoring in transaction costs, slippage, and cross-exchange operating hours.

## 📊 Data Requirements

The backtester requires minute-level data with the following structure:
*   **COMEX Copper**: First-month continuous (`HGc1` or equivalent).
*   **MCX Copper**: Standard 2.5MT contract, stitched programmatically.
*   **USDINR**: Spot or continuous futures for real-time currency conversion.

*(Note: Raw data files like `Comex_data.numbers` are excluded from version control due to size and licensing constraints).*

## Quick Start

1. Clone the repository and install dependencies:
   ```bash
   pip install pandas numpy statsmodels matplotlib
