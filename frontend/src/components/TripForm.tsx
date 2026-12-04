import { type FormEvent, useState } from "react";
import { type Place, searchPlaces, type Trip } from "../lib/api";
import { PlaceInput, type PlaceValue } from "./PlaceInput";

const INTERVALS = [10, 25, 50];
const TIME_ZONE = new Intl.DateTimeFormat("en-US", { timeZoneName: "short" })
  .formatToParts()
  .find(({ type }) => type === "timeZoneName")!.value;
const DENVER: Place = { label: "Denver, Colorado", lat: 39.7392, lon: -104.9849 };
const CHICAGO: Place = { label: "Chicago, Illinois", lat: 41.8756, lon: -87.6244 };

/** Formats a date for a datetime-local input, in the browser's time zone. */
function toInputValue(time: number) {
  const offset = new Date(time).getTimezoneOffset() * 60_000;
  return new Date(time - offset).toISOString().slice(0, 16);
}

async function resolve(value: PlaceValue): Promise<Place> {
  if (value.place) return value.place;
  const [first] = await searchPlaces(value.label);
  if (!first) throw new Error(`Couldn't find “${value.label}”. Try a nearby city.`);
  return first;
}

type Props = { busy: boolean; onSubmit: (getTrip: () => Promise<Trip>) => void };

export function TripForm({ busy, onSubmit }: Props) {
  const [origin, setOrigin] = useState<PlaceValue>({ label: DENVER.label, place: DENVER });
  const [destination, setDestination] = useState<PlaceValue>({ label: CHICAGO.label, place: CHICAGO });
  const [departure, setDeparture] = useState(() => toInputValue(Date.now()));
  const [load, setLoad] = useState("42000");
  const [interval, setInterval] = useState(25);

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(async () => {
      const [from, to] = await Promise.all([resolve(origin), resolve(destination)]);
      setOrigin({ label: from.label, place: from });
      setDestination({ label: to.label, place: to });
      return {
        origin: from,
        destination: to,
        departure: new Date(departure).toISOString(),
        loadLb: Number(load),
        intervalMiles: interval,
      };
    });
  }

  return (
    <form className="trip-form" onSubmit={submit}>
      <PlaceInput label="Origin" value={origin} onChange={setOrigin} />
      <PlaceInput label="Destination" value={destination} onChange={setDestination} />
      <div className="field-row">
        <div className="field">
          <label htmlFor="departure">Departure ({TIME_ZONE})</label>
          <input
            id="departure"
            type="datetime-local"
            required
            value={departure}
            onChange={(event) => setDeparture(event.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="load">Load weight (lb)</label>
          <input
            id="load"
            type="number"
            required
            min={0}
            max={100000}
            step={1}
            value={load}
            onChange={(event) => setLoad(event.target.value)}
          />
        </div>
      </div>
      <fieldset className="segmented">
        <legend>Check weather every</legend>
        {INTERVALS.map((miles) => (
          <label key={miles}>
            <input
              type="radio"
              name="interval"
              checked={interval === miles}
              onChange={() => setInterval(miles)}
            />
            <span>{miles} mi</span>
          </label>
        ))}
      </fieldset>
      <button className="primary" disabled={busy}>
        {busy ? "Checking routes and weather…" : "Find safest route"}
      </button>
    </form>
  );
}
