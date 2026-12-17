<script lang="ts">
  // Zuordnung per Ziehen und Ablegen (RAD-182, Entwurf 02): links nur die Schreibweisen, die die App nicht sicher zuordnen
  // kann, als Karten zum Greifen; rechts Künstler als Ablagefächer mit ihren Schreibweisen (Zauberstab von selbst, Hand
  // von dir). Ablegen ordnet alle Titel dieses Namens zu und gilt auch künftig; das gestrichelte Fach legt einen neuen
  // Künstler an. Der Haken nimmt den Vorschlag, der Doppelhaken lässt den Namen als eigenen Künstler.
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, type Kuenstler, type KuenstlerSeite, type OffeneZuordnung } from "../../lib/musik/quelle";
  import { musik } from "../../lib/musik/zustand.svelte";
  import Cover from "./Cover.svelte";

  let { onzahl }: { onzahl?: (n: number) => void } = $props();
  let offen = $state<OffeneZuordnung[] | null>(null);
  let faecher = $state<KuenstlerSeite[]>([]);
  let gesucht = $state<string[]>([]);
  let suche = $state("");
  let treffer = $state<Kuenstler[]>([]);
  let gezogen = $state<OffeneZuordnung | null>(null);
  let ziel = $state<string | null>(null);

  $effect(() => {
    void musik.fassung;
    void laden();
  });

  async function laden() {
    try {
      offen = await musikquelle.offen();
      onzahl?.(offen.length);
      const ids = [...new Set([...offen.map((o) => o.vorschlag_id).filter((x): x is string => !!x), ...gesucht])];
      faecher = await Promise.all(ids.map((id) => musikquelle.kuenstlerSeite(id)));
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }

  $effect(() => {
    const s = suche.trim();
    if (s.length < 2) { treffer = []; return; }
    const uhr = setTimeout(() => void musikquelle.kuenstler(s, 8).then((k) => (treffer = k)), 250);
    return () => clearTimeout(uhr);
  });

  async function zuordnen(text: string, kuenstlerId: string | null, wem: string) {
    try {
      const seite = await musikquelle.zuordnen(text, kuenstlerId);
      // das Fach bleibt stehen, auch wenn kein offener Name es mehr vorschlägt: man sieht, wo der Name gelandet ist
      if (!gesucht.includes(seite.id)) gesucht = [...gesucht, seite.id];
      actions.showToast(t("musik.zugeordnet", { text, wem }), "success");
      musik.geaendert();
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }

  function fachDazu(k: Kuenstler) {
    if (!gesucht.includes(k.id)) gesucht = [...gesucht, k.id];
    suche = "";
    void laden();
  }

  function ablegen(e: DragEvent, fach: KuenstlerSeite | null) {
    e.preventDefault();
    const o = gezogen;
    gezogen = null; ziel = null;
    if (o) void zuordnen(o.text, fach?.id ?? null, fach?.name ?? o.text);
  }

  function ueber(e: DragEvent, id: string) {
    if (!gezogen) return;
    e.preventDefault();
    ziel = id;
  }
</script>

<div class="mu-zo">
  <section class="mu-spalte">
    <div class="mu-abschnitt"><h3>{t("musik.offen")}</h3><span>{t("musik.namen", { n: offen?.length ?? 0 })}</span></div>
    {#if offen && !offen.length}
      <div class="rh-ohne-treffer"><i class="fa-solid fa-circle-check"></i><b>{t("musik.nichtsOffen")}</b></div>
    {/if}
    {#each offen ?? [] as o (o.text)}
      <div class="mu-zo-karte ziehbar" class:wird-gezogen={gezogen?.text === o.text} draggable="true" role="listitem"
           ondragstart={(e) => { gezogen = o; e.dataTransfer?.setData("text/plain", o.text); }} ondragend={() => { gezogen = null; ziel = null; }}>
        <span class="mu-led"></span><span class="griff"><i class="fa-solid fa-grip-vertical"></i></span>
        <span><b>{o.text}</b><small>{t("musik.titelZahl", { n: o.titelzahl })}{o.beispiel ? ` · ${o.beispiel}` : ""}</small>
          {#if o.vorschlag}<span class="vorschlag"><i class="fa-solid fa-lightbulb"></i>{t("musik.vorschlag", { name: o.vorschlag })}</span>{/if}</span>
        <span class="mu-akt">
          {#if o.vorschlag_id}<button type="button" class="rund" title={t("musik.vorschlagNehmen")} aria-label={t("musik.vorschlagNehmen")}
            onclick={() => zuordnen(o.text, o.vorschlag_id, o.vorschlag ?? "")}><i class="fa-solid fa-check"></i></button>{/if}
          <button type="button" class="rund" title={t("musik.eigenerKuenstler")} aria-label={t("musik.eigenerKuenstler")}
            onclick={() => zuordnen(o.text, o.kuenstler_id, o.text)}><i class="fa-solid fa-check-double"></i></button>
        </span>
      </div>
    {/each}
  </section>
  <section class="mu-zo-weg">
    <div class="mu-abschnitt"><h3>{t("musik.kuenstler")}</h3><span>{t("musik.ablegenHilfe")}</span></div>
    <div class="auswahl rh-suchfeld mu-zo-suche"><label class="suche" role="search"><i class="fa-solid fa-magnifying-glass"></i>
      <input type="search" bind:value={suche} placeholder={t("musik.kuenstlerSuchen")} aria-label={t("musik.kuenstlerSuchen")} /></label></div>
    {#if treffer.length}
      <div class="mu-chips" style="margin:-4px 0 10px">
        {#each treffer as k (k.id)}<button type="button" class="mu-chip link mu-kopf-zurueck" onclick={() => fachDazu(k)}><i class="fa-solid fa-plus"></i>{k.name}</button>{/each}
      </div>
    {/if}
    <div class="mu-zo-faecher">
      {#each faecher as f (f.id)}
        <div class="mu-fach" class:ziel={ziel === f.id} role="group" aria-label={f.name}
             ondragover={(e) => ueber(e, f.id)} ondragleave={() => ziel === f.id && (ziel = null)} ondrop={(e) => ablegen(e, f)}>
          <div class="mu-fkopf"><span class="mu-cover"><Cover albumId={f.bild_album_id} bild={!!f.bild_album_id} /></span>
            <span><b>{f.name}</b><small>{t("musik.titelZahl", { n: f.titelzahl })}</small></span>
            <span class="ablegen"><i class="fa-solid fa-arrow-down"></i> {t("musik.hierAblegen")}</span></div>
          <div class="schreib">
            {#each f.schreibweisen as s (s.text)}
              <span class={s.herkunft} title={t(s.herkunft === "auto" ? "musik.vonSelbst" : "musik.vonDir")}>
                <i class="fa-solid fa-{s.herkunft === 'auto' ? 'wand-magic-sparkles' : 'hand'}"></i>{s.text}
                {#if f.schreibweisen.length > 1}<button type="button" title={t("musik.loesen")} aria-label={t("musik.loesen")}
                  onclick={() => zuordnen(s.text, null, s.text)}><i class="fa-solid fa-xmark"></i></button>{/if}
              </span>
            {/each}
          </div>
        </div>
      {/each}
      <div class="mu-fach neu" class:ziel={ziel === "neu"} role="group" aria-label={t("musik.neuerKuenstler")}
           ondragover={(e) => ueber(e, "neu")} ondragleave={() => ziel === "neu" && (ziel = null)} ondrop={(e) => ablegen(e, null)}>
        <span><i class="fa-solid fa-plus"></i><br />{t("musik.neuerKuenstler")}</span>
      </div>
    </div>
  </section>
</div>
