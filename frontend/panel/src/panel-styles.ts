import { css } from "lit";

export const whatsappPanelStyles = css`
  .wa-stack { display: flex; flex-direction: column; gap: var(--space-4, 16px); }
  .wa-kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
    grid-auto-rows: 1fr;
    gap: var(--space-3, 12px);
    align-items: stretch;
  }
  .wa-kpi-grid > *, .wa-kpi-grid .ha-bento-card {
    height: 100%;
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }
  .wa-split-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
    gap: var(--space-3, 12px);
  }
  .wa-section-title {
    margin: 0 0 var(--space-2, 8px);
    font-size: 0.78rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--muted);
  }
  .wa-card {
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: var(--radius-lg, 14px);
    padding: var(--space-4, 16px);
  }
  .wa-form-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: var(--space-2, 8px);
    align-items: end;
  }
  .wa-field { display: flex; flex-direction: column; gap: 4px; }
  .wa-label { font-size: 0.74rem; font-weight: 600; color: var(--muted); }
  .wa-input {
    width: 100%;
    box-sizing: border-box;
    padding: 8px 11px;
    border-radius: var(--radius-md, 10px);
    border: 1px solid var(--line);
    background: var(--surface-2, var(--surface));
    color: var(--ink);
    font-size: 0.85rem;
  }
  .wa-actions-row { display: flex; flex-wrap: wrap; gap: var(--space-2, 8px); margin-top: var(--space-3, 12px); }
  .wa-btn {
    border: 1px solid var(--ha-ui-glass-border, var(--faserf-border, var(--line)));
    background: var(--ha-ui-glass-bg, var(--faserf-surface-2, var(--surface)));
    color: var(--faserf-text, var(--ink));
    border-radius: var(--radius-full, 999px);
    padding: 7px 14px;
    font-size: 0.8rem;
    font-weight: 600;
    cursor: pointer;
    transition: transform 140ms ease, border-color 140ms ease;
  }
  .wa-btn:hover:not(:disabled) { transform: translateY(-1px); border-color: var(--accent); }
  .wa-btn:focus-visible, .wa-input:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }
  .wa-btn:disabled { opacity: 0.45; cursor: not-allowed; }
  @media (prefers-reduced-motion: reduce) {
    .wa-btn { transition: none; }
    .wa-btn:hover:not(:disabled) { transform: none; }
  }
  .wa-btn-primary {
    background: var(--accent);
    border-color: var(--accent);
    color: var(--accent-ink, var(--surface));
  }
  .wa-entity-list { display: flex; flex-direction: column; gap: var(--space-2, 8px); }
  .wa-entity-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: var(--space-3, 12px);
    padding: 9px 12px;
    border-radius: var(--radius-md, 10px);
    background: var(--surface-2, var(--surface));
    border: 1px solid var(--line);
  }
  .wa-entity-meta { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .wa-entity-name {
    font-size: 0.84rem;
    font-weight: 600;
    color: var(--ink);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .wa-entity-id {
    font-size: 0.72rem;
    font-family: var(--font-mono, monospace);
    color: var(--muted);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .wa-entity-val {
    display: flex;
    align-items: center;
    gap: var(--space-2, 8px);
    font-size: 0.84rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .wa-num { font-variant-numeric: tabular-nums; }
  .wa-muted { font-size: 0.82rem; color: var(--muted); margin: 0; }
  .wa-feedback { font-size: 0.78rem; color: var(--ok); margin: var(--space-2, 8px) 0 0; }
  .wa-feedback-err { color: var(--err); }
  svg text { fill: currentColor !important; }
  :host {
    --faserf-text: currentColor;
    --faserf-text-muted: currentColor;
  }
`;
