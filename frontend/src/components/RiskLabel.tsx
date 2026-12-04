import { RISKS } from "../lib/risk";

export function RiskLabel({ risk }: { risk: number }) {
  return (
    <span className="risk-label">
      <i style={{ background: RISKS[risk].color }} />
      {RISKS[risk].label}
    </span>
  );
}
