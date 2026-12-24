import { customElement, state } from "lit/decorators.js";
import repoMeta from "virtual:ha-repo-meta";
import { HaPanelBase, type HaRepoMeta, haChartStyles, haFintechStyles } from "@faserf/ha-ui";
import { whatsappPanelStyles } from "./panel-styles";
import { renderCustomView } from "./views/custom-view";
import { renderHomeView } from "./views/home-view";

interface HassServiceApi {
  callService?: (domain: string, service: string, data?: Record<string, unknown>) => Promise<unknown>;
}

@customElement("whatsapp-panel")
export class HaIntegrationPanel extends HaPanelBase {
  static styles = [...HaPanelBase.baseStyles, haFintechStyles, haChartStyles, whatsappPanelStyles];

  @state() private _targetRecipient = "";
  @state() private _draftMessage = "";
  @state() private _actionStatus = "";
  @state() private _actionError = false;

  protected get repoMeta(): HaRepoMeta {
    return repoMeta;
  }

  private async _callAction(domain: string, service: string, data?: Record<string, unknown>): Promise<void> {
    const caller = (this.hass as HassServiceApi | undefined)?.callService;
    if (!caller) {
      this._actionStatus = "Home Assistant service API unavailable.";
      this._actionError = true;
      return;
    }
    try {
      await caller(domain, service, data);
      this._actionStatus = `Executed ${domain}.${service}`;
      this._actionError = false;
      if (service === "send_message") {
        this._draftMessage = "";
      }
    } catch (err) {
      this._actionStatus = err instanceof Error ? err.message : `Failed ${domain}.${service}`;
      this._actionError = true;
    }
  }

  protected renderHomeSection() {
    return renderHomeView(this.hass, repoMeta, this._overview, this.getOverviewCallbacks());
  }

  protected renderCustomSection() {
    return renderCustomView(repoMeta, this.hass, this._overview, {
      onRefresh: () => this.getOverviewCallbacks().onReload(),
      onCallService: (d, s, data) => void this._callAction(d, s, data),
      targetRecipient: this._targetRecipient,
      draftMessage: this._draftMessage,
      onRecipientChange: (val) => {
        this._targetRecipient = val;
      },
      onDraftChange: (val) => {
        this._draftMessage = val;
      },
      actionStatus: this._actionStatus,
      actionError: this._actionError,
    });
  }
}
