# Weather-Aware Truck Routing

Helps a truck driver pick the safest of three routes, using the weather forecast for the moment the truck reaches each point, the load weight and the travel time.

**Live app:** https://weather-aware-truck-routing-wine-omega.vercel.app

Built with React, MapLibre and Django. No API keys or database are needed.

## Run it

Requires Python 3.12+ and Node 20.19+.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
npm ci --prefix frontend
npm run build --prefix frontend
.venv/bin/python backend/manage.py runserver
```

Open http://localhost:8000. For live reloading, also run `npm run dev --prefix frontend` and open the address it prints.

Tests: `cd backend && ../.venv/bin/python manage.py test`

To host it, import this repository into Vercel; `vercel.json` has the settings.

## How it works

1. **Routes** (`routing.py`): Valhalla plans truck routes, including weight limits for the load plus a 35,000 lb empty truck. If it offers fewer than three, the app adds detours that are clearly different roads.
2. **Checkpoints** (`planning.py`): one every 10, 25 or 50 miles, as the user chooses, plus the destination. ETAs follow the speed of each road, not a trip average.
3. **Weather** (`weather.py`): Open-Meteo's forecast at each checkpoint, read at the truck's ETA.
4. **Risk** (`risk.py`): the brief's thresholds and load rules. A checkpoint takes its worst condition and represents the road halfway to its neighbours.
5. **Recommendation** (`planning.py`): fewest Severe miles, then fewest High miles, lowest average risk and shortest time.
6. **Heatmap** (`heatmap.py`, `heatmapCanvas.ts`): the server sends all 48 hours at once. The browser blends between hours on a small canvas, so moving the slider needs no requests.

## Decisions where the brief was open

- **No Travel:** a route with any No Travel checkpoint is never recommended. If all three have one, the app says not to travel.
- **Balancing risk and time:** average risk is compared to one decimal place, so a negligible difference doesn't send a driver hours out of the way.
- **Shared boundaries** (rain of exactly 0.25 in/hr, for example) take the riskier level.
- **Wind** means sustained wind. Gusts are shown but not scored.
- **The slider** starts at departure, and the truck icon shows where the truck will be at that hour.

## Limits

- Driving is continuous: ETAs don't include rest breaks or fuel stops.
- Valhalla's public server stops at about 930 miles in a straight line. Longer trips use OSRM's car routes, and the app warns that truck restrictions aren't checked.
- Open-Meteo's free tier allows about 600 locations a minute. Very long trips use wider checkpoint spacing, and the heatmap retries if the limit is reached. Set `OPEN_METEO_API_KEY` to raise it.
