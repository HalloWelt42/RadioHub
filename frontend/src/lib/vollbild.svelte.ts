// Vollbild der ganzen Seite, geteilt von Partymodus und Countdown. Das iPhone kennt es für Webseiten nicht; dort ist
// `moeglich` aus und die Taste fehlt.
class Vollbild {
  readonly moeglich = typeof document !== "undefined" && !!document.fullscreenEnabled;
  an = $state(false);

  constructor() {
    if (this.moeglich) document.addEventListener("fullscreenchange", () => (this.an = !!document.fullscreenElement));
  }

  async setzen(an: boolean): Promise<void> {
    if (!this.moeglich || an === !!document.fullscreenElement) return;
    try {
      if (an) await document.documentElement.requestFullscreen({ navigationUI: "hide" }); else await document.exitFullscreen();
    } catch { /* vom Browser abgelehnt: es bleibt beim Fenster */ }
  }

  umschalten(): Promise<void> { return this.setzen(!document.fullscreenElement); }
}

export const vollbild = new Vollbild();
