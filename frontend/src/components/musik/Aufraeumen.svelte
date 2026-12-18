<script lang="ts">
  // Aufräumen (RAD-182, Entwurf 01 Bild 4): Titel mit mehreren Fassungen; die beste bleibt, schwächere gehen durch
  // 1 Sekunde Halten (HaltenTaste, der Pfad steht in der Zeile) in den Papierkorb der Kellerwolke (ohne Sperre); jede
  // Fassung lässt sich probehören, und im Kopf geht der ganze Titel weg. Darunter frühere Sperren zum Zurücknehmen.
  // Oben die Bereinigung aus dem Netz (17.12.2026): fehlende Bilder suchen, Albumangaben abgleichen; der Abgleich ändert
  // nichts selbst, seine Unterschiede stehen als Vorschläge zum Annehmen oder Verwerfen darunter.
  import RundTaste from "./RundTaste.svelte";
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, type Doppel, type Fassung, type Sperre, type Zusammenfuehrung } from "../../lib/musik/quelle";
  import { musik } from "../../lib/musik/zustand.svelte";
  import Guete from "./Guete.svelte";
  import HaltenTaste from "../bausteine/HaltenTaste.svelte";
  import { bereinigung, type Lauf } from "../../lib/musik/bereinigung.svelte";
  import { fassungenProbehoeren, laufendeFassung } from "../../lib/musik/spielen.svelte";

  let doppel = $state<Doppel[] | null>(null);
  let sperren = $state<Sperre[]>([]);
  let gaeste = $state<Zusammenfuehrung[]>([]);
  /** so viele Zeilen zeigt die Liste, der Rest kommt auf Wunsch (es können Hunderte sein) */
  let gaesteSicht = $state(30);

  $effect(() => {
    void musik.fassung;
    void musikquelle.zusammenfuehrungen().then((z) => (gaeste = z)).catch((f: Error) => actions.showToast(f.message, "error"));
  });

  async function zusammenfuehren(ids: string[]) {
    try {
      const { zahl } = await musikquelle.zusammenfuehren(ids);
      actions.showToast(t("musik.zusammengefuehrt", { n: zahl }), "success");
      musik.geaendert();
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }

  $effect(() => {
    void musik.fassung;
    void Promise.all([musikquelle.doppel(), musikquelle.sperren()]).then(([d, s]) => { doppel = d; sperren = s; })
      .catch((f: Error) => actions.showToast(f.message, "error"));
  });

  $effect(() => { void bereinigung.laden().catch((f: Error) => actions.showToast(f.message, "error")); });

  const b = $derived(bereinigung.stand);
  const vorschlagszahl = $derived(bereinigung.vorschlaege.reduce((n, a) => n + a.aenderungen.length, 0));
  const lauftext = (lauf: Lauf) => {
    const a = bereinigung.auftraege[lauf];
    return `${Math.round((a?.fortschritt ?? 0) * 100)} % · ${a?.schritt ?? ""}`;
  };
  const wert = (w: string) => (w === "" ? "-" : w);

  /** Taste eines Laufs: läuft er, stoppt sie ihn; gestoppt setzt sie fort; sonst startet sie ihn */
  async function bedienen(lauf: Lauf) {
    try {
      if (bereinigung.offen(lauf)) await bereinigung.stoppen(lauf);
      else if (bereinigung.gestoppt(lauf)) await bereinigung.fortsetzen(lauf);
      else await bereinigung.starten(lauf);
    } catch (f) { actions.showToast((f as Error).message, "error"); }
  }

  async function entscheiden(annehmen: boolean, ids: string[]) {
    try { await (annehmen ? bereinigung.annehmen(ids) : bereinigung.verwerfen(ids)); } catch (f) { actions.showToast((f as Error).message, "error"); }
  }

  const mb = (b: number) => (b / 1_000_000).toFixed(1).replace(".", ",") + " MB";
  const guete = (f: Fassung) => f.verlustfrei ? `${f.format} ${f.bits ?? 16}/${Math.round((f.rate ?? 44100) / 1000)}` : `${f.format} ${f.kbit ?? ""}`;

  async function entfernen(f: Fassung) {
    try {
      await musikquelle.fassungEntfernen(f.id);
      actions.showToast(t("musik.fassungWeg"), "success");
      musik.geaendert();
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }

  async function schwaechereEntfernen(schwaechere: Fassung[]) {
    let weg = 0;
    try {
      for (const f of schwaechere) { await musikquelle.fassungEntfernen(f.id); weg++; }
      actions.showToast(t("musik.fassungenWeg", { n: weg }), "success");
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    } finally {
      if (weg) musik.geaendert();
    }
  }

  async function zuruecknehmen(s: Sperre) {
    try {
      await musikquelle.sperreAufheben(s.id);
      musik.geaendert();
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }
</script>

{#snippet laufTaste(lauf: Lauf, start: string, symbol: string, nichtsZuTun: boolean)}
  {@const offen = bereinigung.offen(lauf)}
  {@const gestoppt = bereinigung.gestoppt(lauf)}
  {@const text = offen ? t("musik.stoppen") : gestoppt ? t("musik.fortsetzen") : start}
  <span class="mu-akt"><RundTaste symbol={offen ? "stop" : gestoppt ? "play" : symbol.replace(/^fa-/, "")} {text}
    gesperrt={!offen && !gestoppt && nichtsZuTun} onclick={() => bedienen(lauf)} /></span>
{/snippet}

<div class="mu-spalte">
  <div class="mu-abschnitt"><h3>{t("musik.bereinigung")}</h3><span>{t("musik.bereinigungHilfe")}</span></div>
  {#if b}
    <div class="mu-gruppe">
      <div class="mu-bereinigung">
        <span class="zeichen"><i class="fa-solid fa-image"></i></span>
        <span><b>{t("musik.bilderFehlen", { alben: b.alben_ohne_bild, kuenstler: b.kuenstler_ohne_bild })}</b>
          <small>{bereinigung.auftraege.bilder?.zustand === "laeuft" ? lauftext("bilder") : bereinigung.gestoppt("bilder") ? t("musik.gestoppt") : t("musik.bilderHilfe")}</small></span>
        {@render laufTaste("bilder", t("musik.bilderSuchen"), "fa-magnifying-glass", !(b.alben_ohne_bild + b.kuenstler_ohne_bild))}
      </div>
      <div class="mu-bereinigung">
        <span class="zeichen"><i class="fa-solid fa-scale-balanced"></i></span>
        <span><b>{t("musik.abgleichStand", { n: b.abgeglichen, von: b.alben })}</b>
          <small>{bereinigung.auftraege.abgleich?.zustand === "laeuft" ? lauftext("abgleich") : bereinigung.gestoppt("abgleich") ? t("musik.gestoppt") : t("musik.abgleichHilfe")}</small></span>
        {@render laufTaste("abgleich", t("musik.abgleichen"), "fa-scale-balanced", b.abgeglichen >= b.alben)}
      </div>
    </div>
  {/if}
  {#if vorschlagszahl}
    <div class="mu-abschnitt" style="margin-top:14px"><h3>{t("musik.vorschlaege")} · {vorschlagszahl}</h3>
      <span class="mu-akt"><RundTaste symbol="check-double" text={t("musik.alleAnnehmen")} onclick={() => entscheiden(true, bereinigung.vorschlaege.flatMap((a) => a.aenderungen.map((x) => x.id)))} /></span></div>
    {#each bereinigung.vorschlaege as a (a.art + a.gruppe)}
      <div class="mu-gruppe">
        <div class="mu-z"><button type="button" class="mu-chip link mu-kopf-zurueck" style="padding:0;background:none"
          onclick={() => actions.navigateTo(a.art === "album" ? `/musik/album/${a.gruppe}` : `/musik/kuenstler/${a.gruppe}`)}><b><i
            class="fa-solid fa-{a.art === 'album' ? 'compact-disc' : 'user'}" title={t(a.art === "album" ? "musik.album" : "musik.kuenstler")}></i> {a.name}</b></button>
          {#if a.art === "album" && a.kuenstler}<small><i class="fa-solid fa-user"></i> {a.kuenstler}</small>{/if}
          <!-- Herkunft: Alben kommen aus dem Abgleich mit dem Musikarchiv, Künstler aus der Prüfung der Dateinamen -->
          <small>{t(a.art === "album" ? "musik.vorschlagArchiv" : "musik.vorschlagPruefung")}</small>
          <span class="mu-akt">
            <RundTaste symbol="check" text={t("musik.annehmen")} onclick={() => entscheiden(true, a.aenderungen.map((x) => x.id))} />
            <RundTaste symbol="xmark" text={t("musik.verwerfen")} onclick={() => entscheiden(false, a.aenderungen.map((x) => x.id))} />
          </span></div>
        {#each a.aenderungen as x (x.id)}
          <div class="mu-vorschlag">
            <!-- was sich ändert und woran; der Titelname steht nur, wenn er nicht selbst der alte Wert ist -->
            <span class="feld">{t(`musik.aenderung_${x.feld}`)}</span>
            <span class="ort" title={x.titel}>{x.feld === "titel" || !x.titel ? "" : x.titel}</span>
            <span class="wechsel"><s>{wert(x.alt)}</s> <i class="fa-solid fa-arrow-right"></i> <b>{wert(x.neu)}</b></span>
            <span class="mu-akt">
              <RundTaste symbol="check" text={t("musik.annehmen")} onclick={() => entscheiden(true, [x.id])} />
              <RundTaste symbol="xmark" text={t("musik.verwerfen")} onclick={() => entscheiden(false, [x.id])} />
            </span>
          </div>
        {/each}
      </div>
    {/each}
  {/if}

  <!-- Künstler mit Gästen im Namen ("50 Cent, Akon", Nutzer 18.12.2026): Vorschau, dann einzeln oder alle auf einmal -->
  {#if gaeste.length}
    <div class="mu-abschnitt" style="margin-top:18px"><h3>{t("musik.kuenstlerGaeste")} · {gaeste.length}</h3><span>{t("musik.kuenstlerGaesteHilfe")}</span>
      <span class="mu-akt"><RundTaste symbol="check-double" text={t("musik.alleZusammenfuehren")} onclick={() => zusammenfuehren(gaeste.map((z) => z.kuenstler_id))} /></span></div>
    <div class="mu-gruppe">
      {#each gaeste.slice(0, gaesteSicht) as z (z.kuenstler_id)}
        <div class="mu-vorschlag mu-gast">
          <span class="ort" title={z.name}>{z.name}</span>
          <span class="wechsel"><i class="fa-solid fa-arrow-right"></i> <b>{z.ziel}</b>{#if !z.ziel_id} <i class="fa-solid fa-plus" title={t("musik.kuenstlerEntsteht")}></i>{/if}</span>
          <span class="mess">{t("musik.titelZahl", { n: z.titelzahl })}</span>
          <span class="mu-akt"><RundTaste symbol="check" text={t("musik.zusammenfuehren")} onclick={() => zusammenfuehren([z.kuenstler_id])} /></span>
        </div>
      {/each}
      {#if gaeste.length > gaesteSicht}
        <button type="button" class="knopf mu-mehr" onclick={() => (gaesteSicht += 100)}>{t("musik.weitere", { n: gaeste.length - gaesteSicht })}</button>
      {/if}
    </div>
  {/if}

  <div class="mu-abschnitt" style="margin-top:18px"><h3>{t("musik.doppel")}</h3><span>{t("musik.doppelHilfe")}</span></div>
  {#if doppel && !doppel.length}<div class="mu-hinweis"><i class="fa-solid fa-circle-check"></i>{t("musik.keineDoppel")}</div>{/if}
  {#each doppel ?? [] as d (d.titel.id)}
    <div class="mu-gruppe">
      <div class="mu-z"><b>{d.titel.kuenstler} - {d.titel.titel}</b><small>{t("musik.fassungenZahl", { n: d.fassungen.length })}</small>
        <!-- alle schwächeren Fassungen auf einmal, die beste bleibt (Nutzer 18.12.2026: "löscht das alles oder lässt das den
             letzten übrig?", gewählt: "Alle schwächeren weg"); den ganzen Titel löscht das Titelmenü -->
        <span class="mu-akt"><HaltenTaste klasse="rund" titel={t("common.halten", { was: t("musik.schwaechereLoeschen") })}
          vorschau={async () => t("musik.fassungHinweis", { pfad: d.fassungen.slice(1).map((f) => f.pfad).join("\n") })}
          onausgeloest={() => schwaechereEntfernen(d.fassungen.slice(1))}><i class="fa-solid fa-trash-can rh-loeschen"></i></HaltenTaste></span></div>
      {#each d.fassungen as f, i (f.id)}
        <div class="mu-fassung" class:gewinner={i === 0} style="grid-template-columns: 22px 112px minmax(0, 1fr) 90px auto 64px">
          <span class="zeichen"><i class="fa-solid fa-{i === 0 ? 'star' : 'clone'}"></i></span><Guete beste={guete(f)} />
          <span class="ort" title={f.pfad}>{#if f.zusatz}<b>{f.zusatz}</b> · {/if}{f.pfad}</span><span class="mess">{mb(f.groesse)}</span>
          <span class="mu-akt"><RundTaste symbol={`${laufendeFassung() === f.id ? 'stop' : 'play'}`} text={t(laufendeFassung() === f.id ? "musik.probeAus" : "musik.probehoeren")} an={laufendeFassung() === f.id} onclick={() => fassungenProbehoeren(d.titel, d.fassungen, f, guete)} /></span>
          {#if i === 0}<span class="folge">{t("musik.bleibt")}</span>
          {:else}<span class="mu-akt"><HaltenTaste klasse="rund" titel={`${t("musik.langeDruecken")}\n${f.pfad}`} onausgeloest={() => entfernen(f)}><i class="fa-solid fa-trash-can"></i></HaltenTaste></span>{/if}
        </div>
      {/each}
    </div>
  {/each}

  <!-- Löschen sperrt nicht mehr (17.12.2026): die Sperrliste erscheint nur, solange frühere Sperren zum Zurücknehmen da sind -->
  {#if sperren.length}<div class="mu-abschnitt" style="margin-top:18px"><h3>{t("musik.sperrliste")}</h3><span>{t("musik.sperrlisteHilfe")}</span></div>{/if}
  {#each sperren as s (s.id)}
    <div class="mu-sperre"><span><b>{s.titel}</b> · {s.kuenstler}</span><span>{new Date(s.gesperrt_am.replace(" ", "T") + "Z").toLocaleDateString()}</span>
      <RundTaste symbol="rotate-left" text={t("musik.zuruecknehmen")} onclick={() => zuruecknehmen(s)} /></div>
  {/each}
</div>
