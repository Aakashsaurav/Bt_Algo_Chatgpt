"""
Download lists from Upstox website for getting instrument list from instrument symbol
Link for detail documents: https://upstox.com/developer/api-documentation/instruments
"""
import os
import json
import gzip
import requests
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime

complete_instru_list = 'https://assets.upstox.com/market-quote/instruments/exchange/complete.json.gz'

# Data directory for storing downloaded files
DATA_DIR = Path(__file__).parent / 'data'
DATA_DIR.mkdir(exist_ok=True)
INSTRUMENT_DATA_FILE = DATA_DIR / 'complete_instru_list.json'


def download_and_save_instrument_list(force_download: bool = False) -> list:
    """
    Download instrument list from Upstox URL and save locally.
    Check local cache first before downloading.
    Re-download if the file was last modified before today's 7 AM.
    
    Args:
        force_download (bool): If True, download even if local file exists
        
    Returns:
        list: Parsed instrument data
    """
    # Check if local file exists and if it's recent enough
    if INSTRUMENT_DATA_FILE.exists() and not force_download:
        # Get file's modification time
        file_mtime = datetime.fromtimestamp(INSTRUMENT_DATA_FILE.stat().st_mtime)
        
        # Get today's 7 AM in the same timezone as file's mtime
        today_7am = datetime.today().replace(hour=7, minute=0, second=0, microsecond=0)
        
        # If file was modified after today's 7 AM, use cached version
        if file_mtime >= today_7am:
            print(f"Loading instrument data from local cache: {INSTRUMENT_DATA_FILE}")
            with open(INSTRUMENT_DATA_FILE, 'r') as f:
                return json.load(f)
        else:
            print(f"File last modified at {file_mtime}, which is before today's 7 AM. Re-downloading...")
    
    print(f"Downloading instrument list from: {complete_instru_list}")
    try:
        # Download the compressed file
        response = requests.get(complete_instru_list, timeout=30)
        response.raise_for_status()
        
        # Decompress and parse
        decompressed_data = gzip.decompress(response.content)
        instrument_data = json.loads(decompressed_data.decode('utf-8'))
        
        # Save to local file
        with open(INSTRUMENT_DATA_FILE, 'w') as f:
            json.dump(instrument_data, f, indent=2)
        
        print(f"Instrument list downloaded and saved to: {INSTRUMENT_DATA_FILE}")
        return instrument_data
        
    except Exception as e:
        print(f"Error downloading instrument list: {e}")
        # If download fails and local cache exists, use it
        if INSTRUMENT_DATA_FILE.exists():
            print("Using local cache as fallback")
            with open(INSTRUMENT_DATA_FILE, 'r') as f:
                return json.load(f)
        raise

