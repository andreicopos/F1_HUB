import pandas as pd
from utils import fetch_f1_endpoint, clean_lap_data
import numpy as np

class F1Intelligence:
    def __init__(self, session_key=9165):
        self.session_key = session_key

    def get_master_dataframe(self):
        """Merges Laps and Drivers for a complete view."""
        laps_raw = fetch_f1_endpoint("laps", session_key=self.session_key)
        drivers_raw = fetch_f1_endpoint("drivers", session_key=self.session_key)
        
        if laps_raw.empty or drivers_raw.empty:
            return pd.DataFrame()

        laps = clean_lap_data(laps_raw)
        drivers = drivers_raw[['driver_number', 'full_name', 'team_name', 'team_colour', 'name_acronym']]
        
        return pd.merge(laps, drivers, on='driver_number', how='left')

    def filter_outliers(self, df, sensitivity=1.12):
        """
        AUTOMATION: Removes laps > 112% of the median (Pit stops/Safety Cars).
        This is the 'Race Pace' view fans pay for.
        """
        if df.empty: return df
        median_pace = df['lap_duration'].median()
        return df[df['lap_duration'] < (median_pace * sensitivity)]

    def get_teammate(self, df, driver_name):
        """Finds the teammate automatically based on team_name."""
        team = df[df['full_name'] == driver_name]['team_name'].iloc[0]
        teammate = df[(df['team_name'] == team) & (df['full_name'] != driver_name)]
        return teammate['full_name'].iloc[0] if not teammate.empty else None

    def check_tire_degradation(self, df, driver_name):
        """Calculates degradation trend (slope) of last 5 clean laps."""
        driver_laps = df[df['full_name'] == driver_name].sort_values('lap_number')
        
        # Need at least 5 laps
        if len(driver_laps) < 5: return None
        
        # Take last 5 laps
        recent = driver_laps.tail(5)
        
        # Simple slope: (Last Lap - First of 5) / 5
        # Positive = Slower (Degradation), Negative = Faster (Fuel burn/track ev)
        t_start = recent['lap_duration'].iloc[0]
        t_end = recent['lap_duration'].iloc[-1]
        slope = (t_end - t_start) / 5.0
        
        return slope

    def check_undercut_threat(self, current_gap, my_tire_age, rival_tire_age):
        """Simple logic: Threat if gap < 2s and my tires are older."""
        return (current_gap < 2.0) and (my_tire_age > rival_tire_age + 3)

    def get_live_standings(self):
        """Fetches latest position data."""
        # Note: position endpoint only gives current pos at end of session for historical.
        # For live, it gives latest. For this demo with past data, we might need a workaround 
        # but let's try the 'position' endpoint first.
        pos_raw = fetch_f1_endpoint("position", session_key=self.session_key)
        if pos_raw.empty: return pd.DataFrame()
        
        # improved logic: get max date/latest entry per driver
        pos_raw['date'] = pd.to_datetime(pos_raw['date'])
        latest_positions = pos_raw.sort_values('date').groupby('driver_number').tail(1)
        
        # Join with Driver info for names
        drivers = fetch_f1_endpoint("drivers", session_key=self.session_key)
        
        standings = pd.merge(latest_positions, drivers[['driver_number', 'full_name', 'name_acronym', 'team_name', 'team_colour']], on='driver_number')
        return standings.sort_values('position')

    def calculate_standings_with_intervals(self, laps_data, drivers_df):
        """Calculates live standings with Gap to Leader and Interval."""
        # 1. Calculate Total Race Time per Driver
        driver_times = laps_data.groupby('driver_number')['lap_duration'].sum().reset_index()
        driver_times.columns = ['driver_number', 'total_race_time']
        
        # 2. Add lap count
        lap_counts = laps_data.groupby('driver_number')['lap_number'].max().reset_index()
        driver_stats = pd.merge(driver_times, lap_counts, on='driver_number')
        
        # 3. Merge with driver info
        standings = pd.merge(driver_stats, drivers_df[['driver_number', 'full_name', 'name_acronym', 'team_name']], on='driver_number')
        
        # 4. Sort by Lap Count (DESC) then Total Time (ASC)
        standings = standings.sort_values(by=['lap_number', 'total_race_time'], ascending=[False, True]).reset_index(drop=True)
        standings['position'] = standings.index + 1
        
        # 5. Calculation Logic
        leader_laps = standings.iloc[0]['lap_number']
        leader_time = standings.iloc[0]['total_race_time']
        
        gaps = []
        intervals = []
        
        for i, row in standings.iterrows():
            # GAP TO LEADER
            if row['lap_number'] == leader_laps:
                gaps.append(row['total_race_time'] - leader_time)
            else:
                lap_diff = int(leader_laps - row['lap_number'])
                gaps.append(f"+{lap_diff} Lap{'s' if lap_diff > 1 else ''}")
                
            # INTERVAL TO AHEAD
            if i == 0:
                intervals.append("-")
            else:
                ahead = standings.iloc[i-1]
                if row['lap_number'] == ahead['lap_number']:
                    intervals.append(row['total_race_time'] - ahead['total_race_time'])
                else:
                    lap_diff = int(ahead['lap_number'] - row['lap_number'])
                    intervals.append(f"+{lap_diff} Lap{'s' if lap_diff > 1 else ''}")
        
        standings['Gap'] = gaps
        standings['Interval'] = intervals
        return standings

    def get_closest_pursuer(self, standings, driver_name):
        """Finds the driver directly behind the selected driver."""
        if standings.empty: return None
        
        try:
            curr_idx = standings[standings['full_name'] == driver_name].index[0]
            if curr_idx < len(standings) - 1:
                return standings.iloc[curr_idx + 1]
            return None # Last place
        except IndexError:
            return None



    
    def calculate_pit_loss(self, laps_data):
        """
        Calculates dynamic pit loss based on actual race data.
        Logic: Average of (Pit Laps) - Average of (Clean Laps).
        """
        if laps_data.empty: return 22.5 # Fallback
        
        # 1. Identify Clean Laps (Within 107% of median)
        median_pace = laps_data['lap_duration'].median()
        clean_laps = laps_data[laps_data['lap_duration'] < (median_pace * 1.07)]
        avg_clean = clean_laps['lap_duration'].mean()
        
        # 2. Identify Potential Pit Laps (Outliers > 115%)
        # This includes In-Laps and Out-Laps, and potentially Safety Car laps
        # We need to filter SC laps if possible, but for MVP:
        # We assume 'Pit Laps' are those significantly slower but not 'Red Flag' slow.
        pit_laps = laps_data[
            (laps_data['lap_duration'] > (median_pace * 1.15)) & 
            (laps_data['lap_duration'] < (median_pace * 1.5)) 
        ]
        
        if pit_laps.empty: return 22.5
        
        avg_pit = pit_laps['lap_duration'].mean()
        
        # Pit Loss is the extra time spent. 
        # Since a stop involves an In-Lap and Out-Lap, the total 'Loss' 
        # is usually distributed. 
        # Simplified: The difference between a Slow Lap and a Fast Lap 
        # is roughly the loss for THAT part of the pit sequence.
        # If we average all 'Slow' laps, we get the average time of a lap-with-activity.
        # Loss = Avg_Pit_Lap - Avg_Clean_Lap
        
        loss = avg_pit - avg_clean
        
        # Sanity check (limits for F1 pit stops)
        if 15.0 < loss < 35.0:
            return round(loss, 1)
        return 22.5

    def get_tire_stats(self):
        """
        Crowdsources tire life from all drivers in the current session.
        Returns a dict of {compound: estimated_max_life}.
        """
        stints = fetch_f1_endpoint("stints", session_key=self.session_key)
        if stints.empty: return {}
        
        stats = {}
        for compound in stints['compound'].unique():
            # Filter completed stints (those that are not the current ones? 
            # Hard to know for sure without 'laps' cross-ref, but we can just take all)
            c_stints = stints[stints['compound'] == compound]
            
            # Simple heuristic: 75th percentile of stint lengths
            # We want to know the 'Max' life, not average.
            lengths = c_stints['laps_completed'] if 'laps_completed' in c_stints.columns else c_stints['lap_end'] - c_stints['lap_start']
            
            # Filter out tiny stints (scraps/errors)
            valid_lengths = lengths[lengths > 3]
            
            if not valid_lengths.empty:
                # We use 80th percentile as a proxy for "Max viable life"
                stats[compound] = int(np.percentile(valid_lengths, 80))
            else:
                 # Fallbacks
                 stats[compound] = 25 
                 
        return stats

    def get_tire_strategy(self, driver_number, current_lap, tire_stats=None):
        """Fetches tire data and predicts pit window using dynamic stats."""
        stints = fetch_f1_endpoint("stints", session_key=self.session_key, driver_number=driver_number)
        if stints.empty: return None
        
        # Get active stint (last one)
        current_stint = stints.iloc[-1]
        
        compound = current_stint.get('compound', 'Unknown')
        stint_start = current_stint.get('lap_start', 0)
        age_at_start = current_stint.get('tyre_age_at_start', 0)
        
        # Calculate current tire age
        current_age = (current_lap - stint_start) + age_at_start
        
        # Dynamic Life or Fallback
        if tire_stats and compound in tire_stats:
             max_life = tire_stats[compound]
             # If current age already exceeds dynamic stat (e.g. Albon doing 50 laps on Hards), adapt.
             if current_age > max_life:
                 max_life = current_age + 2
        else:
            max_life = {
                "SOFT": 20, "MEDIUM": 35, "HARD": 50,
                "INTERMEDIATE": 30, "WET": 30
            }.get(compound, 30)
        
        remaining = max_life - current_age
        predicted_box = current_lap + remaining
        
        return {
            "compound": compound,
            "age": int(current_age),
            "max_life": max_life,
            "remaining": int(remaining),
            "predicted_box": int(predicted_box)
        }

    def get_weather_data(self):
        """Fetches the latest weather data for the session."""
        weather = fetch_f1_endpoint("weather", session_key=self.session_key)
        if weather.empty: return None
        
        # Get latest entry
        latest = weather.iloc[-1]
        return {
            "air_termperature": latest.get('air_temperature'),
            "track_temperature": latest.get('track_temperature'),
            "humidity": latest.get('humidity'),
            "rain": latest.get('rainfall') == 1, # rainfall is boolean 0/1 usually
            "wind_speed": latest.get('wind_speed')
        }

    def get_telemetry_data(self, driver_number, lap_number):
        """
        Fetches high-freq car data (Speed, Throttle, Brake) for a specific lap.
        Returns a DataFrame normalized by 'Time From Lap Start'.
        """
        # 1. Get Lap Start/End from Laps data (Need to fetch again or pass it? 
        # Ideally we pass it, but for self-containment let's fetch specific lap)
        laps = fetch_f1_endpoint("laps", session_key=self.session_key, driver_number=driver_number, lap_number=lap_number)
        if laps.empty: return pd.DataFrame()
        
        lap_info = laps.iloc[0]
        t_start = pd.to_datetime(lap_info['date_start'])
        duration = lap_info['lap_duration']
        t_end = t_start + pd.Timedelta(seconds=duration)
        
        # 2. Fetch Car Data
        # car_data endpoint
        # Use strftime to avoid timezone '+' issues in URL string construction
        fmt = '%Y-%m-%dT%H:%M:%S.%f'
        query = f">{t_start.strftime(fmt)}&date<{t_end.strftime(fmt)}"
        car_data = fetch_f1_endpoint("car_data", session_key=self.session_key, driver_number=driver_number, date=query)
        
        if car_data.empty: return pd.DataFrame()
        
        # 3. Normalize Time
        car_data['date'] = pd.to_datetime(car_data['date'])
        
        # CLIENT-SIDE FILTERING (API Backup)
        # Ensure we only keep data strictly within the lap window
        car_data = car_data[(car_data['date'] >= t_start) & (car_data['date'] <= t_end)]
        
        if car_data.empty: return pd.DataFrame()

        if car_data.empty: return pd.DataFrame()

        car_data['Time'] = (car_data['date'] - t_start).dt.total_seconds()
        
        # 4. Calculate Distance for 'Track Position' plotting
        # Speed is KM/H, Time is Seconds.
        # d = v * t
        # We need delta time between samples
        car_data['dt'] = car_data['Time'].diff().fillna(0)
        car_data['ds'] = (car_data['speed'] / 3.6) * car_data['dt']
        car_data['Distance'] = car_data['ds'].cumsum()
        
        return car_data[['Time', 'Distance', 'speed', 'throttle', 'brake', 'n_gear', 'rpm']]

