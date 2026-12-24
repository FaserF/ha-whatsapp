import { nothing, type TemplateResult } from "lit";
import {
  type AutoOverviewCallbacks,
  type AutoOverviewState,
  type HaRepoMeta,
  type OverviewHassApi,
  fmtNumber,
  fmtPercent,
  renderAutoOverview,
  renderBriefingStrip,
} from "@faserf/ha-ui";

export function renderHomeView(
  hass: OverviewHassApi | undefined,
  meta: HaRepoMeta,
  state: AutoOverviewState,
  callbacks: AutoOverviewCallbacks,
): TemplateResult {
  const states = hass?.states ?? {};
  const total = state.entities.length;
  const online = state.entities.filter((e) => {
    const s = states[e.entity_id]?.state;
    return s && s !== "unavailable" && s !== "unknown";
  }).length;
  const pct = total > 0 ? online / total : 0;

  return renderAutoOverview(hass, meta, state, callbacks, {
    beforeDevicesSlot:
      total > 0
        ? renderBriefingStrip([
            { id: "entities", text: `${fmtNumber(total)} entities tracked`, tone: "accent" },
            { id: "online", text: `${fmtNumber(online)} online`, tone: online === total ? "pos" : "warn" },
            { id: "health", text: `${fmtPercent(pct, { maximumFractionDigits: 0 })} health`, tone: pct >= 0.8 ? "pos" : "warn" },
          ])
        : nothing,
  });
}
