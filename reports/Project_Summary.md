# Project Summary

This project plans emergency routes through the real OpenStreetMap driving network around Liberty Market, Gulberg, Lahore. It uses Python, NetworkX, OSMnx, A*, FastAPI, and Leaflet.

## Route workflow

1. Choose the ambulance start and incident on the map; each point is snapped to a nearby road node.
2. A* finds the minimum estimated-time route from ambulance to incident.
3. The system runs A* from the incident to every reachable hospital access node and orders the options by travel time.
4. It recommends the fastest hospital or uses the operator's selected reachable hospital ID.
5. A* runs again from the incident to that exact hospital access node.
6. The browser draws the response leg in blue and the hospital leg in green using OSM road geometry.

## Data boundaries

The road graph and mapped hospital places are OpenStreetMap data. Most road speeds are estimates. The Hugging Face Lahore traffic dataset is historical zone-pair information and is analyzed separately; its values are not mapped to individual roads. No live Gulberg feed is configured. Hospital availability and capacity are unknown.

## Run locally

```powershell
cd "D:\AI Project"
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe .\src\web_dashboard.py
```

Open `http://127.0.0.1:8000`. The first run on a fresh copy needs internet access to obtain the OSM graph and hospital places.

Run the checks with:

```powershell
$env:MPLBACKEND = "Agg"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
