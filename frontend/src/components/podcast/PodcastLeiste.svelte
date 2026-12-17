<script lang="ts">
  // Seitenleiste der Podcasts (Entwurf podcasts.html): oben eine schlichte Wahl (alle, ungehört, gespeichert),
  // darunter die Abos mit der Zahl ungehörter Folgen und dem Neuen davor (RAD-136). Ein Klick wählt genau ein Abo (Nutzer: "meist wird eh nur einer
  // gewählt"), noch einmal zurück zu allen; mit Befehls- oder Strg-Taste mehrere. Angeheftete stehen fest oben
  // (Nadel am Abo heftet an und löst). Darunter die eigenen Ordner untereinander (RAD-23), dann die losen Abos.
  // Gezogen wird an der Griffleiste: das gezogene bleibt blass sichtbar, ein gestrichelter Platzhalter mit seinem Namen
  // steht dort, wo es landet (Nutzer 20.11.2026: "man dockt immer blind an"). Ein Abo kommt per Ziehen auf einen
  // Ordnerkopf oder zwischen dessen Abos in den Ordner, per Ziehen auf "Ohne Ordner" wieder heraus; angeheftete bleiben
  // unter sich. Ordner lassen sich ebenso umsortieren und in Ordner legen (RAD-184): am Rand des Kopfs davor oder dahinter,
  // in der Mitte hinein; Unterordner stehen eingerückt vor den Abos ihres Ordners. Bei Hörspielen (RAD-181) steht ganz oben "Weiterhören": je Serie
  // die angefangene Folge mit Kapitel und Anteil; ein Klick hört dort weiter.
  import { t } from "../../lib/i18n.svelte.js";
  import { angeboteneWahl, podcastquelle, type Abo, type Aboart, type Folge, type Folgenwahl, type Ordner } from "../../lib/podcasts";
  import { kapitelBei, standVon } from "../../lib/podcasts/anzeige";
  import { HOERBUCH, einordnungVon, ordnerUndDarin } from "../../lib/podcasts/arten";
  import AboBild from "./AboBild.svelte";
  import OrdnerKopf from "./OrdnerKopf.svelte";
  import Neuzahl from "./Neuzahl.svelte";

  let { abos, ordner, art = "podcast", weiter = [], onweiter, gewaehlt, wahl, offen, uebernimmt, onwahl, onabos, onordnen, onanheften, onabonnieren, onsichern, onuebernehmen, onzu,
        onordnerneu, onordneraendern, onordnerloeschen, onordnerordnen, onordnerverschieben, onzuordnen }: {
    abos: Abo[];
    ordner: Ordner[];
    /** Art der Abos dieser Seite: Bezeichnungen der Gruppe (RAD-181) */
    art?: Aboart;
    /** angefangene Folgen zum Weiterhören, je Abo eine (nur Hörspiele) */
    weiter?: Folge[];
    onweiter?: (f: Folge) => void;
    gewaehlt: number[];
    wahl: Folgenwahl;
    offen: boolean;
    onwahl: (w: Folgenwahl) => void;
    onabos: (ids: number[]) => void;
    onordnen: (ids: number[]) => void;
    onanheften: (id: number, an: boolean) => void;
    onabonnieren: () => void;
    /** Abos als Datei sichern und aus einer Datei übernehmen (RAD-102); `uebernimmt` ist der Stand dabei */
    uebernimmt: { fertig: number; von: number } | null;
    onsichern: () => void;
    onuebernehmen: () => void;
    onzu: () => void;
    /** neuer Ordner, mit `elternId` als Unterordner */
    onordnerneu: (name: string, elternId: string | null) => void;
    onordneraendern: (id: string, teil: Partial<Pick<Ordner, "name" | "offen">>) => void;
    onordnerloeschen: (id: string) => Promise<void>;
    onordnerordnen: (ids: string[]) => void;
    /** Ordner in einen anderen (null: oberste Ebene) und an die Stelle `ids` */
    onordnerverschieben: (id: string, elternId: string | null, ids: string[]) => void;
    /** Abo in einen Ordner (null: lose) und an seine neue Stelle in der Reihenfolge aller Abos */
    onzuordnen: (aboId: number, ordnerId: string | null, ids: number[]) => void;
  } = $props();

  const angeheftet = $derived(abos.filter((a) => a.angeheftet));
  const bekannt = $derived(new Set(ordner.map((o) => o.id)));
  /** Ordner eines Abos; einer, den es nicht (mehr) gibt, zählt als lose */
  const ordnerVon = (a: Abo) => (a.ordnerId && bekannt.has(a.ordnerId) ? a.ordnerId : null);
  const imOrdner = (id: string | null) => abos.filter((a) => !a.angeheftet && ordnerVon(a) === id);
  const lose = $derived(imOrdner(null));
  /** Elternordner, wie die Leiste ihn kennt: einer, den sie nicht zeigt, zählt als oberste Ebene */
  const elternVon = (o: Ordner) => (o.elternId && bekannt.has(o.elternId) ? o.elternId : null);
  const unterOrdner = (id: string | null) => ordner.filter((o) => elternVon(o) === id);
  /** alle Abos eines Ordners mit denen seiner Unterordner */
  const imBaum = (id: string) => { const drin = ordnerUndDarin(ordner, id); return abos.filter((a) => !a.angeheftet && !!ordnerVon(a) && drin.has(ordnerVon(a)!)); };

  type Gezogen = { art: "abo"; abo: Abo } | { art: "ordner"; ordner: Ordner };
  type Ziel = { art: "abo"; id: number; nach: boolean } | { art: "in"; ordnerId: string | null } | { art: "ordner"; id: string; wo: "vor" | "nach" | "in" };
  let gezogen = $state<Gezogen | null>(null);
  let ziel = $state<Ziel | null>(null);

  let neuName = $state("");
  let legtAn = $state(false);
  /** Ordner, in dem gerade ein Unterordner angelegt wird */
  let legtAnIn = $state<string | null>(null);

  function waehlen(e: MouseEvent | KeyboardEvent, id: number) {
    if (e.metaKey || e.ctrlKey) onabos(gewaehlt.includes(id) ? gewaehlt.filter((x) => x !== id) : [...gewaehlt, id]);
    else onabos(gewaehlt.length === 1 && gewaehlt[0] === id ? [] : [id]);
  }

  function ziehen(e: DragEvent, was: Gezogen) {
    gezogen = was;
    e.dataTransfer?.setData("text/plain", was.art === "abo" ? String(was.abo.id) : was.ordner.id);
    if (e.dataTransfer) e.dataTransfer.effectAllowed = "move";
  }

  function erlauben(e: DragEvent) {
    e.preventDefault();
    if (e.dataTransfer) e.dataTransfer.dropEffect = "move";
  }

  const unterhalb = (e: DragEvent) => { const r = (e.currentTarget as HTMLElement).getBoundingClientRect(); return e.clientY > r.top + r.height / 2; };

  /** über einem Abo: vor oder hinter ihm; angeheftete nur unter sich, die übrigen auch über Ordnergrenzen */
  function ueberAbo(e: DragEvent, a: Abo) {
    if (gezogen?.art !== "abo" || gezogen.abo.angeheftet !== a.angeheftet) return;
    erlauben(e);
    ziel = { art: "abo", id: a.id, nach: unterhalb(e) };
  }

  /** über einem Ordnerkopf: ein Abo kommt hinein; ein Ordner am oberen oder unteren Viertel davor oder dahinter, in der
   *  Mitte hinein, nie in sich selbst oder seine Unterordner */
  function ueberOrdner(e: DragEvent, o: Ordner) {
    if (!gezogen || (gezogen.art === "abo" && gezogen.abo.angeheftet)) return;
    if (gezogen.art === "ordner" && ordnerUndDarin(ordner, gezogen.ordner.id).has(o.id)) return;
    erlauben(e);
    if (gezogen.art === "abo") { ziel = { art: "in", ordnerId: o.id }; return; }
    const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
    const anteil = (e.clientY - r.top) / Math.max(1, r.height);
    ziel = { art: "ordner", id: o.id, wo: anteil < 0.25 ? "vor" : anteil > 0.75 ? "nach" : "in" };
  }

  function ordnerAblegen(g: Ordner, z: { id: string; wo: "vor" | "nach" | "in" }) {
    const zielOrdner = ordner.find((o) => o.id === z.id);
    if (!zielOrdner || ordnerUndDarin(ordner, g.id).has(z.id)) return;
    const ids = ordner.map((o) => o.id).filter((id) => id !== g.id);
    const eltern = z.wo === "in" ? z.id : elternVon(zielOrdner);
    if (z.wo === "in") ids.push(g.id);                                      // hinten im Ordner
    else ids.splice(ids.indexOf(z.id) + (z.wo === "nach" ? 1 : 0), 0, g.id);
    if (eltern === elternVon(g)) onordnerordnen(ids);
    else onordnerverschieben(g.id, eltern, ids);
  }

  function ueberLose(e: DragEvent) {
    if (!gezogen || (gezogen.art === "abo" && gezogen.abo.angeheftet) || (gezogen.art === "ordner" && !elternVon(gezogen.ordner))) return;
    erlauben(e);
    ziel = { art: "in", ordnerId: null };
  }

  function ablegen(e: DragEvent) {
    e.preventDefault();
    const z = ziel, g = gezogen;
    ende();
    if (!z || !g) return;
    if (g.art === "ordner") {
      if (z.art === "ordner" && z.id !== g.ordner.id) ordnerAblegen(g.ordner, z);
      else if (z.art === "in" && z.ordnerId === null && elternVon(g.ordner)) {
        onordnerverschieben(g.ordner.id, null, [...ordner.map((o) => o.id).filter((id) => id !== g.ordner.id), g.ordner.id]);
      }
      return;
    }
    const ids = abos.map((a) => a.id).filter((id) => id !== g.abo.id);
    if (z.art === "abo") {
      if (z.id === g.abo.id) return;
      ids.splice(ids.indexOf(z.id) + (z.nach ? 1 : 0), 0, g.abo.id);
      const zielAbo = abos.find((a) => a.id === z.id);
      const nach = zielAbo && !zielAbo.angeheftet ? ordnerVon(zielAbo) : ordnerVon(g.abo);
      if (nach === ordnerVon(g.abo)) onordnen(ids);
      else onzuordnen(g.abo.id, nach, ids);
    } else if (z.art === "in") {
      if (z.ordnerId === ordnerVon(g.abo)) return;
      ids.push(g.abo.id);                                                     // hinten im Ordner
      onzuordnen(g.abo.id, z.ordnerId, ids);
    }
  }

  function ende() {
    gezogen = null;
    ziel = null;
  }

  function anlegen() {
    const name = neuName.trim();
    const eltern = legtAnIn;
    legtAn = false;
    legtAnIn = null;
    neuName = "";
    if (name) onordnerneu(name, eltern);
  }

  function fokus(el: HTMLInputElement) {
    el.focus();
  }
