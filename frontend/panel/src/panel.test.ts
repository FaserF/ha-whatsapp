import { describe, expect, it } from "vitest";
import { resolveInitialPanelRoute } from "@faserf/ha-ui";

describe("ha-whatsapp", () => {
  it("resolves initial panel route", () => {
    expect(resolveInitialPanelRoute({ startTab: "overview" }, "")).toEqual({
      tab: "overview",
      sysTab: "config",
    });
  });
});
