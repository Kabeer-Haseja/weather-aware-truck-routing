import type { Route } from "../lib/api";
import { formatDate, formatDuration, formatMiles, formatTime } from "../lib/format";
import { RISKS } from "../lib/risk";
import { RiskLabel } from "./RiskLabel";

type Props = { route: Route; recommended: boolean; selected: boolean; onSelect: (name: string) => void };

export function RouteCard({ route, recommended, selected, onSelect }: Props) {
  const mix = route.miles_by_risk.map((miles, risk) => ({ miles, risk })).filter(({ miles }) => miles > 0);
  return (
    <article className={selected ? "route-card selected" : "route-card"}>
      <button className="route-summary" aria-expanded={selected} onClick={() => onSelect(route.name)}>
        <span className="route-title">
          <strong>Route {route.name}</strong>
          {recommended && <span className="badge">Recommended</span>}
        </span>
        <span className="route-time">{formatDuration(route.seconds)}</span>
        <span className="muted">
          {formatMiles(route.miles)}, arrives {formatDate(route.arrival)}
        </span>
        <span className="risk-bar" aria-hidden>
          {mix.map(({ miles, risk }) => (
            <i key={risk} style={{ flexGrow: miles, background: RISKS[risk].color }} />
          ))}
        </span>
        <span className="risk-mix">
          {mix.map(({ miles, risk }) => (
            <span key={risk}>
              <RiskLabel risk={risk} /> {formatMiles(miles)}
            </span>
          ))}
        </span>
        <span className="muted">Average risk {route.average_risk.toFixed(2)} out of 4</span>
      </button>
      {selected && (
        <div className="checkpoints">
          <table>
            <thead>
              <tr>
                <th>Mile</th>
                <th>ETA</th>
                <th>Wind mph</th>
                <th>Rain in/hr</th>
                <th>Snow in/hr</th>
                <th>Risk</th>
              </tr>
            </thead>
            <tbody>
              {route.checkpoints.map((checkpoint) => (
                <tr key={checkpoint.mile}>
                  <td>{Math.round(checkpoint.mile)}</td>
                  <td>{formatTime(checkpoint.eta)}</td>
                  <td>{Math.round(checkpoint.wind)}</td>
                  <td>{checkpoint.rain.toFixed(2)}</td>
                  <td>{checkpoint.snow.toFixed(2)}</td>
                  <td>
                    <RiskLabel risk={checkpoint.risk} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </article>
  );
}
