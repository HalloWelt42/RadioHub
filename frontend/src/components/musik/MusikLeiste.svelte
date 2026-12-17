<script lang="ts">
  // Linke Leiste der Sammlung (RAD-182, Entwurf 01): Künstler oder Alben von A bis Z, darüber zuletzt gehört
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, type Album, type Kuenstler, type Titel } from "../../lib/musik/quelle";
  import { spielen } from "../../lib/musik/spielen.svelte";
  import { musik } from "../../lib/musik/zustand.svelte";
  import Cover from "./Cover.svelte";

  let { gewaehlt = null, suche = "" }: { gewaehlt?: string | null; suche?: string } = $props();
  let art = $state<"kuenstler" | "alben">("kuenstler");
  let kuenstler = $state<Kuenstler[]>([]);
  let alben = $state<Album[]>([]);
  let zuletzt = $state<Titel[]>([]);

  $effect(() => {
    void musik.fassung;
    const s = suche, a = art;
    const uhr = setTimeout(() => {
      if (a === "kuenstler") void musikquelle.kuenstler(s, 1000).then((k) => (kuenstler = k)).catch(() => {});
      else void musikquelle.alben(s, 1000).then((x) => (alben = x)).catch(() => {});
    }, 200);
    return () => clearTimeout(uhr);
  });
  $effect(() => {
    void musik.fassung;
    void musikquelle.zuletzt(4).then((z) => (zuletzt = z)).catch(() => {});
  });
</script>

<aside class="rh-filter rh-podcast-leiste" aria-label={t("musik.leiste")}>
  <div class="rh-filter-oben rh-folgen-wahl"><div class="segment" role="group">
    <button type="button" class:aktiv={art === "kuenstler"} aria-pressed={art === "kuenstler"} onclick={() => (art = "kuenstler")}>{t("musik.kuenstler")}</button>
    <button type="button" class:aktiv={art === "alben"} aria-pressed={art === "alben"} onclick={() => (art = "alben")}>{t("musik.alben")}</button>
  </div></div>
  <div class="rh-filter-rollt">
    {#if zuletzt.length && !suche}
      <section class="rh-gruppe"><div class="rh-gruppe-kopf"><h3>{t("musik.zuletztGehoert")}</h3></div><div class="rh-facetten rh-abos">
        {#each zuletzt as x (x.id)}
          <div role="button" tabindex="0" class="rh-facette rh-abo" onclick={() => spielen(zuletzt, x)} onkeydown={(e) => e.key === "Enter" && spielen(zuletzt, x)}>
            <span class="rh-logo-bild klein mit-bild"><Cover albumId={x.album_id} /></span>
            <span class="rh-abo-name">{x.kuenstler}<small style="display:block;color:var(--text-3)">{x.titel}</small></span></div>
        {/each}
      </div></section>
    {/if}
    <section class="rh-gruppe"><div class="rh-gruppe-kopf"><h3>{t(art === "kuenstler" ? "musik.kuenstler" : "musik.alben")}</h3>
      <span style="color:var(--text-3)">{(art === "kuenstler" ? kuenstler : alben).length}</span></div>
      <div class="rh-facetten rh-abos">
        {#if art === "kuenstler"}
          {#each kuenstler as k (k.id)}
            <div role="button" tabindex="0" class="rh-facette rh-abo" class:aktiv={k.id === gewaehlt} aria-pressed={k.id === gewaehlt}
                 onclick={() => actions.navigateTo(`/musik/kuenstler/${k.id}`)} onkeydown={(e) => e.key === "Enter" && actions.navigateTo(`/musik/kuenstler/${k.id}`)}>
              <span class="rh-logo-bild klein mit-bild">{#if k.bild_album_id}<Cover albumId={k.bild_album_id} />{:else}<span class="mu-ohne" style="font-size:1em">{k.name[0]}</span>{/if}</span>
              <span class="rh-abo-name">{k.name}</span><span class="rh-abo-ende"><span class="rh-zahl">{k.titelzahl}</span></span></div>
          {/each}
        {:else}
          {#each alben as a (a.id)}
            <div role="button" tabindex="0" class="rh-facette rh-abo" class:aktiv={a.id === gewaehlt} aria-pressed={a.id === gewaehlt}
                 onclick={() => actions.navigateTo(`/musik/album/${a.id}`)} onkeydown={(e) => e.key === "Enter" && actions.navigateTo(`/musik/album/${a.id}`)}>
              <span class="rh-logo-bild klein mit-bild"><Cover albumId={a.id} bild={a.bild} /></span>
              <span class="rh-abo-name">{a.titel}<small style="display:block;color:var(--text-3)">{a.kuenstler ?? t("musik.sampler")}</small></span>
              <span class="rh-abo-ende"><span class="rh-zahl">{a.titelzahl}</span></span></div>
          {/each}
        {/if}
      </div></section>
  </div>
</aside>
