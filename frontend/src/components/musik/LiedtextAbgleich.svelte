<script lang="ts">
  // Liedtext abgleichen (RAD-182, Nutzer 18.12.2026: "mehrere Möglichkeiten für die Korrektur", nach dem Vorbild des
  // Liedtext-Editors in TubeVault): auf einer Arbeitskopie
  //  - die ganze Spur verschieben (0,1 s früher/später, "Start hier": die erste Zeile beginnt jetzt),
  //  - jede Zeile: Zeit ±0,1 s, "beginnt jetzt", Text ändern, darunter einfügen, entfernen,
  //  - Mitklopfen: bei jeder Zeile tippen (oder Leertaste); so bekommt auch Text ohne Zeiten welche,
  //  - Rückgängig über alle Schritte.
  // Zeilen ohne Zeit werden beim Speichern zwischen ihre Nachbarn verteilt (sonst fielen sie beim Einlesen weg).
  // Gespeichert wird als LRC mit eingerechnetem Versatz (TubeVault rechnet ihn nicht ein und verliert ihn beim Speichern).
  import { t } from "../../lib/i18n.svelte.js";
  import type { Liedtext } from "../../lib/musik/quelle";
  import { aktuelleZeile } from "../../lib/musik/liedtext";
  import { abgleichAlsLrc, REAKTION_S, SCHRITT_S, zeitText, type Arbeitszeile } from "../../lib/musik/abgleich";
  import { anhaengen, tonelement } from "../../spieler/tonelement";

  let { text, gehoert = false, onhoeren, onspeichern, onabbrechen }: {
    text: Liedtext;
    /** der Text ist aus dem Gesang gehört: ein Vorschlag, den man Zeile für Zeile prüft */
    gehoert?: boolean;
    /** noch einmal hören (nur zum gehörten Vorschlag) */
    onhoeren?: () => void;
    onspeichern: (lrc: string) => void;
    onabbrechen: () => void;
  } = $props();

  // Arbeitskopie (einmal beim Öffnen; die Ansicht baut die Einheit für jeden Titel neu)
  let zeilen = $state<Arbeitszeile[]>([]);
  let versatz = $state(0);
  $effect.pre(() => {
    zeilen = text.zeilen.map((z) => ({ ab: z.ab, text: z.text }));
    versatz = 0;
  });

  // Rückgängig: Stand vor jeder Änderung
  let verlauf = $state<{ zeilen: Arbeitszeile[]; versatz: number }[]>([]);
  /** Zeile, deren Text gerade getippt wird: eine Folge von Tastendrücken ist ein Schritt fürs Rückgängig */
  let tippt = -1;
  function merken() {
    tippt = -1;
    verlauf.push({ zeilen: zeilen.map((z) => ({ ...z })), versatz });
    if (verlauf.length > 200) verlauf.shift();
  }
  function rueckgaengig() {
    const vorher = verlauf.pop();
    if (!vorher) return;
    zeilen = vorher.zeilen;
    versatz = vorher.versatz;
    tippt = -1;
  }

  let zeit = $state(0);
  $effect(() => {
    const ton = tonelement();
    const stellen = () => (zeit = ton.currentTime || 0);
    stellen();
    return anhaengen({ timeupdate: stellen, seeked: stellen });
  });
  const jetztSek = () => tonelement().currentTime || 0;

  // Vorschau mit Versatz: welche Zeile gerade dran ist
  const mitVersatz = $derived(zeilen.map((z) => ({ ab: z.ab === null ? null : z.ab + versatz, text: z.text })));
  const jetzt = $derived(aktuelleZeile(mitVersatz, zeit));

  function verschieben(um: number) {
    merken();
    versatz = Math.round((versatz + um) * 100) / 100;
  }
  function versatzNull() {
    if (!versatz) return;
    merken();
    versatz = 0;
  }
  /** die erste Zeile mit Zeit beginnt jetzt; alle anderen rücken mit */
  function startHier() {
    const erste = zeilen.find((z) => z.ab !== null);
    if (!erste) return;
    merken();
    versatz = Math.round((jetztSek() - erste.ab!) * 100) / 100;
  }

  function zeileUm(i: number, um: number) {
    const z = zeilen[i];
    merken();
    z.ab = Math.max(0, Math.round(((z.ab ?? Math.max(0, jetztSek() - versatz)) + um) * 100) / 100);
  }
  function zeileJetzt(i: number) {
    merken();
    zeilen[i].ab = Math.max(0, Math.round((jetztSek() - versatz) * 100) / 100);
  }
  function einfuegen(i: number) {
    merken();
    const a = zeilen[i].ab, b = zeilen[i + 1]?.ab ?? null;
    zeilen.splice(i + 1, 0, { ab: a !== null && b !== null ? Math.round(((a + b) / 2) * 100) / 100 : null, text: "" });
  }
  function entfernen(i: number) {
    merken();
    zeilen.splice(i, 1);
  }
  /** vor der ersten Änderung am Text einer Zeile den Stand merken (vor der Eingabe, unabhängig vom Fokus) */
  function vorEingabe(i: number) {
    if (tippt === i) return;
    merken();
    tippt = i;
  }

  function springen(ab: number | null) {
    if (ab !== null) tonelement().currentTime = Math.max(0, ab + versatz);
  }

  // Mitklopfen: die markierte Zeile beginnt beim Tippen (abzüglich der Reaktionszeit), dann ist die nächste dran
  let klopfen = $state(false);
  let naechste = $state(0);
  let liste: HTMLElement | undefined = $state();
  function klopfenUmschalten() {
    klopfen = !klopfen;
    if (klopfen) naechste = Math.max(0, zeilen.findIndex((z, i) => i >= 0 && (z.ab === null || z.ab + versatz > jetztSek())));
  }
  function klopf() {
    if (!klopfen || naechste >= zeilen.length) return;
    merken();
    zeilen[naechste].ab = Math.max(0, Math.round((jetztSek() - REAKTION_S - versatz) * 100) / 100);
    naechste++;
    if (naechste >= zeilen.length) klopfen = false;
  }
  $effect(() => {
    if (!klopfen || !liste) return;
    liste.querySelector<HTMLElement>(`[data-abgleich="${naechste}"]`)?.scrollIntoView({ block: "center", behavior: "smooth" });
  });
  /** Leertaste klopft; vor der Taste der App (Abspielen/Anhalten), solange Mitklopfen läuft */
  function taste(e: KeyboardEvent) {
    if (!klopfen || e.key !== " ") return;
    const ziel = e.target as HTMLElement;
    if (ziel.tagName === "INPUT" || ziel.tagName === "TEXTAREA") return;
    e.preventDefault();
    e.stopImmediatePropagation();
    klopf();
  }

  const ohneZeit = $derived(zeilen.filter((z) => z.ab === null).length);

  function speichern() {
    onspeichern(abgleichAlsLrc(zeilen, versatz));
  }
