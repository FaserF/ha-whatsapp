import { describe, expect, it } from "vitest";
import { resolveInitialPanelRoute, type HaRepoMeta } from "@faserf/ha-ui";
import { renderCustomView } from "./views/custom-view";

const mockMeta = {
  name: "WhatsApp",
  domain: "whatsapp",
  version: "10.0.0",
  readmeSections: [],
  panelConfig: { customSubpage: { label: "WhatsApp Console" } },
} as unknown as HaRepoMeta;

describe("ha-whatsapp", () => {
  it("resolves initial panel route", () => {
    expect(resolveInitialPanelRoute({ startTab: "overview" }, "")).toEqual({
      tab: "overview",
      sysTab: "config",
    });
  });

  it("renders empty state via renderAsyncView when no entities loaded", () => {
    const tpl = renderCustomView(mockMeta, undefined, {
      entities: [],
      devices: {},
      query: "",
      platformFilter: "all",
      expandedEntityIds: {},
    });
    expect(tpl.values.length).toBeGreaterThan(0);
  });

  it("renders ready flagship console when entities exist", () => {
    const hass = {
      states: {
        "sensor.whatsapp_messages": { entity_id: "sensor.whatsapp_messages", state: "42", attributes: { friendly_name: "Messages" } },
        "switch.whatsapp_active": { entity_id: "switch.whatsapp_active", state: "on", attributes: { friendly_name: "Active" } },
      },
    };
    const tpl = renderCustomView(mockMeta, hass as never, {
      entities: [
        { entity_id: "sensor.whatsapp_messages", name: "Messages" },
        { entity_id: "switch.whatsapp_active", name: "Active" },
      ] as never,
      devices: {},
      query: "",
      platformFilter: "all",
      expandedEntityIds: {},
    });
    expect(tpl.values.length).toBeGreaterThan(0);
  });
});