def get_instrument_key_improved(
    instrument_type: str,
    exchange: str,
    trading_symbol: str,
    option_type: Optional[str] = None,
    expiry: Optional[str] = None,
    strike: Optional[float] = None
) -> str:
    """
    Improved version of get_instrument_key with proper segment routing and filtering.
    
    Supports all instrument types:
    - EQUITY: Equities (NSE_EQ, BSE_EQ)
    - INDEX: Indices (NSE_INDEX, BSE_INDEX)
    - FUTSTK: Stock Futures (NSE_FO, BSE_FO)
    - FUTIDX: Index Futures (NSE_FO, BSE_FO)
    - FUTCOM: Commodity Futures (MCX_FO, NSE_COM)
    - FUTCUR: Currency Futures (NCD_FO, BCD_FO)
    - FUTIRT: Interest Rate Futures (BCD_FO)
    - OPTSTK: Stock Options (NSE_FO, BSE_FO)
    - OPTIDX: Index Options (NSE_FO, BSE_FO)
    - OPTCOM: Commodity Options (NSE_COM, MCX_FO)
    - OPTCUR: Currency Options (NCD_FO, BCD_FO)
    - OPTIRD: Interest Rate Options (BCD_FO)
    
    Args:
        instrument_type (str): Type of instrument (case-insensitive)
        exchange (str): Exchange - NSE, BSE, MCX (case-insensitive)
        trading_symbol (str): Trading symbol or underlying symbol (case-insensitive)
        option_type (str): For options - CE or PE (case-insensitive)
        expiry (str): For options/futures - date format (DDMONYY, e.g., 24FEB26)
        strike (float): For options - strike price
        
    Returns:
        str: Instrument key
        
    Raises:
        ValueError: If required parameters are missing or instrument not found
    """
    
    # Segment search strategy mapping
    segment_search_strategy = {
        'EQUITY': [
            {'segments': ['NSE_EQ', 'BSE_EQ'], 'data_instr_type': None, 'asset_type': None}
        ],
        'INDEX': [
            {'segments': ['NSE_INDEX', 'BSE_INDEX'], 'data_instr_type': 'INDEX', 'asset_type': None}
        ],
        'FUTSTK': [
            {'segments': ['NSE_FO', 'BSE_FO'], 'data_instr_type': 'FUT', 'asset_type': 'EQUITY'}
        ],
        'FUTIDX': [
            {'segments': ['NSE_FO', 'BSE_FO'], 'data_instr_type': 'FUT', 'asset_type': 'INDEX'}
        ],
        'FUTCOM': [
            {'segments': ['MCX_FO', 'NSE_COM'], 'data_instr_type': 'FUT', 'asset_type': 'COM'}
        ],
        'FUTCUR': [
            {'segments': ['NCD_FO', 'BCD_FO'], 'data_instr_type': 'FUT', 'asset_type': 'CUR'}
        ],
        'FUTIRT': [
            {'segments': ['BCD_FO'], 'data_instr_type': 'FUT', 'asset_type': 'IRD'}
        ],
        'OPTSTK': [
            {'segments': ['NSE_FO', 'BSE_FO'], 'data_instr_type': ['CE', 'PE'], 'asset_type': 'EQUITY'}
        ],
        'OPTIDX': [
            {'segments': ['NSE_FO', 'BSE_FO'], 'data_instr_type': ['CE', 'PE'], 'asset_type': 'INDEX'}
        ],
        'OPTCOM': [
            {'segments': ['NSE_COM', 'MCX_FO'], 'data_instr_type': ['CE', 'PE'], 'asset_type': 'COM'}
        ],
        'OPTCUR': [
            {'segments': ['NCD_FO', 'BCD_FO'], 'data_instr_type': ['CE', 'PE'], 'asset_type': 'CUR'}
        ],
        'OPTIRD': [
            {'segments': ['BCD_FO'], 'data_instr_type': ['CE', 'PE'], 'asset_type': 'IRD'}
        ]
    }
    
    # Segment to valid exchanges mapping (handles special cases like NCD_FO, BCD_FO)
    segment_exchange_map = {
        'NSE_EQ': 'NSE', 'BSE_EQ': 'BSE',
        'NSE_INDEX': 'NSE', 'BSE_INDEX': 'BSE',
        'NSE_FO': 'NSE', 'BSE_FO': 'BSE',
        'MCX_FO': 'MCX',
        'NSE_COM': 'NSE',
        'NCD_FO': 'NSE',  # Special case: segment=NCD_FO but exchange=NSE
        'BCD_FO': 'BSE'   # Special case: segment=BCD_FO but exchange=BSE
    }
    
    # Download/load instrument data
    instrument_data = download_and_save_instrument_list()
    
    # Normalize inputs
    instrument_type = instrument_type.upper().strip()
    exchange = exchange.upper().strip()
    trading_symbol = trading_symbol.upper().strip()
    
    if option_type:
        option_type = option_type.upper().strip()
    if expiry:
        expiry = expiry.upper().strip()
    if strike is not None:
        strike = float(strike)
    
    # Validate instrument type
    if instrument_type not in segment_search_strategy:
        raise ValueError(
            f"Unknown instrument type: {instrument_type}. "
            f"Supported types: {', '.join(segment_search_strategy.keys())}"
        )
    
    # Validate required parameters for options and futures
    if instrument_type in ['OPTSTK', 'OPTIDX', 'OPTCUR', 'OPTCOM', 'OPTIRT']:
        if not option_type or not expiry or strike is None:
            raise ValueError(
                f"For {instrument_type}, option_type, expiry, and strike are required. "
                f"Received: option_type={option_type}, expiry={expiry}, strike={strike}"
            )
    
    if instrument_type in ['FUTSTK', 'FUTIDX', 'FUTCOM', 'FUTCUR', 'FUTIRT']:
        if not expiry:
            raise ValueError(f"Expiry is required for {instrument_type}")
    
    # Get search strategy for this instrument type
    search_strategies = segment_search_strategy[instrument_type]
    
    # Helper function to convert expiry format DDMONYY to timestamp range
    def get_expiry_timestamp_range(expiry_str: str):
        try:
            date_obj = datetime.strptime(expiry_str, '%d%b%y')
            timestamp_ms = int(date_obj.timestamp() * 1000)
            return timestamp_ms - 3600000, timestamp_ms + 86400000  # 1 hour before to 24 hours after
        except ValueError:
            return None, None
    
    # Search across all segments in the strategy
    for strategy in search_strategies:
        segments_to_search = strategy['segments']
        data_instr_types = strategy['data_instr_type']
        asset_type_filter = strategy['asset_type']
        
        # Normalize data_instr_types to list for consistent handling
        if data_instr_types is None:
            data_instr_types = [None]  # No filtering on instrument type
        elif isinstance(data_instr_types, str):
            data_instr_types = [data_instr_types]
        elif not isinstance(data_instr_types, list):
            data_instr_types = [data_instr_types]
        
        for instrument in instrument_data:
            # Filter by segment
            if instrument.get('segment') not in segments_to_search:
                continue
            
            # Verify exchange matches the expected exchange for this segment
            expected_exchange = segment_exchange_map.get(instrument.get('segment'))
            if expected_exchange != exchange:
                continue
            
            # Filter by instrument type if specified
            instr_type = instrument.get('instrument_type', '').upper()
            if data_instr_types != [None]:
                if instr_type not in data_instr_types:
                    continue
            
            # Filter by asset_type if specified
            if asset_type_filter:
                if instrument.get('asset_type') != asset_type_filter:
                    continue
            
            # Handle EQUITY and INDEX instruments (no expiry or strike)
            if instrument_type in ['EQUITY', 'INDEX']:
                if instrument.get('trading_symbol', '').upper() == trading_symbol:
                    return instrument.get('instrument_key', '')
            
            # Handle FUTURES instruments
            elif instrument_type in ['FUTSTK', 'FUTIDX', 'FUTCOM', 'FUTCUR', 'FUTIRT']:
                # Match on asset symbol
                asset_sym = instrument.get('asset_symbol', '').upper()
                instr_tr_sym = instrument.get('trading_symbol', '').upper()
                
                # Exact match on asset_symbol first
                if trading_symbol != asset_sym:
                    continue
                
                # Check expiry
                exp_min, exp_max = get_expiry_timestamp_range(expiry)
                if exp_min is None:
                    raise ValueError(
                        f"Invalid expiry format: {expiry}. Use format: DDMONYY (e.g., 24FEB26)"
                    )
                
                instr_expiry = instrument.get('expiry', 0)
                if isinstance(instr_expiry, (int, float)):
                    if exp_min <= instr_expiry <= exp_max:
                        return instrument.get('instrument_key', '')
            
            # Handle OPTIONS instruments
            elif instrument_type in ['OPTSTK', 'OPTIDX', 'OPTCOM', 'OPTCUR', 'OPTIRD']:
                # Check option_type (CE/PE) - stored in instrument_type field in the data
                instr_option_type = instrument.get('instrument_type', '').upper()
                if instr_option_type != option_type:
                    continue
                
                # Check asset symbol
                asset_sym = instrument.get('asset_symbol', '').upper()
                if trading_symbol != asset_sym:
                    continue
                
                # Check strike price (with floating point tolerance)
                strike_price = instrument.get('strike_price', 0)
                if abs(float(strike_price) - float(strike)) > 0.01:
                    continue
                
                # Check expiry
                exp_min, exp_max = get_expiry_timestamp_range(expiry)
                if exp_min is None:
                    raise ValueError(
                        f"Invalid expiry format: {expiry}. Use format: DDMONYY (e.g., 24FEB26)"
                    )
                
                instr_expiry = instrument.get('expiry', 0)
                if isinstance(instr_expiry, (int, float)):
                    if exp_min <= instr_expiry <= exp_max:
                        return instrument.get('instrument_key', '')
    
    # If no instrument found, provide detailed error message
    searched_segments = []
    for strategy in search_strategies:
        searched_segments.extend(strategy['segments'])
    
    raise ValueError(
        f"No {instrument_type} found for {trading_symbol} on {exchange}. "
        f"Searched segments: {searched_segments}. "
        f"Additional filters: expiry={expiry}, strike={strike}, option_type={option_type}"
    )

