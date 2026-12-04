import type { FeatureCollection } from "geojson";
import maplibregl, { type CanvasSource, type GeoJSONSource, type Map } from "maplibre-gl";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Checkpoint, Heatmap, HeatLayer, Plan, Route } from "../lib/api";
import { formatDuration, formatMiles, formatTime } from "../lib/format";
import { HeatmapCanvas } from "../lib/heatmapCanvas";
import { RISKS } from "../lib/risk";
import { truckTracker } from "../lib/truckPosition";
import { ForecastBar } from "./ForecastBar";

const STYLE = "https://tiles.openfreemap.org/styles/positron";
const EMPTY: FeatureCollection = { type: "FeatureCollection", features: [] };
const RISK_COLOR: maplibregl.ExpressionSpecification = [
  "match",
  ["get", "risk"],
  ...RISKS.slice(0, -1).flatMap(({ color }, risk) => [risk, color]),
  RISKS[RISKS.length - 1].color,
] as unknown as maplibregl.ExpressionSpecification;

type Props = {
  plan: Plan | null;
  selected: string | null;
  heatmap: Heatmap | null;
  heatmapStatus: string | null;
  onSelect: (name: string) => void;
};

export function RouteMap({ plan, selected, heatmap, heatmapStatus, onSelect }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<Map | null>(null);
  const [layer, setLayer] = useState<HeatLayer>("risk");
  const [hour, setHour] = useState(0);

  useEffect(() => {
    const instance = createMap(container.current!, onSelect);
    instance.on("load", () => {
      addRouteLayers(instance);
      setMap(instance);
    });
    return () => {
      setMap(null);
      instance.remove();
    };
  }, [onSelect]);

  // Routes and checkpoints
  useEffect(() => {
    if (!map) return;
    map.getSource<GeoJSONSource>("routes")!.setData(plan ? routeFeatures(plan) : EMPTY);
    map.getSource<GeoJSONSource>("checkpoints")!.setData(plan ? checkpointFeatures(plan) : EMPTY);
    setHour(0);
    if (!plan) return;
    const bounds = new maplibregl.LngLatBounds();
    for (const [lat, lon] of plan.corridor) bounds.extend([lon, lat]);
    const mobile = map.getContainer().clientWidth < 600;
    map.fitBounds(bounds, {
      padding: mobile
        ? { top: 70, left: 50, right: 50, bottom: 260 }
        : { top: 60, left: 70, right: 70, bottom: 170 },
    });
  }, [map, plan]);

  useEffect(() => {
    if (map) highlightRoute(map, selected);
  }, [map, selected]);

  // Route summaries, pinned to the map
  useEffect(() => {
    if (!map || !plan) return;
    const markers = plan.routes.map((route) => {
      const { position, anchor } = summaryPosition(route, plan.routes);
      const element = summaryElement(route, plan, selected, onSelect);
      return new maplibregl.Marker({ element, anchor }).setLngLat(position).addTo(map);
    });
    return () => markers.forEach((marker) => marker.remove());
  }, [map, plan, selected, onSelect]);

  // Heatmap
  const heat = useMemo(
    () => (heatmap && plan ? new HeatmapCanvas(heatmap, plan.corridor) : null),
    [heatmap, plan],
  );
  useEffect(() => {
    if (!map || !heat) return;
    map.addSource("heat", { type: "canvas", canvas: heat.canvas, coordinates: heat.corners, animate: false });
    map.addLayer(
      { id: "heat", type: "raster", source: "heat", paint: { "raster-fade-duration": 0 } },
      "route-casing",
    );
    return () => {
      // The whole style is already gone if the map itself was removed.
      if (!map.style) return;
      map.removeLayer("heat");
      map.removeSource("heat");
    };
  }, [map, heat]);
  useEffect(() => {
    if (!map || !heat) return;
    heat.draw(layer, hour);
    // A paused canvas source uploads a new frame only when toggled.
    const source = map.getSource<CanvasSource>("heat");
    source?.play();
    source?.pause();
    map.triggerRepaint();
  }, [map, heat, layer, hour]);

  // Truck at the slider's time
  const route = plan?.routes.find(({ name }) => name === selected);
  const truckAt = useMemo(() => (route ? truckTracker(route) : null), [route]);
  const truck = useRef<maplibregl.Marker | null>(null);
  useEffect(() => {
    if (!map || !truckAt) return;
    const element = document.createElement("div");
    element.className = "truck";
    element.textContent = "🚚";
    truck.current = new maplibregl.Marker({ element }).setLngLat([0, 0]).addTo(map);
    return () => {
      truck.current?.remove();
      truck.current = null;
    };
  }, [map, truckAt]);
  useEffect(() => {
    if (plan && truckAt) truck.current?.setLngLat(truckAt(Date.parse(plan.departure) + hour * 3_600_000));
  }, [map, plan, truckAt, hour]);

  return (
    <div className="map-pane">
      <div ref={container} className="map" />
      {plan && (
        <ForecastBar
          departure={plan.departure}
          status={heatmapStatus}
          layer={layer}
          hour={hour}
          onLayer={setLayer}
          onHour={setHour}
        />
      )}
    </div>
  );
}

