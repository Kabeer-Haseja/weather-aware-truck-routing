import { useEffect, useId, useState } from "react";
import { type Place, searchPlaces } from "../lib/api";

/** Text the user typed, plus coordinates once a suggestion is picked. */
export type PlaceValue = { label: string; place?: Place };

type Props = { label: string; value: PlaceValue; onChange: (value: PlaceValue) => void };

export function PlaceInput({ label, value, onChange }: Props) {
  const id = useId();
  const [options, setOptions] = useState<Place[]>([]);
  const [active, setActive] = useState(0);
  const query = value.place ? "" : value.label.trim();

  useEffect(() => {
    setOptions([]);
    if (query.length < 2) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      searchPlaces(query, controller.signal)
        .then((places) => {
          setOptions(places);
          setActive(0);
        })
        .catch(() => {}); // submitting the form searches again and reports any error
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query]);

  const pick = (place: Place) => onChange({ label: place.label, place });

  function onKeyDown(event: React.KeyboardEvent) {
    if (!options.length) return;
    if (event.key === "ArrowDown") setActive((active + 1) % options.length);
    else if (event.key === "ArrowUp") setActive((active - 1 + options.length) % options.length);
    else if (event.key === "Enter") pick(options[active]);
    else if (event.key === "Escape") setOptions([]);
    else return;
    event.preventDefault();
  }

  return (
    <div className="field place">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        role="combobox"
        aria-expanded={options.length > 0}
        aria-controls={`${id}-list`}
        aria-activedescendant={options.length ? `${id}-${active}` : undefined}
        autoComplete="off"
        required
        placeholder="City or address"
        value={value.label}
        onChange={(event) => onChange({ label: event.target.value })}
        onKeyDown={onKeyDown}
        onBlur={() => setOptions([])}
      />
      {options.length > 0 && (
        <ul id={`${id}-list`} role="listbox">
          {options.map((place, i) => (
            <li
              key={place.label}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseEnter={() => setActive(i)}
              onMouseDown={(event) => {
                event.preventDefault(); // keep focus so blur doesn't close the list first
                pick(place);
              }}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
