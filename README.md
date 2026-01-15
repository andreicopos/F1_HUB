# F1_HUB
A high-performance race strategy &amp; telemetry engine for F1 creators and data-driven fans.
🛠️ Project Overview
RacePulse Pro is a modular data engine built to bridge the gap between raw F1 telemetry and actionable race strategy. Designed for the "second screen" experience, it transforms live and historical data from the OpenF1 API into high-value strategic insights, including undercut threats, tire degradation modeling, and automated rivalry deltas.

🚀 Key Features (The "Value Stack")
The Rivalry Engine: Automated head-to-head comparison logic that aligns performance data between teammates, highlighting "sector-by-sector" dominance.

Predictive Pit Window: A real-time calculation engine that estimates track re-entry positions post-pitstop, accounting for circuit-specific pit lane loss metadata.

Intelligent Noise Filtering: A custom-built backend filter that automatically removes "dirty data" (Safety Cars, in-laps, and pit stops) to provide a pure "Race Pace" visualization.

Undercut Threat Detection: Automated monitoring of intervals to car-behind, flagging "Danger Zones" (1.5s - 2.5s) where strategy vulnerability is highest.

🏗️ Technical Architecture (The "Informatics" Edge)
Backend: Python 3.12+ (Modular Class-based Architecture).

Data Science: Pandas for complex multi-endpoint merging and data normalization.

Real-time Logic: Optimized API polling with TTL caching to ensure sub-second UI responsiveness.

Frontend-Ready: Developed with a "Headless" mindset, designed to be served via FastAPI to professional UI frameworks like Lovable or React.