'''
# Example usage and test functions
if __name__ == "__main__":
    # Examples of how to use get_instrument_key_improved()
    try:
        print("=" * 60)
        print("FUTURES EXAMPLES")
        print("=" * 60)
        
        # Example 1: Stock Futures
        print("\nExample 1: NSE Stock Futures")
        key = get_instrument_key_improved(
            instrument_type="FUTSTK",
            exchange="NSE",
            trading_symbol="RELIANCE",
            expiry="30MAR26"
        )
        print(f"RELIANCE Futures (30 MAR 26): {key}\n")
        
        # Example 2: Index Futures
        print("Example 2: NSE Index Futures")
        key = get_instrument_key_improved(
            instrument_type="FUTIDX",
            exchange="NSE",
            trading_symbol="BANKNIFTY",
            expiry="30MAR26"
        )
        print(f"BANKNIFTY Futures (30 MAR 26): {key}\n")
        
        # Example 3: Commodity Futures
        print("Example 3: MCX Commodity Futures")
        key = get_instrument_key_improved(
            instrument_type="FUTCOM",
            exchange="MCX",
            trading_symbol="GOLDTEN",
            expiry="27FEB26"
        )
        print(f"GOLDTEN Futures (27 FEB 26): {key}\n")
        
        print("=" * 60)
        print("OPTIONS EXAMPLES")
        print("=" * 60)
        
        # Example 4: Stock Options - Call
        print("\nExample 4: NSE Stock Call Option")
        key = get_instrument_key_improved(
            instrument_type="OPTSTK",
            exchange="NSE",
            trading_symbol="INFY",
            option_type="CE",
            expiry="24FEB26",
            strike=1200
        )
        print(f"INFY Call (24 FEB 26, Strike 1200): {key}\n")
        
        # Example 5: Stock Options - Put
        print("Example 5: NSE Stock Put Option")
        key = get_instrument_key_improved(
            instrument_type="OPTSTK",
            exchange="NSE",
            trading_symbol="INFY",
            option_type="PE",
            expiry="24FEB26",
            strike=1200
        )
        print(f"INFY Put (24 FEB 26, Strike 1200): {key}\n")
        
        # Example 6: Index Options
        print("Example 6: NSE Index Call Option")
        key = get_instrument_key_improved(
            instrument_type="OPTIDX",
            exchange="NSE",
            trading_symbol="NIFTY",
            option_type="CE",
            expiry="24FEB26",
            strike=27000
        )
        print(f"NIFTY Call (24 FEB 26, Strike 27000): {key}\n")
        
        # Example 7: Commodity Options
        print("Example 7: MCX Commodity Call Option")
        key = get_instrument_key_improved(
            instrument_type="OPTCOM",
            exchange="MCX",
            trading_symbol="GOLD",
            option_type="CE",
            expiry="27FEB26",
            strike=118300
        )
        print(f"GOLD Call (27 FEB 26, Strike 118300): {key}\n")
        
    except Exception as e:
        print(f"Error: {e}")
'''