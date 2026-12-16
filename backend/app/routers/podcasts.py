"""
RadioHub v0.2.4 - Podcasts Router

Podcast-Suche, Abonnements, Episoden, Downloads, Cover-Art, Statistiken.
"""
import hashlib
import json
import uuid
from urllib.parse import quote, unquote

import httpx
from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from starlette.background import BackgroundTask
from datetime import datetime

from pydantic import BaseModel, Field
from typing import List, Literal, Optional

from ..ablage import orte
from ..ablage.wiedergabe import ausliefern
from ..config import get_arbeit_dir
from ..services import ausschnitt, coversuche, durchleiter, tondatei, zusatzmaterial
from ..services.podcast import EIGENES_BILD_HOECHSTENS, PodcastFehler, podcast_service

router = APIRouter(prefix="/api/podcasts", tags=["podcasts"])


# === Request-Models ===

class SubscribeRequest(BaseModel):
    feed_url: str

class PositionUpdate(BaseModel):
    position_seconds: int

class BatchDownloadRequest(BaseModel):
    episode_ids: List[int]

class CategoriesUpdate(BaseModel):
    categories: str

class AutoDownloadUpdate(BaseModel):
    enabled: bool

class ReorderRequest(BaseModel):
    ordered_ids: List[int]

class AnheftenUpdate(BaseModel):
    an: bool

class ArtUpdate(BaseModel):
    """Einordnung eines Abos: Art (Menüpunkt) und unter Hörspiele die Gattung (Hörspiel oder Hörbuch)."""
    art: Literal["podcast", "hoerspiel"]
    gattung: Literal["hoerspiel", "hoerbuch"] = "hoerspiel"


class SortierungUpdate(BaseModel):
    sortierung: Literal["", "neu", "alt", "titel", "laenge"]

class Uebernommen(BaseModel):
    """Eine übernommene Datei liegt als gespeicherte Folge in der Ablage (RAD-175)."""
    pfad: str
    groesse: int


def _tonquelle(episode: dict) -> str:
    try:
        return podcast_service.tonquelle(episode)
    except PodcastFehler as f:
        raise HTTPException(f.status, str(f)) from f


# === Suche ===

# Zusatzmaterial (RAD-181): Rückseite, Booklet, Inhaltsangabe zu einem Abo oder einer Folge. Die Adressen /material/...
# stehen vor /{podcast_id}, damit "material" nicht als Kennung eines Abos gelesen wird
@router.get("/material/{stueck_id}")
async def material_lesen(stueck_id: int) -> Response:
    stueck = zusatzmaterial.lesen(stueck_id)
    if stueck is None:
        raise HTTPException(404, "Kein Zusatzmaterial")
    return Response(stueck.inhalt, media_type=stueck.typ, headers={"Cache-Control": "private, max-age=86400"})


@router.delete("/material/{stueck_id}")
async def material_entfernen(stueck_id: int) -> dict:
    if not zusatzmaterial.entfernen(stueck_id):
        raise HTTPException(404, "Kein Zusatzmaterial")
    return {"success": True}


async def _material_anlegen(besitzer: zusatzmaterial.Besitzer, kennung: int, request: Request, titel: str,
                            gruppe: str = "") -> zusatzmaterial.Stueck:
    try:
        return zusatzmaterial.anlegen(besitzer, kennung, unquote(titel), await request.body(), unquote(gruppe))
    except PodcastFehler as f:
        raise HTTPException(f.status, str(f)) from f


@router.get("/episodes/{episode_id}/material")
async def folgenmaterial(episode_id: int) -> List[zusatzmaterial.Stueck]:
    return zusatzmaterial.liste("folge", episode_id)


@router.post("/episodes/{episode_id}/material")
async def folgenmaterial_anlegen(episode_id: int, request: Request,
                                 titel: str = Header(..., alias="X-Titel", max_length=500)) -> zusatzmaterial.Stueck:
    """Körper ist das Stück selbst (Bild, PDF oder Text), der Kopf X-Titel sein Name (URL-kodiert)"""
    return await _material_anlegen("folge", episode_id, request, titel)


