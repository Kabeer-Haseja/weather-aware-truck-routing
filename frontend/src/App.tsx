import { useEffect, useState } from "react";
import { RouteCard } from "./components/RouteCard";
import { RouteMap } from "./components/RouteMap";
import { TripForm } from "./components/TripForm";
import { ApiError, fetchHeatmap, fetchPlan, type Heatmap, type Plan, type Trip } from "./lib/api";

const RETRY_MS = 20_000;

export function App() {
  const [plan, setPlan] = useState<Plan | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [requestedInterval, setRequestedInterval] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { heatmap, status } = useHeatmap(plan);

  async function submit(getTrip: () => Promise<Trip>) {
    setBusy(true);
    setError(null);
    try {
      const trip = await getTrip();
      const next = await fetchPlan(trip);
      setPlan(next);
      setRequestedInterval(trip.intervalMiles);
      setSelected(next.recommended ?? next.routes[0].name);
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="app">
      <aside className="sidebar">
        <h1>Weather-Aware Truck Routing</h1>
        <TripForm busy={busy} onSubmit={submit} />
        {error && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}
        {plan && (
          <section className={busy ? "results stale" : "results"} aria-live="polite">
            <div className={plan.recommended ? "recommendation" : "recommendation blocked"}>
              <h2>{plan.recommended ? `Take Route ${plan.recommended}` : "Do not travel"}</h2>
              <p>{plan.reason}</p>
            </div>
            {plan.interval_miles !== requestedInterval && (
              <p className="notice">
                This trip is long, so weather was checked every {plan.interval_miles} miles instead of{" "}
                {requestedInterval}.
              </p>
            )}
            {!plan.truck_aware && (
              <p className="notice">
                Truck routing isn't available for this trip. Check these routes for low bridges and weight limits.
              </p>
            )}
            {plan.routes.map((route) => (
              <RouteCard
                key={route.name}
                route={route}
                recommended={route.name === plan.recommended}
                selected={route.name === selected}
                onSelect={setSelected}
              />
            ))}
          </section>
        )}
      </aside>
      <RouteMap
        plan={plan}
        selected={selected}
        heatmap={heatmap}
        heatmapStatus={status}
        onSelect={setSelected}
      />
    </main>
  );
}

/** Loads the heatmap after the plan, so routes appear first, and retries if weather is busy. */
function useHeatmap(plan: Plan | null) {
  const [heatmap, setHeatmap] = useState<Heatmap | null>(null);
  const [status, setStatus] = useState<string | null>(null);

  useEffect(() => {
    setHeatmap(null);
    if (!plan) return;
    const controller = new AbortController();
    let timer: number | undefined;

    async function load(plan: Plan) {
      setStatus("Loading weather heatmap…");
      try {
        setHeatmap(await fetchHeatmap(plan, controller.signal));
        setStatus(null);
      } catch (reason) {
        if (controller.signal.aborted) return;
        if (reason instanceof ApiError && reason.status === 503) {
          setStatus("The weather service is busy. The heatmap will load shortly.");
          timer = window.setTimeout(load, RETRY_MS, plan);
        } else {
          setStatus("The weather heatmap could not be loaded.");
        }
      }
    }
    load(plan);
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [plan]);

  return { heatmap, status };
}
