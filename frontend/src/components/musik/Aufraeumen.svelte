<script lang="ts">
  // Aufräumen (RAD-182, Entwurf 01 Bild 4): Titel mit mehreren Fassungen; die beste bleibt, schwächere gehen nach
  // Rückfrage in den Papierkorb der Kellerwolke (ohne Sperre). Darunter frühere Sperren zum Zurücknehmen.
  import { Rueckfrage } from "appkern-oberflaeche";
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, type Doppel, type Fassung, type Sperre } from "../../lib/musik/quelle";
  import { musik } from "../../lib/musik/zustand.svelte";
  import Guete from "./Guete.svelte";

  let doppel = $state<Doppel[] | null>(null);
  let sperren = $state<Sperre[]>([]);
  let frage = $state<Fassung | null>(null);
  let beschaeftigt = $state(false);

  $effect(() => {
    void musik.fassung;
    void Promise.all([musikquelle.doppel(), musikquelle.sperren()]).then(([d, s]) => { doppel = d; sperren = s; })
      .catch((f: Error) => actions.showToast(f.message, "error"));
  });

  const mb = (b: number) => (b / 1_000_000).toFixed(1).replace(".", ",") + " MB";
  const guete = (f: Fassung) => f.verlustfrei ? `${f.format} ${f.bits ?? 16}/${Math.round((f.rate ?? 44100) / 1000)}` : `${f.format} ${f.kbit ?? ""}`;

  async function entfernen() {
    if (!frage) return;
    beschaeftigt = true;
    try {
      await musikquelle.fassungEntfernen(frage.id);
      actions.showToast(t("musik.fassungWeg"), "success");
      musik.geaendert();
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
    beschaeftigt = false;
    frage = null;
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

<div class="mu-spalte">
  <div class="mu-abschnitt"><h3>{t("musik.doppel")}</h3><span>{t("musik.doppelHilfe")}</span></div>
  {#if doppel && !doppel.length}<div class="mu-hinweis"><i class="fa-solid fa-circle-check"></i>{t("musik.keineDoppel")}</div>{/if}
  {#each doppel ?? [] as d (d.titel.id)}
    <div class="mu-gruppe">
      <div class="mu-z"><b>{d.titel.kuenstler} - {d.titel.titel}</b><small>{t("musik.fassungenZahl", { n: d.fassungen.length })}</small></div>
      {#each d.fassungen as f, i (f.id)}
        <div class="mu-fassung" class:gewinner={i === 0} style="grid-template-columns: 22px 112px minmax(0, 1fr) 90px auto">
          <span class="zeichen"><i class="fa-solid fa-{i === 0 ? 'star' : 'clone'}"></i></span><Guete beste={guete(f)} />
          <span class="ort" title={f.pfad}>{f.pfad}</span><span class="mess">{mb(f.groesse)}</span>
          {#if i === 0}<span class="folge">{t("musik.bleibt")}</span>
          {:else}<span class="mu-akt"><button type="button" class="rund" title={t("musik.inPapierkorb")} aria-label={t("musik.inPapierkorb")} onclick={() => (frage = f)}><i class="fa-solid fa-trash-can"></i></button></span>{/if}
        </div>
        {#if frage?.id === f.id}
          <Rueckfrage frage={t("musik.fassungFrage")} hinweis={t("musik.fassungHinweis", { pfad: f.pfad })} knopf={t("musik.inPapierkorb")}
            {beschaeftigt} onabbrechen={() => (frage = null)} onja={entfernen} />
        {/if}
      {/each}
    </div>
  {/each}

  <!-- Löschen sperrt nicht mehr (17.12.2026): die Sperrliste erscheint nur, solange frühere Sperren zum Zurücknehmen da sind -->
  {#if sperren.length}<div class="mu-abschnitt" style="margin-top:18px"><h3>{t("musik.sperrliste")}</h3><span>{t("musik.sperrlisteHilfe")}</span></div>{/if}
  {#each sperren as s (s.id)}
    <div class="mu-sperre"><span><b>{s.titel}</b> · {s.kuenstler}</span><span>{new Date(s.gesperrt_am.replace(" ", "T") + "Z").toLocaleDateString()}</span>
      <button type="button" class="rund" title={t("musik.zuruecknehmen")} aria-label={t("musik.zuruecknehmen")} onclick={() => zuruecknehmen(s)}><i class="fa-solid fa-rotate-left"></i></button></div>
  {/each}
</div>
