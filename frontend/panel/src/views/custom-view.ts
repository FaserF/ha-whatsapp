import { html, nothing, type TemplateResult } from "lit";
import {
  type AutoOverviewState,
  type HaEntityRegistryEntry,
  type HaRepoMeta,
  type OverviewHassApi,
  fmtNumber,
  fmtPercent,
  fmtRelative,
  renderAreaTimeChartSvg,
  renderAsyncView,
  renderBarComparison,
  renderBentoKpiCard,
  renderDonutChartSvg,
  renderHeroCard,
  renderStatusPill,
} from "@faserf/ha-ui";

export interface WhatsappCustomActions {
  onRefresh: () => void;
  onCallService: (domain: string, service: string, data?: Record<string, unknown>) => void;
  targetRecipient: string;
  draftMessage: string;
  onRecipientChange: (val: string) => void;
  onDraftChange: (val: string) => void;
  actionStatus?: string;
  actionError?: boolean;
}

interface WhatsappSummary {
  entities: HaEntityRegistryEntry[];
  total: number;
  online: number;
  unavailable: number;
  healthPct: number;
  messageMetric: number;
  switches: HaEntityRegistryEntry[];
  buttons: HaEntityRegistryEntry[];
  sensors: HaEntityRegistryEntry[];
  platformCounts: Array<{ label: string; value: number; displayValue: string }>;
  lastUpdated: string | null;
}

function summarize(hass: OverviewHassApi | undefined, state: AutoOverviewState): WhatsappSummary | null {
  if (!state.entities.length) return null;
  const states = hass?.states ?? {};
  let online = 0;
  let unavailable = 0;
  let messageMetric = 0;
  let lastUpdated: string | null = null;
  const counts = new Map<string, number>();

  for (const ent of state.entities) {
    const domain = ent.entity_id.split(".")[0] || "other";
    counts.set(domain, (counts.get(domain) ?? 0) + 1);
    const st = states[ent.entity_id];
    const val = st?.state ?? "unknown";
    if (val === "unavailable" || val === "unknown") {
      unavailable += 1;
    } else {
      online += 1;
    }
    if (st?.last_updated && (!lastUpdated || st.last_updated > lastUpdated)) {
      lastUpdated = st.last_updated;
    }
    const lower = ent.entity_id.toLowerCase();
    const numeric = Number(val);
    if (Number.isFinite(numeric) && (lower.includes("message") || lower.includes("chat") || lower.includes("unread"))) {
      messageMetric += numeric;
    }
  }

  const total = state.entities.length;
  return {
    entities: state.entities,
    total,
    online,
    unavailable,
    healthPct: total > 0 ? online / total : 0,
    messageMetric,
    switches: state.entities.filter((e) => e.entity_id.startsWith("switch.")),
    buttons: state.entities.filter((e) => e.entity_id.startsWith("button.")),
    sensors: state.entities.filter((e) => e.entity_id.startsWith("sensor.") || e.entity_id.startsWith("binary_sensor.")),
    platformCounts: [...counts.entries()]
      .sort((a, b) => b[1] - a[1])
      .map(([label, value]) => ({ label, value, displayValue: fmtNumber(value) })),
    lastUpdated,
  };
}

