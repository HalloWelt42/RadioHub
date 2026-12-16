"""Archiv-Abos (RAD-175): Podcasts, deren Server abgeschaltet ist, aus dem Webarchiv. Anlegen oder ein bestehendes Abo
umwandeln, das schonende Sichern aller Folgen ein- und ausschalten, Stand lesen."""
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ..services import archivfolgen
from ..services.archiv import ArchivFehler
from ..services.archivsicherung import LaufendeFolge, archivsicherung
from ..services.podcast import PodcastFehler, podcast_service

router = APIRouter(prefix="/api/podcasts", tags=["archivabos"])


class ArchivAnlegen(BaseModel):
    #: Originaladresse des abgeschalteten Feeds (bleibt die Kennung des Abos)
    feed_url: str = Field(min_length=8, max_length=2000)


class ArchivSichern(BaseModel):
    an: bool


class ArchivStand(archivfolgen.Zahlen):
    podcast_id: int
    #: Abrufadresse der Aufnahme des Feeds im Archiv
    archiv_feed: str
    sichern: bool
    #: die Folge des Abos, die gerade gesichert wird oder wartet
    laufend: LaufendeFolge | None = None


class ArchivAbo(BaseModel):
    #: das Abo wie in der Liste der Abos (mit archiv und archiv_sichern)
    podcast: dict[str, Any]
    #: ein bestehendes Abo mit dieser feed_url wurde zum Archiv-Abo
    umgewandelt: bool
    archiv: ArchivStand


async def _abo(podcast_id: int) -> dict:
    abo = await podcast_service.get_subscription(podcast_id)
    if not abo:
        raise HTTPException(404, "Podcast nicht gefunden")
    if not abo["archiv"]:
        raise HTTPException(404, "Kein Archiv-Abo")
    return abo


async def _stand(abo: dict, request: Request) -> ArchivStand:
    laufend = await archivsicherung.laufend(request.app.state.geruest.auftraege, abo["id"])
    return ArchivStand(**archivfolgen.zahlen(abo["id"]).model_dump(), podcast_id=abo["id"], archiv_feed=abo["archiv_feed"],
                       sichern=abo["archiv_sichern"], laufend=laufend)


@router.post("/archiv")
async def archiv_anlegen(req: ArchivAnlegen, request: Request) -> ArchivAbo:
    """Archiv-Abo anlegen oder das bestehende Abo mit dieser feed_url umwandeln (Hörstände bleiben). Fragt das Archiv
    und dauert darum eine Weile; ein erneuter Aufruf sucht die beste Aufnahme neu und gleicht die Folgen ab."""
    try:
        podcast_id, umgewandelt = await podcast_service.archiv_anlegen(req.feed_url)
    except PodcastFehler as f:
        raise HTTPException(f.status, str(f)) from f
    except ArchivFehler as f:
        raise HTTPException(503 if f.voruebergehend else 502, str(f)) from f
    abo = await _abo(podcast_id)
    return ArchivAbo(podcast=abo, umgewandelt=umgewandelt, archiv=await _stand(abo, request))


@router.put("/{podcast_id}/archiv-sichern")
async def archiv_sichern(podcast_id: int, req: ArchivSichern, request: Request) -> ArchivStand:
    """Alle Folgen schonend in die Ablage sichern, eine nach der anderen (ausschalten hält nach der laufenden an)."""
    await _abo(podcast_id)
    await podcast_service.archiv_sichern(podcast_id, req.an)
    if req.an:
        archivsicherung.wecken()
    return await _stand(await _abo(podcast_id), request)


@router.get("/{podcast_id}/archiv")
async def archiv_stand(podcast_id: int, request: Request) -> ArchivStand:
    return await _stand(await _abo(podcast_id), request)