@router.get("/{podcast_id}/material")
async def abomaterial(podcast_id: int) -> List[zusatzmaterial.Stueck]:
    return zusatzmaterial.liste("abo", podcast_id)


@router.post("/{podcast_id}/material")
async def abomaterial_anlegen(podcast_id: int, request: Request,
                              titel: str = Header(..., alias="X-Titel", max_length=500),
                              gruppe: str = Header("", alias="X-Gruppe", max_length=500)) -> zusatzmaterial.Stueck:
    """wie bei einer Folge; X-Gruppe gliedert das Material der Sammlung, etwa nach Folgen"""
    return await _material_anlegen("abo", podcast_id, request, titel, gruppe)


@router.get("/search")
async def search_podcasts(
    q: str = Query(..., min_length=2, description="Suchbegriff"),
    source: str = Query("all", description="itunes, fyyd oder all"),
    limit: int = Query(20, ge=1, le=50)
):
    results = await podcast_service.search(q, source, limit)
    return {
        "query": q,
        "source": source,
        "count": len(results),
        "results": [
            {
                "title": r.title,
                "author": r.author,
                "feed_url": r.feed_url,
                "image_url": r.image_url,
                "description": r.description,
                "source": r.source
            }
            for r in results
        ]
    }


@router.get("/episodes/search")
async def search_episodes(
    q: str = Query(..., min_length=2, description="Suchbegriff"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    search_in: str = Query("all", description="all, title, description, transcript")
):
    return await podcast_service.search_episodes(q, limit, offset, search_in)


@router.get("/subscriptions/search")
async def search_subscriptions(
    q: str = Query(..., min_length=2, description="Suchbegriff")
):
    results = await podcast_service.search_subscriptions(q)
    return {"subscriptions": results, "count": len(results)}


# === Statistiken ===

@router.get("/stats")
async def get_stats():
    return await podcast_service.get_stats()


@router.get("/storage/stats")
async def get_storage_stats():
    return await podcast_service.get_storage_stats()


# === Abonnements ===

@router.get("/subscriptions")
async def get_subscriptions():
    subs = await podcast_service.get_subscriptions()
    return {"count": len(subs), "subscriptions": subs}


@router.post("/subscribe")
async def subscribe(req: SubscribeRequest):
    if not req.feed_url:
        raise HTTPException(400, "feed_url erforderlich")
    result = await podcast_service.subscribe(req.feed_url)
    if not result:
        raise HTTPException(400, "Feed konnte nicht geparst werden")
    # das ganze Abo mit Zahlen (Folgen, ungehört): die Oberfläche zeigt es sofort an (RAD-107: vorher 0 Folgen)
    return {"success": True, "podcast": await podcast_service.get_subscription(result["id"]) or result}


@router.get("/refresh-status")
async def refresh_status():
    """Nächster automatischer Refresh-Zeitpunkt"""
    return podcast_service.get_refresh_status()


@router.post("/refresh-all")
async def refresh_all():
    result = await podcast_service.refresh_all()
    podcast_service.reset_refresh_timer()
    return result


@router.delete("/{podcast_id}")
async def unsubscribe(podcast_id: int):
    success = await podcast_service.unsubscribe(podcast_id)
    if not success:
        raise HTTPException(404, "Podcast nicht gefunden")
    return {"success": True}


@router.get("/cover-vorschau")
async def cover_vorschau(adresse: str = Query(min_length=8, max_length=2000)) -> Response:
    """Vorschaubild eines Covervorschlags über die eigene App (der Browser lädt nie direkt von fremden Servern);
    nur von den Bildservern der Coversuche."""
    try:
        inhalt = await coversuche.laden(await podcast_service.netz(), adresse, EIGENES_BILD_HOECHSTENS)
    except ValueError as f:
        raise HTTPException(422, str(f)) from f
    except httpx.HTTPError as f:
        raise HTTPException(502, "Das Bild ließ sich nicht laden") from f
    typ = podcast_service.bildtyp(inhalt)
    if not typ:
        raise HTTPException(415, "Kein Bild")
    return Response(inhalt, media_type=typ, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/{podcast_id}")
async def get_podcast(podcast_id: int):
    podcast = await podcast_service.get_subscription(podcast_id)
    if not podcast:
        raise HTTPException(404, "Podcast nicht gefunden")
    return podcast


@router.post("/{podcast_id}/refresh")
async def refresh_podcast(podcast_id: int):
    result = await podcast_service.refresh_podcast(podcast_id)
    if not result.get("success"):
        raise HTTPException(400, result.get("error", "Aktualisierung fehlgeschlagen"))
    return result


@router.put("/{podcast_id}/categories")
async def update_categories(podcast_id: int, req: CategoriesUpdate):
    success = await podcast_service.update_subscription_categories(podcast_id, req.categories)
    if not success:
        raise HTTPException(404, "Podcast nicht gefunden")
    return {"success": True}


@router.put("/order")
async def reorder_subscriptions(req: ReorderRequest):
    await podcast_service.reorder_subscriptions(req.ordered_ids)
    return {"success": True}


@router.put("/{podcast_id}/anheften")
async def anheften(podcast_id: int, req: AnheftenUpdate):
    """Abo oben anheften oder lösen (RAD-17)."""
    if not await podcast_service.anheften(podcast_id, req.an):
        raise HTTPException(404, "Podcast nicht gefunden")
    return {"success": True}


@router.put("/{podcast_id}/art")
async def art_setzen(podcast_id: int, req: ArtUpdate):
    """Art des Abos (RAD-181): Podcast oder Hörspiel legt den Menüpunkt fest; unter Hörspiele sagt die Gattung, ob es ein
    Hörspiel oder ein Hörbuch ist."""
    if not await podcast_service.art_setzen(podcast_id, req.art, req.gattung):
        raise HTTPException(404, "Podcast nicht gefunden")
    return {"success": True}


@router.put("/{podcast_id}/sortierung")
async def sortierung_setzen(podcast_id: int, req: SortierungUpdate):
    """Sortierung der Folgen dieses Abos merken (RAD-17); leer nimmt die der Ansicht."""
    if not await podcast_service.sortierung_setzen(podcast_id, req.sortierung):
        raise HTTPException(404, "Podcast nicht gefunden")
    return {"success": True}


@router.put("/{podcast_id}/auto-download")
async def set_auto_download(podcast_id: int, req: AutoDownloadUpdate):
    success = await podcast_service.set_auto_download(podcast_id, req.enabled)
    if not success:
        raise HTTPException(404, "Podcast nicht gefunden")
    return {"success": True}


# === Cover-Art ===

def _eigenes_bild_antwort(eigenes, request: Request) -> Response:
    """Ein eigenes Bild kann sich unter derselben Adresse ändern: der Browser fragt mit seinem ETag nach."""
    etag = f'"{hashlib.sha256(eigenes.inhalt).hexdigest()[:32]}"'
    kopf = {"Cache-Control": "no-cache", "ETag": etag}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=kopf)
    return Response(eigenes.inhalt, media_type=eigenes.typ, headers=kopf)


@router.get("/{podcast_id}/image")
async def get_podcast_image(podcast_id: int, request: Request):
    """Podcast Cover-Art ausliefern (mit On-Demand-Download); ein eigenes Cover geht vor (RAD-175). Das eigene kann sich
    unter derselben Adresse ändern, darum fragt der Browser mit seinem ETag nach, statt eine Woche lang das alte zu zeigen."""
    eigenes = podcast_service.eigenes_bild(podcast_id)
    if eigenes is not None:
        return _eigenes_bild_antwort(eigenes, request)

    path = podcast_service.get_image_path(podcast_id)

    # On-Demand: falls kein lokales Bild, aus DB image_url laden und cachen
    if not path:
        from ..database import db_session
        with db_session() as conn:
            c = conn.cursor()
            c.execute("SELECT image_url FROM podcast_subscriptions WHERE id = ?", (podcast_id,))
            row = c.fetchone()
        if row and row["image_url"]:
            await podcast_service.download_image(row["image_url"], podcast_id)
            path = podcast_service.get_image_path(podcast_id)

    if not path:
        raise HTTPException(404, "Kein Cover vorhanden")

    content_type = "image/jpeg"
    if path.suffix == ".png":
        content_type = "image/png"
    elif path.suffix == ".webp":
        content_type = "image/webp"

    return FileResponse(
        path, media_type=content_type,
        headers={"Cache-Control": "public, max-age=604800"}
    )


class EigenesBildStand(BaseModel):
    typ: str
    groesse: int


@router.put("/{podcast_id}/bild")
async def eigenes_bild_setzen(podcast_id: int, request: Request) -> EigenesBildStand:
    """Eigenes Cover des Abos (RAD-175): der Körper ist das Bild selbst (PNG, JPEG, WebP oder GIF, höchstens 5 MB)."""
    try:
        bild = podcast_service.eigenes_bild_setzen(podcast_id, await request.body())
    except PodcastFehler as f:
        raise HTTPException(f.status, str(f)) from f
    return EigenesBildStand(typ=bild.typ, groesse=len(bild.inhalt))


class Covervorschlag(BaseModel):
    quelle: str
    titel: str
    bild: str


class BildAusNetz(BaseModel):
    adresse: str = Field(min_length=8, max_length=2000)


@router.get("/{podcast_id}/cover-vorschlaege")
async def cover_vorschlaege(podcast_id: int, q: Optional[str] = Query(None, max_length=200)) -> List[Covervorschlag]:
    """Covervorschläge aus dem Netz (RAD-181), gesucht nach `q` oder dem Titel des Abos."""
    abo = await podcast_service.get_subscription(podcast_id)
    if not abo:
        raise HTTPException(404, "Podcast nicht gefunden")
    funde = await coversuche.vorschlaege(await podcast_service.netz(), (q or abo["title"]).strip())
    return [Covervorschlag(quelle=v.quelle, titel=v.titel, bild=v.bild) for v in funde]


@router.post("/{podcast_id}/bild-aus-netz")
async def bild_aus_netz(podcast_id: int, req: BildAusNetz) -> EigenesBildStand:
    """Einen Covervorschlag als eigenes Cover übernehmen; nur von den Bildservern der Coversuche."""
    try:
        inhalt = await coversuche.laden(await podcast_service.netz(), req.adresse, EIGENES_BILD_HOECHSTENS)
        bild = podcast_service.eigenes_bild_setzen(podcast_id, inhalt)
    except ValueError as f:
        raise HTTPException(422, str(f)) from f
    except PodcastFehler as f:
        raise HTTPException(f.status, str(f)) from f
    except httpx.HTTPError as f:
        raise HTTPException(502, "Das Bild ließ sich nicht laden") from f
    return EigenesBildStand(typ=bild.typ, groesse=len(bild.inhalt))


@router.delete("/{podcast_id}/bild")
async def eigenes_bild_entfernen(podcast_id: int) -> dict:
    """Eigenes Cover entfernen; danach gilt wieder das aus dem Feed."""
    if not podcast_service.eigenes_bild_entfernen(podcast_id):
        raise HTTPException(404, "Kein eigenes Cover")
    return {"success": True}


class Kapitel(BaseModel):
    """Sprungmarke in einer Folge (RAD-181)"""
    start: float = Field(ge=0)
    titel: str = Field(min_length=1, max_length=300)


class NachgetrageneFolge(BaseModel):
    """Eine Folge, die der Feed nicht mehr führt (RAD-176). `kennung` (guid) fehlt meist; dann gilt die Tonadresse.
    `kapitel`: Sprungmarken, etwa einer aus Kapiteldateien zusammengefügten Hörspielfolge (RAD-181)."""
    titel: str = Field(min_length=1, max_length=500)
    erschienen: datetime
    ton: str = Field("", pattern=r"^(https?://.*)?$")
    beschreibung: str = ""
    dauer_s: int = Field(0, ge=0)
    kennung: str = ""
    kapitel: List[Kapitel] = []


class SammlungNeu(BaseModel):
    titel: str = Field(min_length=1, max_length=300)
    autor: str = ""
    beschreibung: str = ""


@router.post("/sammlung")
async def sammlung_anlegen(daten: SammlungNeu) -> dict:
    """Eigene Sammlung (RAD-176): ein Abo ohne Feed für Aufnahmen, die es nur als eigene Dateien gibt."""
    return {"id": podcast_service.sammlung_anlegen(daten.titel, daten.autor, daten.beschreibung)}


class NachtragStand(BaseModel):
    neu: int


@router.post("/{podcast_id}/folgen")
async def folgen_nachtragen(podcast_id: int, folgen: List[NachgetrageneFolge]) -> NachtragStand:
    """Folgen nachtragen, die der Feed nicht mehr führt; schon vorhandene (gleiche Kennung) bleiben unverändert."""
    try:
        neu = podcast_service.folgen_nachtragen(podcast_id, [
            {"guid": f.kennung or f.ton, "title": f.titel, "description": f.beschreibung, "audio_url": f.ton,
             "duration": f.dauer_s, "published_at": f.erschienen.isoformat(),
             "kapitel": json.dumps([k.model_dump() for k in f.kapitel], ensure_ascii=False) if f.kapitel else ""}
            for f in folgen])
    except PodcastFehler as f:
        raise HTTPException(f.status, str(f)) from f
    return NachtragStand(neu=neu)


# === Episoden ===

@router.get("/episodes/all")
async def get_all_episodes(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    filter_status: str = Query("all"),
    sort_by: str = Query("published_at"),
    sort_order: str = Query("desc"),
    podcast_ids: Optional[str] = Query(None, description="Komma-getrennte Podcast-IDs"),
    q: Optional[str] = Query(None, min_length=2, max_length=200, description="Suchtext in Titel, Beschreibung, Transkript"),
    art: Optional[Literal["podcast", "hoerspiel"]] = Query(None, description="nur Abos dieser Art (RAD-181)"),
):
    """Episoden über alle Abos; mit `q` nur die passenden, mit Abos, Filter und Sortierung wie ohne (RAD-44)"""
    pid_list = None
    if podcast_ids:
        try:
            pid_list = [int(x) for x in podcast_ids.split(",")]
        except ValueError:
            raise HTTPException(400, "Ungültige podcast_ids")

    return await podcast_service.get_all_episodes(
        limit=limit, offset=offset, filter_status=filter_status,
        sort_by=sort_by, sort_order=sort_order, podcast_ids=pid_list, suchtext=q, art=art
    )


@router.get("/{podcast_id}/episodes")
async def get_episodes(
    podcast_id: int,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    filter_status: str = Query("all"),
    sort_by: str = Query("published_at"),
    sort_order: str = Query("desc")
):
    return await podcast_service.get_episodes(
        podcast_id, limit, offset, filter_status, sort_by, sort_order
    )


@router.get("/episodes/{episode_id}")
async def get_episode(episode_id: int):
    episode = await podcast_service.get_episode(episode_id)
    if not episode:
        raise HTTPException(404, "Episode nicht gefunden")
    return episode


@router.put("/episodes/{episode_id}/bild")
async def folgenbild_setzen(episode_id: int, request: Request) -> EigenesBildStand:
    """Eigenes Bild einer Folge (RAD-181), etwa das Cover einer Hörspielfolge; Körper wie beim Cover eines Abos."""
    try:
        bild = podcast_service.eigenes_bild_setzen(episode_id, await request.body(), ziel="folge")
    except PodcastFehler as f:
        raise HTTPException(f.status, str(f)) from f
    return EigenesBildStand(typ=bild.typ, groesse=len(bild.inhalt))


@router.delete("/episodes/{episode_id}/bild")
async def folgenbild_entfernen(episode_id: int) -> dict:
    if not podcast_service.eigenes_bild_entfernen(episode_id, ziel="folge"):
        raise HTTPException(404, "Kein eigenes Bild")
    return {"success": True}


@router.get("/episodes/{episode_id}/image")
async def get_episode_image(episode_id: int, request: Request):
    """Episode-Bild: ein eigenes geht vor (RAD-181), dann das aus dem Feed, sonst das Podcast-Cover (mit On-Demand-Download)"""
    eigenes = podcast_service.eigenes_bild(episode_id, ziel="folge")
    if eigenes is not None:
        return _eigenes_bild_antwort(eigenes, request)
    episode = await podcast_service.get_episode(episode_id)
    if not episode:
        raise HTTPException(404, "Episode nicht gefunden")

    podcast_id = episode["podcast_id"]

    # Zuerst Episode-spezifisches Bild, dann Podcast-Cover
    path = podcast_service.get_image_path(podcast_id, episode_id)
    if not path:
        path = podcast_service.get_image_path(podcast_id)

    # On-Demand: Episode-Bild oder Podcast-Cover herunterladen
    if not path:
        img_url = episode.get("image_url")
        if img_url:
            await podcast_service.download_image(img_url, podcast_id, episode_id)
            path = podcast_service.get_image_path(podcast_id, episode_id)
        if not path:
            from ..database import db_session
            with db_session() as conn:
                c = conn.cursor()
                c.execute("SELECT image_url FROM podcast_subscriptions WHERE id = ?", (podcast_id,))
                row = c.fetchone()
            if row and row["image_url"]:
                await podcast_service.download_image(row["image_url"], podcast_id)
                path = podcast_service.get_image_path(podcast_id)

    if not path:
        raise HTTPException(404, "Kein Bild vorhanden")

    content_type = "image/jpeg"
    if path.suffix == ".png":
        content_type = "image/png"
    elif path.suffix == ".webp":
        content_type = "image/webp"

    return FileResponse(
        path, media_type=content_type,
        headers={"Cache-Control": "public, max-age=604800"}
    )


# === Episode-Playback ===

@router.get("/episodes/{episode_id}/play")
async def play_episode(episode_id: int, request: Request, fassung: str = ""):
    """Heruntergeladene Episode aus der Ablage streamen (mit Range zum Spulen), auf Wunsch eine vertonte Fassung"""
    path = podcast_service.get_episode_audio_path(episode_id, fassung)
    if not path:
        raise HTTPException(404, "Episode nicht heruntergeladen")
    return await ausliefern(path, request)


@router.get("/episodes/{episode_id}/stream")
async def stream_episode(episode_id: int, request: Request):
    """Nicht heruntergeladene Folge eines Abos durchleiten (nur bekannte Folgen, Adresse aus der Datenbank)."""
    episode = await podcast_service.get_episode(episode_id)
    if not episode:
        raise HTTPException(404, "Episode nicht gefunden")
    return await durchleiter.durchleiten(_tonquelle(episode), request.headers.get("range"))


@router.get("/episodes/{episode_id}/datei")
async def folge_als_datei(episode_id: int, request: Request, fassung: str = ""):
    """Folge als Datei auf das Gerät, das fragt (RAD-17, "Herunterladen"): gespeichert aus der Ablage, sonst vom Feed
    durchgeleitet; der Name ist der, den sie in der Ablage trüge ("2026-10-01 Folge 1.mp3")."""
    episode = await podcast_service.get_episode(episode_id)
    if not episode:
        raise HTTPException(404, "Episode nicht gefunden")
    pfad = podcast_service.get_episode_audio_path(episode_id, fassung)
    if fassung and not pfad:
        raise HTTPException(404, "Diese Fassung gibt es nicht")
    if pfad:
        return await ausliefern(pfad, request, herunterladen=True)
    adresse = _tonquelle(episode)
    endung = tondatei.endung(episode.get("audio_url") or adresse)
    name = orte.folge(episode.get("podcast_title") or "", episode.get("title") or "", episode.get("published_at"), endung)
    name = name.rsplit("/", 1)[-1]
    return await durchleiter.durchleiten(adresse, request.headers.get("range"),
                                         {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})


@router.get("/episodes/{episode_id}/ausschnitt")
async def folge_ausschnitt(episode_id: int, ab: float = Query(..., ge=0), bis: float = Query(..., gt=0), fassung: str = ""):
    """Ausschnitt der Folge als Audiodatei (RAD-172): höchstens zehn Minuten, aus der gespeicherten Datei oder vom
    Anbieter, ohne Neukodierung wo möglich. Die Datei wird nach der Auslieferung gelöscht."""
    try:
        ergebnis = await ausschnitt.schneiden(episode_id, ab, bis, fassung)
    except ausschnitt.AusschnittFehler as f:
        raise HTTPException(f.status, str(f)) from f
    return FileResponse(ergebnis.datei, media_type=ergebnis.inhaltstyp,
                        background=BackgroundTask(ergebnis.datei.unlink, missing_ok=True))


# === Episode-Position und Status ===

@router.put("/episodes/{episode_id}/position")
async def update_position(episode_id: int, update: PositionUpdate):
    success = await podcast_service.update_episode_position(
        episode_id, update.position_seconds
    )
    if not success:
        raise HTTPException(404, "Episode nicht gefunden")
    return {"success": True, "position_seconds": update.position_seconds}


@router.put("/episodes/{episode_id}/played")
async def mark_played(episode_id: int):
    success = await podcast_service.mark_played(episode_id)
    if not success:
        raise HTTPException(404, "Episode nicht gefunden")
    return {"success": True}


@router.put("/episodes/{episode_id}/unplayed")
async def mark_unplayed(episode_id: int):
    success = await podcast_service.mark_unplayed(episode_id)
    if not success:
        raise HTTPException(404, "Episode nicht gefunden")
    return {"success": True}


@router.put("/{podcast_id}/mark-all-played")
async def mark_all_played(podcast_id: int):
    count = await podcast_service.mark_all_played(podcast_id)
    return {"success": True, "count": count}


# === Downloads ===

@router.post("/episodes/{episode_id}/download")
async def download_episode(episode_id: int):
    result = await podcast_service.download_episode(episode_id)
    if not result.get("success"):
        raise HTTPException(result.get("status", 400), result.get("error", "Download fehlgeschlagen"))
    return result


@router.post("/episodes/{episode_id}/datei-uebernehmen")
async def datei_uebernehmen(episode_id: int, request: Request,
                            dateiname: str = Header("", alias="X-Dateiname", max_length=500)) -> Uebernommen:
    """Eine vorhandene Datei als gespeicherte Folge übernehmen (RAD-175), etwa eine, die das Archiv nicht hat. Der Körper
    ist die Datei selbst, der Kopf X-Dateiname ihr Name (URL-kodiert, für die Endung). Dateikopf und, wo bekannt, Größe
    werden geprüft; abgelegt wird wie beim Herunterladen."""
    datei = get_arbeit_dir("uebernahme") / f"{uuid.uuid4().hex}.part"
    try:
        with datei.open("wb") as ziel:
            async for stueck in request.stream():
                ziel.write(stueck)
        pfad, groesse = await podcast_service.datei_uebernehmen(episode_id, datei, unquote(dateiname))
    except PodcastFehler as f:
        raise HTTPException(f.status, str(f)) from f
    finally:
        datei.unlink(missing_ok=True)
    return Uebernommen(pfad=pfad, groesse=groesse)


@router.post("/{podcast_id}/download-batch")
async def download_batch(podcast_id: int, req: BatchDownloadRequest):
    if not req.episode_ids:
        raise HTTPException(400, "episode_ids erforderlich")
    result = await podcast_service.download_episodes_batch(req.episode_ids)
    return result


@router.delete("/episodes/{episode_id}/download")
async def delete_download(episode_id: int):
    success = await podcast_service.delete_episode_download(episode_id)
    if not success:
        raise HTTPException(404, "Episode nicht gefunden")
    return {"success": True}


@router.delete("/{podcast_id}/played-downloads")
async def delete_played_downloads(podcast_id: int):
    """Gehörte Downloads eines Podcasts löschen"""
    count = await podcast_service.delete_played_downloads(podcast_id)
    return {"success": True, "deleted": count}