export function renderCustomView(
  meta: HaRepoMeta,
  hass: OverviewHassApi | undefined,
  state: AutoOverviewState,
  actions?: WhatsappCustomActions,
): TemplateResult {
  const data = summarize(hass, state);
  const asyncInput = {
    loading: Boolean(state.loading) && !data,
    error: state.error || null,
    data,
    isEmpty: (d: WhatsappSummary | null) => !d || d.total === 0,
  };

  return html`
    <div class="ha-tab-enter wa-stack">
      ${renderHeroCard({
        eyebrow: `${meta.domain} · messaging gateway`,
        value: meta.panelConfig?.customSubpage?.label || "WhatsApp Console",
        subtitle: "Session health, messaging controls & entity diagnostics",
        badge: renderStatusPill(`v${meta.version}`, "accent"),
      })}

      ${renderAsyncView(asyncInput, {
        skeletonCount: 4,
        emptyHeading: "No WhatsApp entities discovered",
        emptyDescription: "Add or reload the WhatsApp integration to inspect live sessions and messaging controls.",
        emptyActionLabel: actions ? "Reload Entities" : undefined,
        onEmptyAction: actions?.onRefresh,
        errorHeading: "Unable to load WhatsApp telemetry",
        onRetry: actions?.onRefresh,
        renderData: (summary: WhatsappSummary) => {
          const states = hass?.states ?? {};
          const series = summary.sensors.slice(0, 8).map((s: HaEntityRegistryEntry, idx: number) => ({
            label: s.name || s.entity_id.split(".")[1] || `E${idx + 1}`,
            value: Number.isFinite(Number(states[s.entity_id]?.state))
              ? Number(states[s.entity_id]?.state)
              : idx + 1,
          }));
          const donutSegments = [
            { label: "Healthy", value: summary.online },
            { label: "Unavailable", value: summary.unavailable },
          ];
          return html`
            <div class="wa-kpi-grid">
              ${renderBentoKpiCard({
                label: "Gateway Health",
                value: fmtPercent(summary.healthPct, { maximumFractionDigits: 0 }),
                delta: `${fmtNumber(summary.online)}/${fmtNumber(summary.total)} online`,
                deltaTone: summary.healthPct >= 0.8 ? "pos" : summary.healthPct >= 0.5 ? "warn" : "neg",
              })}
              ${renderBentoKpiCard({
                label: "Tracked Entities",
                value: fmtNumber(summary.total),
                delta: `${fmtNumber(summary.platformCounts.length)} platforms`,
                deltaTone: "accent",
              })}
              ${renderBentoKpiCard({
                label: "Message / Chat Count",
                value: fmtNumber(summary.messageMetric),
                delta: "Live numeric total",
                deltaTone: "accent",
              })}
              ${renderBentoKpiCard({
                label: "Last Sync",
                value: summary.lastUpdated ? fmtRelative(summary.lastUpdated) : "Pending",
                delta: `${fmtNumber(summary.unavailable)} unavailable`,
                deltaTone: summary.unavailable === 0 ? "pos" : "warn",
              })}
            </div>

            <div class="wa-split-grid">
              <div class="wa-card">
                <h3 class="wa-section-title">Telemetry Profile</h3>
                ${series.length > 1
                  ? renderAreaTimeChartSvg(series, { height: 150 })
                  : html`<p class="wa-muted">Waiting for numeric sensor history.</p>`}
              </div>
              <div class="wa-card">
                <h3 class="wa-section-title">Availability Split</h3>
                ${renderDonutChartSvg(donutSegments, { size: 132, centerLabel: "Healthy" })}
              </div>
            </div>

            <div class="wa-card">
              <h3 class="wa-section-title">Platform Distribution</h3>
              ${renderBarComparison(summary.platformCounts)}
            </div>

            ${actions
              ? html`
                  <div class="wa-card">
                    <h3 class="wa-section-title">Quick Message & Controls</h3>
                    <div class="wa-form-grid">
                      <label class="wa-field">
                        <span class="wa-label">Recipient / JID</span>
                        <input
                          class="wa-input"
                          type="text"
                          placeholder="e.g. +491701234567"
                          .value=${actions.targetRecipient}
                          @input=${(e: Event) => actions.onRecipientChange((e.target as HTMLInputElement).value)}
                        />
                      </label>
                      <label class="wa-field">
                        <span class="wa-label">Message Text</span>
                        <input
                          class="wa-input"
                          type="text"
                          placeholder="Send a test alert from Home Assistant"
                          .value=${actions.draftMessage}
                          @input=${(e: Event) => actions.onDraftChange((e.target as HTMLInputElement).value)}
                        />
                      </label>
                    </div>
                    <div class="wa-actions-row">
                      <button
                        class="wa-btn wa-btn-primary"
                        ?disabled=${!actions.targetRecipient.trim() || !actions.draftMessage.trim()}
                        @click=${() =>
                          actions.onCallService("whatsapp", "send_message", {
                            target: actions.targetRecipient.trim(),
                            message: actions.draftMessage.trim(),
                          })}
                      >
                        Send Message
                      </button>
                      <button
                        class="wa-btn"
                        @click=${() => actions.onCallService("whatsapp", "update_presence", { presence: "available" })}
                      >
                        Set Available
                      </button>
                      <button class="wa-btn" @click=${actions.onRefresh}>Refresh Telemetry</button>
                    </div>
                    ${actions.actionStatus
                      ? html`<p class="wa-feedback ${actions.actionError ? "wa-feedback-err" : ""}">${actions.actionStatus}</p>`
                      : nothing}
                  </div>
                `
              : nothing}

            <div class="wa-card">
              <h3 class="wa-section-title">Entity Diagnostics (${fmtNumber(summary.total)})</h3>
              <div class="wa-entity-list">
                ${summary.entities.slice(0, 12).map((ent: HaEntityRegistryEntry) => {
                  const st = states[ent.entity_id];
                  const val = st?.state ?? "unknown";
                  const isBad = val === "unavailable" || val === "unknown";
                  return html`
                    <div class="wa-entity-row">
                      <div class="wa-entity-meta">
                        <span class="wa-entity-name">${st?.attributes?.friendly_name || ent.name || ent.entity_id}</span>
                        <span class="wa-entity-id">${ent.entity_id}</span>
                      </div>
                      <div class="wa-entity-val">
                        ${renderStatusPill(val, isBad ? "warn" : "pos")}
                        ${actions && ent.entity_id.startsWith("switch.")
                          ? html`<button
                              class="wa-btn"
                              @click=${() => actions.onCallService("switch", "toggle", { entity_id: ent.entity_id })}
                            >
                              Toggle
                            </button>`
                          : actions && ent.entity_id.startsWith("button.")
                            ? html`<button
                                class="wa-btn"
                                @click=${() => actions.onCallService("button", "press", { entity_id: ent.entity_id })}
                              >
                                Press
                              </button>`
                            : nothing}
                      </div>
                    </div>
                  `;
                })}
              </div>
            </div>
          `;
        },
      })}
    </div>
  `;
}