</script>

<svelte:window onkeydowncapture={taste} />

<div class="mu-abgleich">
  <div class="mu-abgleich-werkzeug">
    <button type="button" class="rund" title={t("musik.rueckgaengig")} aria-label={t("musik.rueckgaengig")} disabled={!verlauf.length}
      onclick={rueckgaengig}><i class="fa-solid fa-rotate-left"></i></button>
    <span class="mu-abgleich-versatz" role="group" aria-label={t("musik.versatz")}>
      <button type="button" class="rund" title={t("musik.frueher")} aria-label={t("musik.frueher")} onclick={() => verschieben(-SCHRITT_S)}><i class="fa-solid fa-backward-step"></i></button>
      <button type="button" class="knopf mu-abgleich-wert" title={t("musik.versatzNull")} aria-label={t("musik.versatzNull")} onclick={versatzNull}>
        {versatz > 0 ? "+" : ""}{versatz.toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 2 })} s</button>
      <button type="button" class="rund" title={t("musik.spaeter")} aria-label={t("musik.spaeter")} onclick={() => verschieben(SCHRITT_S)}><i class="fa-solid fa-forward-step"></i></button>
    </span>
    <button type="button" class="rund" title={t("musik.startHier")} aria-label={t("musik.startHier")} disabled={!zeilen.some((z) => z.ab !== null)}
      onclick={startHier}><i class="fa-solid fa-crosshairs"></i></button>
    <button type="button" class="rund" class:aktiv={klopfen} title={t("musik.mitklopfen")} aria-label={t("musik.mitklopfen")} aria-pressed={klopfen}
      disabled={!zeilen.length} onclick={klopfenUmschalten}><i class="fa-solid fa-hand-pointer"></i></button>
    {#if gehoert && onhoeren}
      <button type="button" class="rund" title={t("musik.neuHoeren")} aria-label={t("musik.neuHoeren")} onclick={onhoeren}><i class="fa-solid fa-ear-listen"></i></button>
    {/if}
  </div>
  {#if gehoert}<div class="mu-hinweis"><i class="fa-solid fa-ear-listen"></i>{t("musik.gehoertHinweis")}</div>{/if}

  {#if klopfen}
    <button type="button" class="knopf primaer mu-klopfen" title={t("musik.klopfenHilfe")} onclick={klopf}>
      <i class="fa-solid fa-hand-pointer"></i>{t("musik.klopfen", { n: naechste + 1, von: zeilen.length })}</button>
  {/if}

  {#if ohneZeit && ohneZeit < zeilen.length}
    <div class="mu-hinweis"><i class="fa-solid fa-circle-info"></i>{t("musik.ohneZeitVerteilt", { n: ohneZeit })}</div>
  {/if}

  <div class="mu-abgleich-zeilen" bind:this={liste}>
    {#each zeilen as z, i (i)}
      <div class="mu-abgleich-zeile" class:jetzt={i === jetzt} class:dran={klopfen && i === naechste} data-abgleich={i}>
        <div class="mu-abgleich-zeit">
          <button type="button" class="knopf mu-abgleich-wert" title={t("musik.zeileSpringen")} aria-label={t("musik.zeileSpringen")}
            disabled={z.ab === null} onclick={() => springen(z.ab)}>{z.ab === null ? t("musik.ohneZeit") : zeitText(z.ab + versatz)}</button>
          <button type="button" class="rund" title={t("musik.frueher")} aria-label={t("musik.frueher")} onclick={() => zeileUm(i, -SCHRITT_S)}><i class="fa-solid fa-minus"></i></button>
          <button type="button" class="rund" title={t("musik.spaeter")} aria-label={t("musik.spaeter")} onclick={() => zeileUm(i, SCHRITT_S)}><i class="fa-solid fa-plus"></i></button>
          <button type="button" class="rund" title={t("musik.zeileJetzt")} aria-label={t("musik.zeileJetzt")} onclick={() => zeileJetzt(i)}><i class="fa-solid fa-crosshairs"></i></button>
          <button type="button" class="rund" title={t("musik.zeileEinfuegen")} aria-label={t("musik.zeileEinfuegen")} onclick={() => einfuegen(i)}><i class="fa-solid fa-turn-down"></i></button>
        </div>
        <div class="mu-abgleich-text">
          <span class="eingabe"><input type="text" bind:value={z.text} maxlength="500" aria-label={t("musik.zeileText")}
            onbeforeinput={() => vorEingabe(i)} /></span>
          <button type="button" class="rund" title={t("musik.zeileEntfernen")} aria-label={t("musik.zeileEntfernen")} onclick={() => entfernen(i)}><i class="fa-solid fa-xmark"></i></button>
        </div>
      </div>
    {/each}
    {#if !zeilen.length}
      <button type="button" class="knopf" onclick={() => { merken(); zeilen.push({ ab: null, text: "" }); }}><i class="fa-solid fa-plus"></i>{t("musik.zeileEinfuegen")}</button>
    {/if}
  </div>

  <div class="mu-akt">
    <button type="button" class="knopf" onclick={onabbrechen}>{t("musik.abbrechen")}</button>
    <button type="button" class="knopf primaer" disabled={!zeilen.some((z) => z.text.trim())} onclick={speichern}>{t("musik.speichern")}</button>
  </div>
</div>
