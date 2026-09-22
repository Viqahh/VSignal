/**
 * One label/value pair. Previously re-declared inside `SignalAiResultView`
 * and re-typed as raw markup in the scanner and analysis cards; consolidated
 * so a value renders identically everywhere.
 */
export function Stat({
  label,
  value,
}: {
  label: string;
  value: React.ReactNode;
}) {
  return (
    <div className="vs-stat">
      <span className="vs-stat__label">{label}</span>
      <span className="vs-stat__value">{value}</span>
    </div>
  );
}

/**
 * A label/value row for information that supports a decision without being
 * the decision -- entry source, timestamps, expiry. Visually quieter than
 * `Stat`, and much quieter than a primary metric (D141 §17).
 */
export function DefinitionRow({
  label,
  value,
}: {
  label: string;
  value: React.ReactNode;
}) {
  return (
    <div className="vs-def">
      <span className="vs-def__label">{label}</span>
      <span className="vs-def__value">{value}</span>
    </div>
  );
}