function createMap(container: HTMLElement, onSelect: (name: string) => void): Map {
  const map = new maplibregl.Map({ container, style: STYLE, center: [-97, 39], zoom: 3.6 });
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");

  const popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10 });
  const showCheckpoint = (event: maplibregl.MapLayerMouseEvent) => {
    const { properties } = event.features![0];
    const checkpoint = properties as Checkpoint & { route: string };
    map.getCanvas().style.cursor = "pointer";
    popup
      .setLngLat([checkpoint.lon, checkpoint.lat])
      .setDOMContent(checkpointElement(checkpoint))
      .addTo(map);
  };
  map.on("mousemove", "checkpoints", showCheckpoint);
  map.on("click", "checkpoints", showCheckpoint);
  map.on("mouseleave", "checkpoints", () => {
    map.getCanvas().style.cursor = "";
    popup.remove();
  });
  map.on("click", "route-line", (event) => onSelect(event.features![0].properties.route));
  return map;
}

function addRouteLayers(map: Map) {
  const firstLabel = map.getStyle().layers.find(({ type }) => type === "symbol")?.id;
  const line = { "line-cap": "round", "line-join": "round" } as const;
  map.addSource("routes", { type: "geojson", data: EMPTY });
  map.addSource("checkpoints", { type: "geojson", data: EMPTY });
  map.addLayer({ id: "route-casing", type: "line", source: "routes", layout: line }, firstLabel);
  map.addLayer(
    { id: "route-line", type: "line", source: "routes", layout: line, paint: { "line-color": RISK_COLOR } },
    firstLabel,
  );
  map.addLayer({
    id: "checkpoints",
    type: "circle",
    source: "checkpoints",
    paint: { "circle-color": RISK_COLOR, "circle-stroke-color": "#fff", "circle-stroke-width": 1.5 },
  });
  map.addLayer({
    id: "etas",
    type: "symbol",
    source: "checkpoints",
    layout: {
      "text-field": ["get", "time"],
      "text-font": ["Noto Sans Regular"],
      "text-size": 11,
      "text-variable-anchor": ["top", "bottom", "left", "right"],
      "text-radial-offset": 1,
      "text-padding": 14,
    },
    paint: { "text-color": "#17212b", "text-halo-color": "#fff", "text-halo-width": 1.5 },
  });
  highlightRoute(map, null);
}

