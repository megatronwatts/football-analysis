"use client";

/** The on/off switches of the Settings screens. A real checkbox underneath, so keyboards and screen readers work. */
export function Switch({ checked, onChange, label, hint, disabled }: {
  checked: boolean; onChange: (v: boolean) => void; label: string; hint?: string; disabled?: boolean;
}) {
  return (
    <label className="switch-row">
      <span><b>{label}</b>{hint && <small className="muted block-line">{hint}</small>}</span>
      <input type="checkbox" role="switch" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      <i className="slider" aria-hidden="true" />
    </label>
  );
}
