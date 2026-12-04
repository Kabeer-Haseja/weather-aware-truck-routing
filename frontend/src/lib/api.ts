export type Place = { label: string; lat: number; lon: number };

export type Trip = {
  origin: Place;
  destination: Place;
  departure: string;
  loadLb: number;
  intervalMiles: number;
};

export type Checkpoint = {
  mile: number;
  lat: number;
  lon: number;
  eta: string;
  wind: number;
  gust: number;
  rain: number;
  snow: number;
  risk: number;
};

export type Route = {
  name: string;
  miles: number;
  seconds: number;
  arrival: string;
  max_risk: number;
  average_risk: number;
  miles_by_risk: number[];
  checkpoints: Checkpoint[];
  segments: { risk: number; line: [lon: number, lat: number][] }[];
};

export type Plan = {
  departure: string;
  load_lb: number;
  interval_miles: number;
  truck_aware: boolean;
  recommended: string | null;
  reason: string;
  routes: Route[];
  corridor: [lat: number, lon: number][];
};

export type HeatLayer = "risk" | "wind" | "rain" | "snow";

export type Heatmap = {
  spacing: number;
  south: number;
  west: number;
  rows: number;
  cols: number;
  nodes: [row: number, col: number][];
  scale: number;
  /** Scores by layer, hour after departure, then node. */
  layers: Record<HeatLayer, number[][]>;
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/${path}`, init);
  const body = await response.json().catch(() => null);
  if (!response.ok || !body) {
    throw new ApiError(body?.error ?? "The server did not respond. Please try again.", response.status);
  }
  return body as T;
}

const post = (body: unknown, signal?: AbortSignal): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
  signal,
});

export async function searchPlaces(query: string, signal?: AbortSignal): Promise<Place[]> {
  const params = new URLSearchParams({ q: query });
  return (await request<{ places: Place[] }>(`places?${params}`, { signal })).places;
}

export function fetchPlan(trip: Trip): Promise<Plan> {
  return request(
    "plan",
    post({
      origin_lat: trip.origin.lat,
      origin_lon: trip.origin.lon,
      destination_lat: trip.destination.lat,
      destination_lon: trip.destination.lon,
      departure: trip.departure,
      load_lb: trip.loadLb,
      interval_miles: trip.intervalMiles,
    }),
  );
}

export function fetchHeatmap(plan: Plan, signal: AbortSignal): Promise<Heatmap> {
  const { corridor: path, departure, load_lb } = plan;
  return request("heatmap", post({ path, departure, load_lb }, signal));
}