/** Draws the selected route larger and on top, and labels its ETAs. */
function highlightRoute(map: Map, selected: string | null) {
  const pick = (yes: number, no: number): maplibregl.ExpressionSpecification => [
    "case",
    ["==", ["get", "route"], selected ?? ""],
    yes,
    no,
  ];
  map.setPaintProperty("route-casing", "line-width", pick(10, 6));
  map.setPaintProperty("route-casing", "line-color", [
    "case",
    ["==", ["get", "route"], selected ?? ""],
    "#17212b",
    "#ffffff",
  ]);
  map.setPaintProperty("route-line", "line-width", pick(6, 3.5));
  map.setPaintProperty("checkpoints", "circle-radius", [
    "interpolate", ["linear"], ["zoom"], 3, pick(3, 1.5), 8, pick(7, 4),
  ]);
  for (const id of ["route-casing", "route-line"]) map.setLayoutProperty(id, "line-sort-key", pick(1, 0));
  map.setLayoutProperty("checkpoints", "circle-sort-key", pick(1, 0));
  map.setFilter("etas", ["==", ["get", "route"], selected ?? ""]);
}

function routeFeatures(plan: Plan): FeatureCollection {
  return {
    type: "FeatureCollection",
    features: plan.routes.flatMap((route) =>
      route.segments.map(({ risk, line }) => ({
        type: "Feature" as const,
        properties: { route: route.name, risk },
        geometry: { type: "LineString" as const, coordinates: line },
      })),
    ),
  };
}

function checkpointFeatures(plan: Plan): FeatureCollection {
  return {
    type: "FeatureCollection",
    features: plan.routes.flatMap((route) =>
      route.checkpoints.map((checkpoint) => ({
        type: "Feature" as const,
        properties: { ...checkpoint, route: route.name, time: formatTime(checkpoint.eta) },
        geometry: { type: "Point" as const, coordinates: [checkpoint.lon, checkpoint.lat] },
      })),
    ),
  };
}

/** Where the route is farthest from the others, on the side facing away from them. */
function summaryPosition(route: Route, routes: Route[]) {
  const others = routes.filter((other) => other !== route).flatMap((other) => other.checkpoints);
  const middle = route.checkpoints[Math.floor(route.checkpoints.length / 2)];
  let best = { point: middle, gap: 0, isNorth: true };
  for (const point of route.checkpoints) {
    let nearest = { point, gap: Infinity, isNorth: true };
    for (const other of others) {
      const gap = Math.hypot(other.lat - point.lat, other.lon - point.lon);
      if (gap < nearest.gap) nearest = { point, gap, isNorth: point.lat >= other.lat };
    }
    if (others.length && nearest.gap > best.gap) best = nearest;
  }
  return {
    position: [best.point.lon, best.point.lat] as [number, number],
    anchor: best.isNorth ? ("bottom" as const) : ("top" as const),
  };
}

function summaryElement(route: Route, plan: Plan, selected: string | null, onSelect: (name: string) => void) {
  const element = document.createElement("button");
  element.className = route.name === selected ? "map-summary selected" : "map-summary";
  const title = document.createElement("strong");
  title.textContent = `Route ${route.name}${route.name === plan.recommended ? " (recommended)" : ""}`;
  const worst = document.createElement("span");
  worst.className = "risk-label";
  const dot = document.createElement("i");
  dot.style.background = RISKS[route.max_risk].color;
  worst.append(dot, `Worst: ${RISKS[route.max_risk].label}`);
  element.append(title, `${formatDuration(route.seconds)}, ${formatMiles(route.miles)}`, worst);
  element.onclick = (event) => {
    event.stopPropagation();
    onSelect(route.name);
  };
  return element;
}

function checkpointElement(checkpoint: Checkpoint & { route: string }) {
  const element = document.createElement("div");
  element.className = "checkpoint-popup";
  const title = document.createElement("strong");
  title.textContent = `Route ${checkpoint.route}, mile ${Math.round(checkpoint.mile)}`;
  const lines = [
    `${RISKS[checkpoint.risk].label} risk at ${formatTime(checkpoint.eta)}`,
    `Wind ${Math.round(checkpoint.wind)} mph, gusts ${Math.round(checkpoint.gust)}`,
    `Rain ${checkpoint.rain.toFixed(2)} in/hr`,
    `Snow ${checkpoint.snow.toFixed(2)} in/hr`,
  ].map((text) => {
    const line = document.createElement("div");
    line.textContent = text;
    return line;
  });
  element.append(title, ...lines);
  return element;
}
