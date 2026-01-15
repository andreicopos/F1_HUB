import streamlit as st
import pandas as pd
import altair as alt
from engine import F1Intelligence
from utils import get_sessions, get_pit_loss

st.set_page_config(page_title="F1 HUB PRO", layout="wide")
st.title("🏁 F1 Intelligence Hub")

# --- SIDEBAR: RACE SELECTION ---
st.sidebar.header("Select Season & Race")
selected_year = st.sidebar.selectbox("Season", [2026, 2025, 2024], index=1)
sessions = get_sessions(selected_year)

# Default to Zandvoort (Dutch GP) known key if API fails or empty
selected_session_key = 9165 
 

if not sessions.empty:
    # Create readable labels
    sessions['ui_label'] = sessions['circuit_short_name'] + " (" + sessions['country_name'] + ")"
    
    # Default to the last available race (most recent)
    default_index = len(sessions) - 1
    
    selected_label = st.sidebar.selectbox(
        "Choose Grand Prix:", 
        sessions['ui_label'], 
        index=default_index
    )
    
    # Get the key
    selected_session_key = sessions[sessions['ui_label'] == selected_label]['session_key'].iloc[0]
else:
    st.sidebar.error("Could not load 2025 races. Using Demo Data.")

# 1. Initialize the Intelligence Engine
intel = F1Intelligence(session_key=selected_session_key)
data = intel.get_master_dataframe()