</script>

{#snippet platzhalter(titel: string, zeigen: boolean)}
  {#if zeigen}
    <div class="rh-abo-platz" aria-hidden="true" ondragover={(e) => e.preventDefault()} ondrop={ablegen}><i class="fa-solid fa-arrow-right-to-bracket"></i>{titel}</div>
  {/if}
{/snippet}

{#snippet eingabe()}
  <span class="rh-ordner-eingabe rh-ordner-neu">
    <i class="fa-solid fa-folder-plus" aria-hidden="true"></i>
    <input type="text" bind:value={neuName} maxlength="80" placeholder={t("podcastAnsicht.ordnerName")} aria-label={t("podcastAnsicht.ordnerName")} use:fokus
           onkeydown={(e) => { if (e.key === "Enter") anlegen(); if (e.key === "Escape") { legtAn = false; legtAnIn = null; neuName = ""; } }} onblur={anlegen} />
  </span>
{/snippet}

{#snippet ordnerBlock(o: Ordner)}
  {@const inhalt = imOrdner(o.id)}
  {@const darin = unterOrdner(o.id)}
  {@const ordnerHier = gezogen?.art === "ordner" && ziel?.art === "ordner" && ziel.id === o.id && gezogen.ordner.id !== o.id}
  {@render platzhalter(gezogen?.art === "ordner" ? gezogen.ordner.name : "", ordnerHier && ziel?.art === "ordner" && ziel.wo === "vor")}
  <div class="rh-ordner-block" class:gezogen={gezogen?.art === "ordner" && gezogen.ordner.id === o.id}>
    <OrdnerKopf ordner={o} abos={inhalt} gesamt={imBaum(o.id)} unterordner={darin.map((u) => u.name)}
                ziel={(ziel?.art === "in" && ziel.ordnerId === o.id) || (ordnerHier && ziel?.art === "ordner" && ziel.wo === "in")}
                ongriff={(e) => ziehen(e, { art: "ordner", ordner: o })} onende={ende}
                onueber={(e) => ueberOrdner(e, o)} onablegen={ablegen}
                onumbenennen={(name) => onordneraendern(o.id, { name })} onklappen={() => onordneraendern(o.id, { offen: !o.offen })}
                onloeschen={() => onordnerloeschen(o.id)}
                onunterordner={() => { legtAnIn = o.id; legtAn = false; if (!o.offen) onordneraendern(o.id, { offen: true }); }} />
    {#if o.offen}
      <div class="rh-ordner-inhalt">
        {#if legtAnIn === o.id}{@render eingabe()}{/if}
        {#each darin as u (u.id)}<div class="rh-unterordner">{@render ordnerBlock(u)}</div>{/each}
        {#each inhalt as a (a.id)}{@render zeile(a)}{:else}{#if !darin.length && legtAnIn !== o.id}<p class="rh-still rh-ordner-leer">{t("podcastAnsicht.ordnerLeer")}</p>{/if}{/each}
      </div>
    {/if}
  </div>
  {@render platzhalter(gezogen?.art === "ordner" ? gezogen.ordner.name : "", ordnerHier && ziel?.art === "ordner" && ziel.wo === "nach")}
{/snippet}

{#snippet zeile(a: Abo)}
  {@const an = gewaehlt.includes(a.id)}
  {@const hier = gezogen?.art === "abo" && ziel?.art === "abo" && ziel.id === a.id && gezogen.abo.id !== a.id}
  {@render platzhalter(gezogen?.art === "abo" ? gezogen.abo.titel : "", hier && ziel?.art === "abo" && !ziel.nach)}
  <div class="rh-facette rh-abo" class:an class:gezogen={gezogen?.art === "abo" && gezogen.abo.id === a.id} title={a.autor} role="button" tabindex="0" aria-pressed={an}
       onclick={(e) => waehlen(e, a.id)} onkeydown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); waehlen(e, a.id); } }}
       ondragover={(e) => ueberAbo(e, a)} ondrop={ablegen}>
    <span class="rh-griff" draggable="true" title={t("podcastAnsicht.ziehenHilfe")} aria-hidden="true"
          ondragstart={(e) => ziehen(e, { art: "abo", abo: a })} ondragend={ende}><i class="fa-solid fa-grip-vertical"></i></span>
    <AboBild abo={a} klein />
    <span class="rh-abo-name">{a.titel}{#if einordnungVon(a) === "hoerbuch"} <i class="fa-solid {HOERBUCH.symbol} rh-gattung" title={t(HOERBUCH.text)} aria-label={t(HOERBUCH.text)}></i>{/if}{#if a.autoLaden} <i class="fa-solid fa-cloud-arrow-down rh-auto" title={t("podcastAnsicht.autoHilfe")}></i>{/if}</span>
    <span class="rh-abo-ende">
      <Neuzahl abos={[a]} />
      <button class="rh-nadel" class:an={a.angeheftet} type="button" aria-pressed={a.angeheftet}
              aria-label="{a.angeheftet ? t('podcastAnsicht.loesen') : t('podcastAnsicht.anheften')}: {a.titel}"
              title={a.angeheftet ? t("podcastAnsicht.loesenHilfe") : t("podcastAnsicht.anheftenHilfe")}
              onclick={(e) => { e.stopPropagation(); onanheften(a.id, !a.angeheftet); }}><i class="fa-solid fa-thumbtack"></i></button>
    </span>
  </div>
  {@render platzhalter(gezogen?.art === "abo" ? gezogen.abo.titel : "", hier && ziel?.art === "abo" && ziel.nach)}
{/snippet}

<aside class="rh-filter rh-podcast-leiste" class:offen id="rh-podcast-leiste" aria-label={t("podcastAnsicht.abosUndFilter")}>
  <div class="rh-filter-oben rh-folgen-wahl">
    <div class="segment" role="group" aria-label={t("podcastAnsicht.welcheFolgen")}>
      {#each angeboteneWahl(podcastquelle.faehig.speichern) as w (w)}
        <button type="button" class:aktiv={wahl === w} aria-pressed={wahl === w} title={w === "gespeichert" ? t("podcastAnsicht.gespeichertHilfe") : undefined}
                onclick={() => onwahl(w)}>{t(`podcastAnsicht.wahl_${w}`)}</button>
      {/each}
    </div>
    <button class="rh-kopf-taste rh-filter-zu" type="button" aria-label={t("radio.schliessen")} title={t("radio.schliessen")} onclick={onzu}>
      <i class="fa-solid fa-xmark"></i></button>
  </div>
  <div class="rh-filter-rollt">
    {#if weiter.length && onweiter}
      <section class="rh-gruppe">
        <div class="rh-gruppe-kopf"><h3>{t("podcastAnsicht.hoerspiel.weiterhoeren")}</h3></div>
        <div class="rh-facetten rh-abos">
          {#each weiter as f (f.id)}
            {@const a = abos.find((x) => x.id === f.aboId)}
            {@const k = kapitelBei(f)}
            <button class="rh-facette rh-abo rh-weiter" type="button" title={f.titel} onclick={() => onweiter(f)}>
              {#if a}<AboBild abo={a} klein />{/if}
              <span class="rh-abo-name"><span>{a?.titel ?? f.aboTitel ?? ""}</span>
                <small>{f.titel}{#if k}{` · ${t("podcastAnsicht.hoerspiel.kapitelStand", { k: k.nummer, n: k.von })}`}{/if}</small></span>
              <span class="rh-abo-ende rh-weiter-anteil">{Math.round(standVon(f).anteil * 100)} %</span>
            </button>
          {/each}
        </div>
      </section>
    {/if}
    {#if angeheftet.length}
      <section class="rh-gruppe">
        <div class="rh-gruppe-kopf"><h3>{t("podcastAnsicht.angeheftet")}</h3></div>
        <div class="rh-facetten rh-abos">{#each angeheftet as a (a.id)}{@render zeile(a)}{/each}</div>
      </section>
    {/if}
    <section class="rh-gruppe">
      <div class="rh-gruppe-kopf"><h3>{t(art === "hoerspiel" ? "podcastAnsicht.hoerspiel.gruppe" : "podcastAnsicht.abos")}</h3>
        {#if abos.length}<button type="button" title={t("podcastAnsicht.ordnerAnlegenHilfe")} onclick={() => { legtAn = true; legtAnIn = null; }}>{t("podcastAnsicht.ordnerAnlegen")}</button>{/if}
        <a href="/podcasts?verzeichnis=1" title={t("podcastAnsicht.abonnierenHilfe")} onclick={(e) => { e.preventDefault(); onabonnieren(); }}>{t("podcastAnsicht.abonnieren")}</a>
        <!-- Abos sichern und übernehmen (RAD-102, Wahl A) -->
        {#if abos.length}<button type="button" title={t("podcastAnsicht.austausch.sichernHilfe")} onclick={onsichern}>{t("podcastAnsicht.austausch.sichernKurz")}</button>{/if}
        <button type="button" title={t("podcastAnsicht.austausch.uebernehmenHilfe")} disabled={!!uebernimmt} onclick={onuebernehmen}>{uebernimmt
          ? t("podcastAnsicht.austausch.laeuft", uebernimmt) : t("podcastAnsicht.austausch.uebernehmenKurz")}</button></div>
      {#if abos.length}
        <div class="rh-facetten rh-abos">
          <button class="rh-facette rh-alle-abos" class:an={!gewaehlt.length} type="button" aria-pressed={!gewaehlt.length} onclick={() => onabos([])}>
            <span class="rh-abo-name">{t(art === "hoerspiel" ? "podcastAnsicht.hoerspiel.alle" : "podcastAnsicht.alleAbos")}</span><Neuzahl {abos} alle />
          </button>
          {#if legtAn}{@render eingabe()}{/if}
          {#each unterOrdner(null) as o (o.id)}{@render ordnerBlock(o)}{/each}
          {#if ordner.length}
            <!-- svelte-ignore a11y_no_static_element_interactions -->
            <div class="rh-ohne-ordner" class:ziel={ziel?.art === "in" && ziel.ordnerId === null} ondragover={ueberLose} ondrop={ablegen}>
              {t("podcastAnsicht.ohneOrdner")}</div>
          {/if}
          {#each lose as a (a.id)}{@render zeile(a)}{/each}
        </div>
        <p class="rh-still rh-abos-hinweis"><i class="fa-solid fa-grip-vertical"></i>{t(ordner.length ? "podcastAnsicht.ordnerHinweis" : "podcastAnsicht.ordnenHinweis")}</p>
      {:else if art === "hoerspiel"}
        <p class="rh-still rh-abos-hinweis">{t("podcastAnsicht.hoerspiel.leer")}</p>
      {:else}
        <button class="rh-leer-facette rh-leerverweis" type="button" onclick={onabonnieren}><i class="fa-solid fa-plus"></i>{t("podcastAnsicht.leer.ohneAbosWeiter")}</button>
      {/if}
    </section>
  </div>
</aside>
