import { useEffect, useState } from "react";
import type { HeatLayer } from "../lib/api";
import { formatDate } from "../lib/format";
import { RISKS } from "../lib/risk";

const LAYERS: { id: HeatLayer; label: string }[] = [
  { id: "risk", label: "Overall risk" },
  { id: "wind", label: "Wind" },
  { id: "rain", label: "Rain" },
  { id: "snow", label: "Snow" },
];
const MAX_HOUR = 48;
const HOURS_PER_SECOND = 4;

type Props = {
  departure: string;
  status: string | null;
  layer: HeatLayer;
  hour: number;
  onLayer: (layer: HeatLayer) => void;
  onHour: (update: (hour: number) => number) => void;
};

export function ForecastBar({ departure, status, layer, hour, onLayer, onHour }: Props) {
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    if (!playing) return;
    // Timed from the first frame: its timestamp can be earlier than performance.now() is here.
    let last: number | undefined;
    let frame = requestAnimationFrame(function tick(now) {
      const step = ((now - (last ?? now)) / 1000) * HOURS_PER_SECOND;
      last = now;
      onHour((hour) => Math.min(MAX_HOUR, hour + step));
      frame = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(frame);
  }, [playing, onHour]);

  useEffect(() => {
    if (hour >= MAX_HOUR) setPlaying(false);
  }, [hour]);

  function togglePlay() {
    if (!playing && hour >= MAX_HOUR) onHour(() => 0);
    setPlaying(!playing);
  }

  return (
    <section className="forecast-bar" aria-label="Weather forecast">
      <div className="forecast-top">
        <fieldset className="segmented">
          <legend className="sr-only">Heatmap layer</legend>
          {LAYERS.map(({ id, label }) => (
            <label key={id}>
              <input type="radio" name="layer" checked={layer === id} onChange={() => onLayer(id)} />
              <span>{label}</span>
            </label>
          ))}
        </fieldset>
        <ul className="legend">
          {RISKS.map(({ label }, risk) => (
            <li key={label}>
              <i style={{ background: RISKS[risk].color }} />
              {label}
            </li>
          ))}
        </ul>
      </div>
      <div className="forecast-slider">
        <button onClick={togglePlay}>{playing ? "Pause" : "Play"}</button>
        <input
          type="range"
          min={0}
          max={MAX_HOUR}
          step={0.25}
          value={hour}
          aria-label="Hours after departure"
          aria-valuetext={`${hour.toFixed(0)} hours after departure`}
          onChange={(event) => {
            const value = Number(event.target.value);
            setPlaying(false);
            onHour(() => value);
          }}
        />
        <output>
          <strong>+{Math.floor(hour)} hr</strong> {formatDate(Date.parse(departure) + hour * 3_600_000)}
        </output>
      </div>
      {status && <p className="muted">{status}</p>}
    </section>
  );
}