if not data.empty:
    # Dynamic Pit Loss Calculation
    pit_loss = intel.calculate_pit_loss(data)
    
    # Crowdsource Tire Life for Strategy Predictions
    tire_life_stats = intel.get_tire_stats()
    
    # 2. Filtering Sidebar Logic
    st.sidebar.header("Intelligence Controls")
    names = sorted(data['full_name'].unique())
    selected_driver = st.sidebar.selectbox("Main Driver", names)
    
    # Auto-detect Rival
    teammate_name = intel.get_teammate(data, selected_driver)
    rival_name = st.sidebar.selectbox("Compare With", names, 
                                     index=names.index(teammate_name) if teammate_name else 1)

    # Weather Widget (Sidebar)
    weather = intel.get_weather_data()
    if weather:
        st.sidebar.markdown("---")
        st.sidebar.subheader("🌧️ Live Conditions")
        w_col1, w_col2 = st.sidebar.columns(2)
        w_col1.metric("Air", f"{weather['air_termperature']}°C")
        w_col2.metric("Track", f"{weather['track_temperature']}°C")
        st.sidebar.caption(f"Humidity: {weather['humidity']}% | Wind: {weather['wind_speed']} m/s")
        if weather['rain']:
            st.sidebar.error("☔ RAIN REPORTED")
        else:
            st.sidebar.success("☀️ TRACK DRY")

    # Create Tabs
    tab1, tab2, tab3 = st.tabs(["🚀 Intel Dashboard", "🏆 Live Standings", " Telemetry"])
    
    # --- TAB 1: DASHBOARD ---
    with tab1:


        # 3. Data Processing (Backend Logic)
        race_pace_data = intel.filter_outliers(data)
        d1 = race_pace_data[race_pace_data['full_name'] == selected_driver]
        d2 = race_pace_data[race_pace_data['full_name'] == rival_name]
        
        # Calculate best laps
        d1_best = d1['lap_duration'].min()
        d2_best = d2['lap_duration'].min()
        
        # Calculate Real Strategy Metrics
        deg_slope = intel.check_tire_degradation(race_pace_data, selected_driver)
        
        # --- CALCULATE STANDINGS + INTERVALS FOR DASHBOARD---
        drivers_ref = data[['driver_number', 'full_name', 'name_acronym', 'team_name']].drop_duplicates()
        standings = intel.calculate_standings_with_intervals(data, drivers_ref)
        
        # Determine Undercut Risk dynamically
        undercut_risk = False
        pursuer = intel.get_closest_pursuer(standings, selected_driver)
        
        gap_msg = "No threat from behind"
        gap_status = "SAFE"
        
        if pursuer is not None:
             # Check if pursuer is on same lap
             # 'Interval' col has float or string. 
             # If string, it means lapped -> Safe.
             # If float, check gap.
             
             p_interval = pursuer['Interval']
             p_name = pursuer['full_name']
             
             if isinstance(p_interval, (int, float)):
                 if p_interval < 2.0:
                     undercut_risk = True
                     gap_msg = f"{p_name} is within {p_interval:.1f}s window."
                     gap_status = "DANGER"
                 else:
                     gap_msg = f"Gap to {p_name} is > 2.0s ({p_interval:.1f}s)"
                     gap_status = "SAFE"
             else:
                 # It's a string (e.g. "+1 Lap")
                 gap_msg = f"Gap to {p_name}: {p_interval} (Safe)"
                 gap_status = "SAFE"

        # --- TOP ROW: STRATEGY INSIGHTS ---
        st.header(f"Strategy Analysis: {selected_driver}")
        col1, col2, col3 = st.columns(3)
        
        with col1:
            if undercut_risk:
                st.error("⚠️ UNDERCUT THREAT")
                st.write(gap_msg)
            else:
                st.success(f"🛡️ GAP SAFE")
                st.write(gap_msg)
            
        with col2:
            if deg_slope and deg_slope > 0.05:
                st.warning(f"📉 HIGH DEGRADATION (+{deg_slope:.3f}s/lap)")
            elif deg_slope is not None:
                st.info(f"✅ STABLE PACE ({deg_slope:.3f}s/lap)")
            else:
                st.write("Not enough data for deg.")
            
        # Get Strategy Data
        driver_num = data[data['full_name'] == selected_driver]['driver_number'].iloc[0]
        current_lap = int(data['lap_number'].max())
        tire_strat = intel.get_tire_strategy(driver_num, current_lap, tire_stats=tire_life_stats)

        with col3:
            st.metric("Pit Loss Est.", f"{pit_loss}s")
            if tire_strat:
                st.write(f"🛞 **{tire_strat['compound']}**")
                st.caption(f"Age: {tire_strat['age']} Laps")
                
                # Progress bar for life
                life_pct = min(tire_strat['age'] / tire_strat['max_life'], 1.0)
                st.progress(life_pct)
                
                if tire_strat['remaining'] < 3:
                     st.warning(f"BOX WINDOW: Lap {tire_strat['predicted_box']}")
                else:
                     st.info(f"Window: Lap {tire_strat['predicted_box']}")
                
                # Show dynamic vs static indicator
                if tire_life_stats:
                    st.caption("Strategy based on live peer data.")
                else:
                    st.caption("Strategy based on historical estimates.")

        st.subheader("Race Pace Comparison")
        # 4. UI Layout
        c1, c2 = st.columns([1, 2])
        
        with c1:
            st.subheader("Head-to-Head Delta")
            st.metric(f"{selected_driver} Best", f"{d1_best:.3f}s", delta=f"{d1_best - d2_best:.3f}s", delta_color="inverse")
            st.metric(f"{rival_name} Best", f"{d2_best:.3f}s")
    
        with c2:
            st.subheader("Pace Trend")
            # Aligning data for chart
            chart_df = pd.concat([
                d1.set_index('lap_number')['lap_duration'].rename(selected_driver),
                d2.set_index('lap_number')['lap_duration'].rename(rival_name)
            ], axis=1)
            st.line_chart(chart_df)

    # --- TAB 2: STANDINGS ---
    with tab2:
        st.header("Live Standings (Calculated)")
        
        if not standings.empty:
            from utils import format_lap_time
            
            # Helper to format mixed column types safely
            def safe_format(val):
                if isinstance(val, (int, float)):
                    return format_lap_time(val)
                return val
            
            # Create display copy
            disp_standings = standings.copy()
            disp_standings['Gap'] = disp_standings['Gap'].apply(safe_format)
            disp_standings['Interval'] = disp_standings['Interval'].apply(safe_format)
            
            display_cols = ['position', 'full_name', 'team_name', 'Gap', 'Interval']
            st.dataframe(
                disp_standings[display_cols].set_index('position'),
                use_container_width=True
            )
        else:
            st.info("Standings data not available for this session yet.")


    # --- TAB 3: TELEMETRY ---
    with tab3:
        st.header("Telemetry Trace Analysis")
        st.caption("Compare throttle, brake, and speed traces to find time.")
        
        # Telemetry Lap Selector
        max_lap_tel = int(data['lap_number'].max())
        tel_lap = st.selectbox("Select Analysis Lap", range(1, max_lap_tel + 1), index=max_lap_tel-1)
        
        if st.button(f"Analyze Lap {tel_lap}"):
            with st.spinner("Fetching High-Res Telemetry..."):
                t_driver = intel.get_telemetry_data(data[data['full_name'] == selected_driver]['driver_number'].iloc[0], tel_lap)
                t_rival = intel.get_telemetry_data(data[data['full_name'] == rival_name]['driver_number'].iloc[0], tel_lap)
            
            if not t_driver.empty and not t_rival.empty:
                # --- METRICS SECTION (Top Trumps) ---
                m1, m2, m3, m4 = st.columns(4)
                
                # Driver 1 KPIs
                d1_top_speed = t_driver['speed'].max()
                d1_avg_throttle = t_driver['throttle'].mean()
                
                # Rival KPIs
                r_top_speed = t_rival['speed'].max()
                r_avg_throttle = t_rival['throttle'].mean()
                
                with m1:
                    st.metric(f"{selected_driver} Top Speed", f"{d1_top_speed} km/h", 
                              delta=f"{d1_top_speed - r_top_speed} km/h")
                with m2:
                    st.metric(f"{rival_name} Top Speed", f"{r_top_speed} km/h")
                with m3:
                     # Braking Aggression: Percent of lap with 100% Brake
                     d1_heavy_brake = len(t_driver[t_driver['brake'] > 90]) / len(t_driver) * 100
                     st.metric(f"{selected_driver} Heavy Braking", f"{d1_heavy_brake:.1f}%")
                with m4:
                     r_heavy_brake = len(t_rival[t_rival['brake'] > 90]) / len(t_rival) * 100
                     st.metric(f"{rival_name} Heavy Braking", f"{r_heavy_brake:.1f}%",
                               delta=f"{r_heavy_brake - d1_heavy_brake:.1f}%", delta_color="inverse")

                st.divider()

                # --- ALTAIR CHARTS ---
                # Prepare data for Altair (Long Format)
                t_driver['Driver'] = selected_driver
                t_rival['Driver'] = rival_name
                
                # Combine
                combined = pd.concat([t_driver, t_rival])
                
                # Colors
                color_scale = alt.Scale(domain=[selected_driver, rival_name], range=['#FF0000', '#0000FF']) # Basic Red/Blue for contrast or use team cols if available
                
                st.subheader("Speed Trace (vs Distance)")
                
                chart_speed = alt.Chart(combined).mark_line().encode(
                    x=alt.X('Distance', title='Track Distance (meters)'),
                    y=alt.Y('speed', title='Speed (km/h)'),
                    color=alt.Color('Driver', scale=color_scale),
                    tooltip=['Driver', 'speed', 'n_gear', 'rpm']
                ).interactive()
                
                st.altair_chart(chart_speed, use_container_width=True)
                
                c1, c2 = st.columns(2)
                with c1:
                    st.subheader("Throttle Application")
                    chart_throt = alt.Chart(combined).mark_line().encode(
                        x='Distance',
                        y='throttle',
                        color='Driver'
                    ).interactive()
                    st.altair_chart(chart_throt, use_container_width=True)
                    
                with c2:
                    st.subheader("Brake Pressure")
                    chart_brake = alt.Chart(combined).mark_line().encode(
                        x='Distance',
                        y='brake',
                        color='Driver'
                    ).interactive()
                    st.altair_chart(chart_brake, use_container_width=True)
            else:
                st.error("Telemetry unavailable for one or both drivers on this lap.")
            
else:
    st.error("No data found. Check your session key or internet connection.")