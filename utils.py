import requests
import pandas as pd
import streamlit as st

BASE_URL = "https://api.openf1.org/v1"


def get_pit_loss(session_key):
    # Deprecated: Logic moved to F1Intelligence.calculate_pit_loss
    return 20.0 

def fetch_f1_endpoint(endpoint, **kwargs):
    """Fetches data from any OpenF1 endpoint and returns a DataFrame.
    
    Args:
        endpoint (str): The API endpoint (e.g., "laps", "sessions").
        **kwargs: Query parameters (e.g., session_key=9165, year=2023).
    """
    # Build query string from kwargs
    query_params = "&".join([f"{k}={v}" for k, v in kwargs.items()])
    url = f"{BASE_URL}/{endpoint}?{query_params}"
    
    try:
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            data = response.json()
            return pd.DataFrame(data) if data else pd.DataFrame()
        return pd.DataFrame()
    except Exception as e:
        print(f"API Connection Error on {endpoint}: {e}")
        return pd.DataFrame()

@st.cache_data(ttl=3600)  # Cache sessions for an hour
def get_sessions(year):
    """Fetches all Race sessions for the specified season."""
    df = fetch_f1_endpoint("sessions", year=year, session_name="Race")
    if not df.empty:
        # Sort by date
        df['date_start'] = pd.to_datetime(df['date_start'])
        df = df.sort_values('date_start')
        # Create a display name: "Round X: Location/Name"
        # Some fields might be missing, so we handle gracefully
        return df
    return pd.DataFrame()

def clean_lap_data(df):
    """Essential data cleaning for Informatics students."""
    if df.empty: return df
    # Ensure lap_duration is a float
    df['lap_duration'] = pd.to_numeric(df['lap_duration'], errors='coerce')
    # Remove rows without timing
    return df.dropna(subset=['lap_duration'])

def format_lap_time(seconds):
    """Converts seconds (e.g. 85.5) to M:SS.ms (e.g. 1:25.500)."""
    if pd.isna(seconds): return "-"
    if seconds < 60:
        return f"{seconds:.3f}s"
    minutes = int(seconds // 60)
    rem_seconds = seconds % 60
    return f"{minutes}:{rem_seconds:06.3f}"