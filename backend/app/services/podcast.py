"""
RadioHub v0.2.4 - Podcast Service

Podcast-Suche (iTunes + fyyd), Abonnements, Episoden, Downloads,
Cover-Art-Persistierung, erweiterte Filter/Sortierung, Statistiken.

Archiv-Abos (RAD-175): ein Abo, dessen Server abgeschaltet ist, liest Feed, Folgen und Bilder aus einem Webarchiv
(`archiv`). feed_url bleibt die Originaladresse und Kennung des Abos, archiv_feed nennt die archivierte Aufnahme des
Feeds; ein Abo wird zum Archiv-Abo, ohne Hörstände zu verlieren. Woher der Ton einer Folge kommt, sagt allein
`tonquelle`; ihren Stand im Archiv führt `archivfolgen`.
"""
import asyncio
import logging
import math
import time
import httpx
import hashlib
import uuid
import shutil
import re
from pathlib import Path
from datetime import datetime
from email.utils import parsedate_to_datetime
from dataclasses import dataclass
from typing import List, Optional
from xml.etree import ElementTree as ET

from ..ablage import AblageFehler, ablage, orte
from ..database import db_session
from ..config import DATA_DIR, get_arbeit_dir, get_cache_dir
from ..einstellungen import stand as einstellungen_stand
from . import archiv, archivfolgen, seitenquellen, tondatei
from .config_service import config_service

logger = logging.getLogger("radiohub.podcast")


# Zahl und Dauer der Werbestellen je Folge in den Listen (RAD-32); die Folge heißt in den Abfragen pe
FOLGEN_SPALTEN = ("(SELECT COUNT(*) FROM werbestellen w WHERE w.folge_id = pe.id AND w.verworfen = 0) AS werbung_anzahl, "
                   "(SELECT COALESCE(SUM(w.bis - w.von), 0) FROM werbestellen w WHERE w.folge_id = pe.id AND w.verworfen = 0) AS werbung_dauer, "
                  "(SELECT group_concat(f.sprache) FROM podcast_fassungen f WHERE f.folge_id = pe.id) AS fassungen, "
                  "EXISTS (SELECT 1 FROM folgen_bilder b WHERE b.folge_id = pe.id) AS eigenes_bild, "
                  "(SELECT COUNT(*) FROM zusatzmaterial z WHERE z.folge_id = pe.id) AS zusatzmaterial")

#: eigene Bilder (Nutzerdaten in der Datenbank): je Ziel Tabelle, Spalte der Kennung, Tabelle des Besitzers, Name im Fehler
EIGENE_BILDER = {
    "abo": ("abo_bilder", "podcast_id", "podcast_subscriptions", "Podcast"),      # RAD-175
    "folge": ("folgen_bilder", "folge_id", "podcast_episodes", "Folge"),          # RAD-181
}


#: Filter der Folgenlisten (eine Tabelle für die Liste eines Abos und die über alle): Bedingung in SQL
BILD_WIEDER_S = 12 * 3600   # so lange fragt niemand ein Bild erneut an, das nicht zu holen war

FOLGENFILTER: dict[str, str] = {
    "unplayed": "pe.is_played = 0",
    "downloaded": "pe.is_downloaded = 1",
    "played": "pe.is_played = 1",
    "started": "pe.is_played = 0 AND pe.resume_position > 0",       # angefangen, zum Weiterhören (RAD-181)
    "today": "datetime(pe.published_at) >= datetime('now', 'localtime', '-1 day')",
    "week": "datetime(pe.published_at) >= datetime('now', 'localtime', '-7 days')",
}
FOLGENSORTIERUNG = {"published_at", "title", "duration"}
ABOARTEN = ("podcast", "hoerspiel")
GATTUNGEN = ("hoerspiel", "hoerbuch")       # was ein Werk unter Hörspiele ist (RAD-181)


def _bilder_dir(podcast_id: int) -> Path:
    """Cover sind Zwischenspeicher (jederzeit neu ladbar) und liegen im Cache, nicht in der Ablage."""
    return get_cache_dir() / "podcast-bilder" / str(podcast_id)


#: Kennung einer eigenen Sammlung statt einer Feedadresse (RAD-176)
SAMMLUNG = "sammlung:"


def _ohne_schema(kennung: str) -> str:
    """Kennung ohne http:// oder https:// vorn, zum Vergleich."""
    for vorn in ("https://", "http://"):
        if kennung.startswith(vorn):
            return kennung[len(vorn):]
    return kennung


def _anderes_schema(kennung: str) -> str:
    """Dieselbe Kennung mit dem anderen Schema (http statt https und umgekehrt); leer, wenn sie keins hat."""
    if kennung.startswith("https://"):
        return "http://" + kennung[8:]
    if kennung.startswith("http://"):
        return "https://" + kennung[7:]
    return ""


def ist_sammlung(feed_url: str) -> bool:
    return (feed_url or "").startswith(SAMMLUNG)


class PodcastFehler(Exception):
    """Fachfehler um Abos und Folgen mit HTTP-Status für die Schnittstelle (RAD-175)."""

    def __init__(self, text: str, status: int = 400) -> None:
        super().__init__(text)
        self.status = status


#: eigenes Cover eines Abos (RAD-175): Dateikopf und Inhaltstyp; WebP trägt "WEBP" zusätzlich an Byte 8
BILDKOEPFE: tuple[tuple[bytes, str], ...] = ((b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"),
                                            (b"RIFF", "image/webp"), (b"GIF87a", "image/gif"), (b"GIF89a", "image/gif"))
EIGENES_BILD_HOECHSTENS = 5_000_000


@dataclass(frozen=True)
class EigenesBild:
    inhalt: bytes
    typ: str


@dataclass
class PodcastSearchResult:
    title: str
    author: str
    feed_url: str
    image_url: str
    description: str
    source: str  # "itunes" oder "fyyd"


def _neu_seit(tage: int) -> str:
    return f"COALESCE(SUM(is_played = 0 AND datetime(published_at) >= datetime('now', 'localtime', '-{tage} days')), 0)"


#: Abos mit ihren Zahlen, jede Tabelle einmal gezählt (RAD-136): einzelne Unterabfragen je Abo und Zahl brauchten auf dem Pi
#: vier Sekunden und hielten so lange den ganzen Dienst an, auch den Zeitversatz
ABOS_MIT_ZAHLEN = f"""SELECT ps.*, COALESCE(z.episode_count, 0) AS episode_count, COALESCE(z.downloaded_count, 0) AS downloaded_count,
    COALESCE(z.unplayed_count, 0) AS unplayed_count, COALESCE(z.today_unplayed, 0) AS today_unplayed,
    COALESCE(z.week_unplayed, 0) AS week_unplayed, COALESCE(z.month_unplayed, 0) AS month_unplayed,
    COALESCE(z.total_duration, 0) AS total_duration, COALESCE(w.werbung_folgen, 0) AS werbung_folgen,
    (SELECT COUNT(*) FROM zusatzmaterial zm WHERE zm.podcast_id = ps.id) AS zusatzmaterial
    FROM podcast_subscriptions ps
    LEFT JOIN (SELECT podcast_id, COUNT(*) AS episode_count, SUM(is_downloaded = 1) AS downloaded_count, SUM(is_played = 0) AS unplayed_count,
               {_neu_seit(1)} AS today_unplayed, {_neu_seit(7)} AS week_unplayed, {_neu_seit(30)} AS month_unplayed,
               SUM(duration) AS total_duration FROM podcast_episodes GROUP BY podcast_id) z ON z.podcast_id = ps.id
    LEFT JOIN (SELECT e.podcast_id, COUNT(DISTINCT w.folge_id) AS werbung_folgen FROM werbestellen w
               JOIN podcast_episodes e ON e.id = w.folge_id WHERE w.verworfen = 0 GROUP BY e.podcast_id) w ON w.podcast_id = ps.id"""


class PodcastService:
    REFRESH_INTERVAL = 6 * 3600  # 6 Stunden (Fallback)

    def __init__(self):
        self.client: Optional[httpx.AsyncClient] = None
        self._next_refresh_at: Optional[datetime] = None
        self._downloading: set[int] = set()  # Aktive Downloads (episode_id)
        self._bild_fehlt: dict[str, float] = {}  # Adresse eines Bildes, das nicht zu holen war -> wann (RAD-200)

    @property
    def refresh_interval(self) -> int:
        """Refresh-Intervall aus Config oder Fallback"""
        return config_service.get("podcast_refresh_interval", self.REFRESH_INTERVAL)

    @property
    def auto_refresh_enabled(self) -> bool:
        """Auto-Refresh aus Config"""
        return config_service.get("podcast_auto_refresh", True)

    def get_refresh_status(self) -> dict:
        """Refresh-Timer Status für Frontend"""
        interval = self.refresh_interval
        return {
            "next_refresh_at": self._next_refresh_at.isoformat() if self._next_refresh_at else None,
            "interval_hours": interval // 3600,
            "auto_refresh": self.auto_refresh_enabled
        }

    def set_next_refresh(self, dt: datetime):
        self._next_refresh_at = dt

    def reset_refresh_timer(self):
        from datetime import timedelta
        self._next_refresh_at = datetime.now() + timedelta(seconds=self.refresh_interval)

    async def netz(self) -> httpx.AsyncClient:
        """Der gemeinsame Client für Anfragen ins Netz (auch für die Coversuche, RAD-181)."""
        return await self._get_client()

    async def _get_client(self) -> httpx.AsyncClient:
        if not self.client:
            self.client = httpx.AsyncClient(timeout=30.0, follow_redirects=True)
        return self.client

    async def close(self):
        if self.client:
            await self.client.aclose()
            self.client = None

    # =========================================================================
    # Suche
    # =========================================================================

    async def search(self, query: str, source: str = "all", limit: int = 20) -> List[PodcastSearchResult]:
        """Sucht Podcasts über iTunes und/oder fyyd"""
        results = []

        if source in ("all", "itunes"):
            results.extend(await self._search_itunes(query, limit))

        if source in ("all", "fyyd"):
            results.extend(await self._search_fyyd(query, limit))

        # Deduplizieren nach Feed-URL
        seen = set()
        unique = []
        for r in results:
            if r.feed_url not in seen:
                seen.add(r.feed_url)
                unique.append(r)

        return unique[:limit]

    async def _search_itunes(self, query: str, limit: int) -> List[PodcastSearchResult]:
        try:
            client = await self._get_client()
            itunes_url = config_service.get("service_itunes_search_url", "https://itunes.apple.com/search")
            resp = await client.get(
                itunes_url,
                params={"term": query, "media": "podcast", "limit": limit}
            )
            if resp.status_code != 200:
                return []

            results = []
            for item in resp.json().get("results", []):
                results.append(PodcastSearchResult(
                    title=item.get("collectionName", ""),
                    author=item.get("artistName", ""),
                    feed_url=item.get("feedUrl", ""),
                    image_url=item.get("artworkUrl600", item.get("artworkUrl100", "")),
                    description=item.get("collectionName", ""),
                    source="itunes"
                ))
            return results
        except Exception as e:
            logger.warning(f"iTunes search error: {e}")
            return []

    async def _search_fyyd(self, query: str, limit: int) -> List[PodcastSearchResult]:
        try:
            client = await self._get_client()
            fyyd_url = config_service.get("service_fyyd_search_url", "https://api.fyyd.de/0.2/search/podcast")
            resp = await client.get(
                fyyd_url,
                params={"title": query, "count": limit}
            )
            if resp.status_code != 200:
                return []

            results = []
            for item in resp.json().get("data", []):
                results.append(PodcastSearchResult(
                    title=item.get("title", ""),
                    author=item.get("author", ""),
                    feed_url=item.get("xmlURL", ""),
                    image_url=item.get("imgURL", ""),
                    description=item.get("description", "")[:500] if item.get("description") else "",
                    source="fyyd"
                ))
            return results
        except Exception as e:
            logger.warning(f"fyyd search error: {e}")
            return []

    # =========================================================================
    # Abonnements
    # =========================================================================

    async def subscribe(self, feed_url: str) -> Optional[dict]:
        """Podcast abonnieren + Cover-Art herunterladen"""
        feed_data = await self._parse_feed(feed_url)
        if not feed_data:
            return None

        with db_session() as conn:
            c = conn.cursor()
            # Erneutes Abonnieren frischt nur die Angaben des Feeds auf. Früher ersetzte INSERT OR REPLACE die Zeile;
            # über ON DELETE CASCADE verschwanden dabei alle Folgen mit Hörstand, Kategorien und Einstellungen (RAD-2).
            c.execute('''INSERT INTO podcast_subscriptions
                (feed_url, title, author, description, image_url, last_updated, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(feed_url) DO UPDATE SET
                    title = excluded.title, author = excluded.author, description = excluded.description,
                    image_url = excluded.image_url, last_updated = excluded.last_updated''',
                (feed_url, feed_data["title"], feed_data["author"],
                 feed_data["description"][:1000] if feed_data["description"] else "",
                 feed_data["image_url"], datetime.now().isoformat(),
                 datetime.now().isoformat()))

            podcast_id = c.execute("SELECT id FROM podcast_subscriptions WHERE feed_url = ?",
                                   (feed_url,)).fetchone()[0]

            # Kategorien aus Feed speichern
            if feed_data.get("categories"):
                c.execute("UPDATE podcast_subscriptions SET categories = ? WHERE id = ?",
                          (",".join(feed_data["categories"]), podcast_id))

            # Episoden speichern
            for ep in feed_data.get("episodes", []):
                self._folge_einfuegen(c, podcast_id, ep)

        # Cover-Art async herunterladen
        if feed_data.get("image_url"):
            try:
                await self.download_image(feed_data["image_url"], podcast_id)
            except Exception as e:
                logger.warning(f"Cover-Art download fehlgeschlagen: {e}")

        return {"id": podcast_id, "title": feed_data["title"], "feed_url": feed_url}

    @staticmethod
    def _folge_einfuegen(c, podcast_id: int, ep: dict) -> bool:
        """Folge aus dem Feed einfügen, wenn das Abo sie noch nicht hat (Kennung guid); True, wenn sie neu ist. Eine Kennung,
        die sich nur in http und https unterscheidet, ist dieselbe Folge (ältere Aufnahmen im Archiv führen oft http)."""
        andere = _anderes_schema(ep["guid"] or "")
        if andere and c.execute("SELECT 1 FROM podcast_episodes WHERE podcast_id = ? AND guid = ?",
                                (podcast_id, andere)).fetchone():
            return False
        c.execute('''INSERT OR IGNORE INTO podcast_episodes
            (podcast_id, guid, title, description, audio_url, duration,
             published_at, image_url, transcript_url, chapters_url, kapitel)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (podcast_id, ep["guid"], ep["title"],
             ep["description"][:2000] if ep["description"] else "",
             ep["audio_url"], ep.get("duration", 0),
             ep.get("published_at"), ep.get("image_url", ""),
             ep.get("transcript_url", ""), ep.get("chapters_url", ""), ep.get("kapitel", "")))
        return c.rowcount > 0

    def sammlung_anlegen(self, titel: str, autor: str = "", beschreibung: str = "") -> int:
        """Eigene Sammlung anlegen (RAD-176): ein Abo ohne Feed für Aufnahmen, die es nur als eigene Dateien gibt (etwa
        mitgeschnittene Sendungen). Kennung ist `sammlung:<uuid>`; das Aktualisieren lässt sie aus, Folgen kommen über
        `folgen_nachtragen` und ihre Dateien über das Übernehmen. Liefert die ID des Abos."""
        with db_session() as conn:
            return conn.execute(
                """INSERT INTO podcast_subscriptions (feed_url, title, author, description, image_url, last_updated, created_at)
                   VALUES (?, ?, ?, ?, '', ?, ?)""",
                (f"{SAMMLUNG}{uuid.uuid4().hex}", titel, autor, beschreibung[:1000], datetime.now().isoformat(),
                 datetime.now().isoformat())).lastrowid

    def folgen_nachtragen(self, podcast_id: int, folgen: list[dict]) -> int:
        """Folgen, die der Feed nicht mehr führt, aus einer anderen Quelle nachtragen (alte Podcastseite, Aufnahme im
        Archiv); jede wie aus dem Feed (`_folge_einfuegen`), Kennung guid. Der Abruf des Feeds fügt nur hinzu, darum
        bleiben sie. Eine Folge ohne Tonadresse (es gibt sie nur als eigene Datei, etwa eine lange Fassung) braucht eine
        Kennung und spielt erst, wenn ihre Datei übernommen ist. Liefert, wie viele neu sind. Nicht bei Archiv-Abos: deren
        Folgen kommen nur aus dem Archiv."""
        sub = self._abo_zeile(podcast_id)
        if sub is None:
            raise PodcastFehler("Podcast nicht gefunden", 404)
        if sub["archiv_feed"]:
            raise PodcastFehler("Ein Archiv-Abo bekommt seine Folgen nur aus dem Archiv", 409)
        if any(not f["guid"] for f in folgen):
            raise PodcastFehler("Eine Folge ohne Tonadresse braucht eine Kennung", 422)
        with db_session() as conn:
            c = conn.cursor()
            return sum(self._folge_einfuegen(c, podcast_id, f) for f in folgen)

    @staticmethod
    def _kennungen(podcast_id: int) -> frozenset[str]:
        """Kennungen (guid) der Folgen eines Abos; eine Seitenquelle liest damit nur, was fehlt."""
        with db_session() as conn:
            return frozenset(z[0] for z in conn.execute("SELECT guid FROM podcast_episodes WHERE podcast_id = ?",
                                                        (podcast_id,)))

    @staticmethod
    def _abo_zeile(podcast_id: int):
        with db_session() as conn:
            return conn.execute("SELECT id, feed_url, archiv_feed FROM podcast_subscriptions WHERE id = ?", (podcast_id,)).fetchone()

    async def unsubscribe(self, podcast_id: int) -> bool:
        """Podcast-Abo entfernen (lokale Dateien bleiben erhalten)"""
        with db_session() as conn:
            c = conn.cursor()
            c.execute("DELETE FROM podcast_episodes WHERE podcast_id = ?", (podcast_id,))
            c.execute("DELETE FROM podcast_subscriptions WHERE id = ?", (podcast_id,))
            return c.rowcount > 0

    async def get_subscriptions(self) -> List[dict]:
        """Alle Abos mit Episoden-Statistiken"""
        with db_session() as conn:
            c = conn.cursor()
            c.execute(f"{ABOS_MIT_ZAHLEN} ORDER BY ps.angeheftet DESC, ps.sort_order, ps.title")
            return [self._mit_angaben(dict(row)) for row in c.fetchall()]

    def _mit_angaben(self, abo: dict) -> dict:
        """Was die Oberfläche zum Abo braucht und nicht in der Tabelle steht: das Cover und ob es ein Archiv-Abo ist."""
        return self._mit_archivangabe(self._mit_bildangabe(abo))

    def _mit_bildangabe(self, abo: dict) -> dict:
        """hat_bild: das Abo hat ein eigenes Cover oder das aus dem Feed liegt im Zwischenspeicher (RAD-85). Ohne es fragt
        die Oberfläche kein Bild an und zeigt das Kürzel; neu geladen wird es beim nächsten Aktualisieren des Abos."""
        abo["hat_bild"] = self.eigenes_bild(abo["id"]) is not None or self.get_image_path(abo["id"]) is not None
        return abo

    # ----- Eigenes Bild eines Abos (RAD-175) oder einer Folge (RAD-181): geht dem aus dem Feed vor, liegt in der Datenbank

    @staticmethod
    def eigenes_bild(kennung: int, ziel: str = "abo") -> Optional[EigenesBild]:
        tabelle, spalte, _, _ = EIGENE_BILDER[ziel]
        with db_session() as conn:
            row = conn.execute(f"SELECT inhalt, typ FROM {tabelle} WHERE {spalte} = ?", (kennung,)).fetchone()
        return EigenesBild(inhalt=bytes(row["inhalt"]), typ=row["typ"]) if row else None

    @staticmethod
    def bildtyp(inhalt: bytes) -> Optional[str]:
        """Bildformat nach den ersten Bytes (PNG, JPEG, WebP, GIF), None für alles andere."""
        typ = next((t for kopf, t in BILDKOEPFE if inhalt.startswith(kopf)), None)
        return None if typ == "image/webp" and inhalt[8:12] != b"WEBP" else typ

    @staticmethod
    def eigenes_bild_setzen(kennung: int, inhalt: bytes, ziel: str = "abo") -> EigenesBild:
        """PodcastFehler 404 ohne Abo bzw. Folge, 413 zu groß, 415 kein Bild in einem der Formate der Oberfläche."""
        tabelle, spalte, besitzer, name = EIGENE_BILDER[ziel]
        if len(inhalt) > EIGENES_BILD_HOECHSTENS:
            raise PodcastFehler(f"Das Bild ist größer als {EIGENES_BILD_HOECHSTENS // 1_000_000} MB", 413)
        typ = PodcastService.bildtyp(inhalt)
        if typ is None:
            raise PodcastFehler("Kein Bild als PNG, JPEG, WebP oder GIF", 415)
        with db_session() as conn:
            if conn.execute(f"SELECT 1 FROM {besitzer} WHERE id = ?", (kennung,)).fetchone() is None:
                raise PodcastFehler(f"{name} nicht gefunden", 404)
            conn.execute(f"""INSERT INTO {tabelle} ({spalte}, inhalt, typ, geaendert_am) VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                            ON CONFLICT({spalte}) DO UPDATE SET inhalt = excluded.inhalt, typ = excluded.typ,
                            geaendert_am = excluded.geaendert_am""", (kennung, inhalt, typ))
        return EigenesBild(inhalt=inhalt, typ=typ)

    @staticmethod
    def eigenes_bild_entfernen(kennung: int, ziel: str = "abo") -> bool:
        """Danach gilt wieder das Bild aus dem Feed."""
        tabelle, spalte, _, _ = EIGENE_BILDER[ziel]
        with db_session() as conn:
            return conn.execute(f"DELETE FROM {tabelle} WHERE {spalte} = ?", (kennung,)).rowcount > 0

    @staticmethod
    def _mit_archivangabe(abo: dict) -> dict:
        """archiv: das Abo liest nur noch das Webarchiv; archiv_sichern: es sichert alle Folgen schonend in die Ablage
        (RAD-175, auch gewöhnliche Abos seit RAD-194); sichern_pause_s: seine Pause nach jeder Folge (0: die allgemeine)."""
        abo["archiv"] = bool(abo.get("archiv_feed"))
        abo["archiv_sichern"] = bool(abo.get("archiv_sichern"))
        abo["sichern_pause_s"] = int(abo.get("sichern_pause_s") or 0)
        return abo

    async def get_subscription(self, podcast_id: int) -> Optional[dict]:
        with db_session() as conn:
            c = conn.cursor()
            c.execute(f"{ABOS_MIT_ZAHLEN} WHERE ps.id = ?", (podcast_id,))
            row = c.fetchone()
            return self._mit_angaben(dict(row)) if row else None

    async def reorder_subscriptions(self, ordered_ids: List[int]) -> bool:
        """Reihenfolge der Podcast-Abos speichern"""
        with db_session() as conn:
            c = conn.cursor()
            for idx, pid in enumerate(ordered_ids):
                c.execute("UPDATE podcast_subscriptions SET sort_order = ? WHERE id = ?", (idx, pid))
            conn.commit()
        return True

    async def refresh_podcast(self, podcast_id: int) -> dict:
        """Podcast-Feed neu laden, neue Episoden hinzufügen"""
        sub = await self.get_subscription(podcast_id)
        if not sub:
            return {"success": False, "error": "Podcast nicht gefunden"}
        if ist_sammlung(sub["feed_url"]):  # eigene Sammlung: kein Feed, nichts abzurufen (RAD-176)
            return {"success": True, "new_episodes": 0}
        if sub["archiv"]:               # nie das abgeschaltete Original, nur die Aufnahme im Archiv (RAD-175)
            try:
                return {"success": True, "new_episodes": await self._archiv_einlesen(sub["feed_url"], sub["archiv_feed"])}
            except (archiv.ArchivFehler, PodcastFehler) as f:
                return {"success": False, "error": str(f)}

        feed_data = await self._parse_feed(sub["feed_url"], self._kennungen(podcast_id))
        if not feed_data:
            return {"success": False, "error": "Feed nicht erreichbar"}

        new_episodes = 0
        with db_session() as conn:
            c = conn.cursor()
            # was danach eine höhere ID hat, ist in diesem Abruf neu (für "Neue speichern", RAD-194)
            bis_jetzt = c.execute("SELECT COALESCE(MAX(id), 0) FROM podcast_episodes").fetchone()[0]

            # Podcast-Metadaten aktualisieren
            c.execute('''UPDATE podcast_subscriptions SET
                title = ?, author = ?, description = ?, image_url = ?, last_updated = ?
                WHERE id = ?''',
                (feed_data["title"], feed_data["author"],
                 feed_data["description"][:1000] if feed_data["description"] else "",
                 feed_data["image_url"], datetime.now().isoformat(), podcast_id))

            # Kategorien aktualisieren
            if feed_data.get("categories"):
                c.execute("UPDATE podcast_subscriptions SET categories = ? WHERE id = ?",
                          (",".join(feed_data["categories"]), podcast_id))

            # Neue Episoden einfügen
            for ep in feed_data.get("episodes", []):
                if self._folge_einfuegen(c, podcast_id, ep):
                    new_episodes += 1
                elif ep.get("chapters_url"):
                    c.execute("UPDATE podcast_episodes SET chapters_url = ? WHERE podcast_id = ? AND guid = ? AND chapters_url = ''",
                              (ep["chapters_url"], podcast_id, ep["guid"]))

        # Cover aktualisieren
        if feed_data.get("image_url"):
            try:
                await self.download_image(feed_data["image_url"], podcast_id)
            except Exception:
                pass

        if sub.get("archiv_sichern") and new_episodes > 0:   # neue Folgen schonend mitsichern (RAD-194)
            with db_session() as conn:
                archivfolgen.feedfolgen_eintragen(conn, podcast_id)

        # Auto-Download für neue Episoden
        if sub.get("auto_download") and new_episodes > 0:
            try:
                await self._auto_download_new(podcast_id, bis_jetzt)
            except Exception as e:
                logger.warning(f"Auto-Download fehlgeschlagen: {e}")

        # Neue Folgen von selbst auf Werbung durchsuchen (Schalter des Abos, RAD-32); nach dem Auto-Download, damit der
        # Vergleich zweier Fassungen die gespeicherten Folgen schon vorfindet
        if sub.get("werbung_pruefen") and new_episodes > 0:
            try:
                await self._werbung_pruefen(podcast_id, new_episodes)
            except Exception as e:
                logger.warning(f"Werbung prüfen fehlgeschlagen: {e}")

        return {"success": True, "new_episodes": new_episodes}

    async def _werbung_pruefen(self, podcast_id: int, anzahl: int):
        """die neuesten Folgen eines Abos über alle möglichen Quellen auf Werbung durchsuchen"""
        from . import werbestellen
        with db_session() as conn:
            neue = [dict(r) for r in conn.execute(
                "SELECT * FROM podcast_episodes WHERE podcast_id = ? ORDER BY id DESC LIMIT ?", (podcast_id, anzahl)).fetchall()]
        for folge in neue:
            if werbestellen.quellen(folge):
                await werbestellen.suchen(folge, lambda *_: None)

    async def refresh_all(self) -> dict:
        """Alle Feeds aktualisieren"""
        alle = await self.get_subscriptions()
        # Archiv-Abos ändern sich nicht; das Archiv wird nur auf ausdrücklichen Wunsch gefragt (RAD-175)
        subs = [s for s in alle if not s["archiv"]]
        results = {"total": len(subs), "refreshed": 0, "new_episodes": 0, "errors": 0, "archiv": len(alle) - len(subs)}

        for sub in subs:
            try:
                result = await self.refresh_podcast(sub["id"])
                if result.get("success"):
                    results["refreshed"] += 1
                    results["new_episodes"] += result.get("new_episodes", 0)
                else:
                    results["errors"] += 1
            except Exception:
                results["errors"] += 1

        return results

    # =========================================================================
    # Archiv-Abos (RAD-175)
    # =========================================================================

    async def archiv_anlegen(self, feed_url: str) -> tuple[int, bool]:
        """Archiv-Abo zu einem abgeschalteten Feed anlegen oder das bestehende Abo mit dieser feed_url dazu machen
        (Hörstände, Kategorien, Ordner und Downloads bleiben). Nimmt die vollständigste Aufnahme des Feeds im Archiv;
        ein erneuter Aufruf sucht sie neu. Liefert (Abo, ob ein bestehendes umgewandelt wurde). ArchivFehler, wenn das
        Archiv nicht liefert; PodcastFehler 404 ohne Aufnahme."""
        feed_url = feed_url.strip()
        wa = archiv.webarchiv()
        aufnahme = await wa.feed_aufnahme(feed_url)
        if aufnahme is None:
            raise PodcastFehler("Das Archiv hat keine Aufnahme dieses Feeds", 404)
        with db_session() as conn:
            vorher = conn.execute("SELECT id FROM podcast_subscriptions WHERE feed_url = ?", (feed_url,)).fetchone()
        await self._archiv_einlesen(feed_url, wa.abrufadresse(aufnahme))
        with db_session() as conn:
            podcast_id = conn.execute("SELECT id FROM podcast_subscriptions WHERE feed_url = ?", (feed_url,)).fetchone()[0]
        return podcast_id, vorher is not None

    async def _archiv_einlesen(self, feed_url: str, archiv_feed: str) -> int:
        """Die Aufnahme des Feeds aus dem Archiv lesen, Angaben und Folgen wie beim Abonnieren eintragen (Titel und Datum
        aus dem Originalfeed, damit Reihenfolge und Nummern stimmen) und jeder Folge des Abos ihre Datei im Archiv
        zuordnen. Geschrieben wird erst, wenn das Archiv alles geliefert hat. Liefert die Zahl neuer Folgen."""
        wa = archiv.webarchiv()
        feed_data = self._feed_zerlegen(await wa.lesen(archiv_feed))
        if not feed_data:
            raise PodcastFehler("Die Aufnahme des Feeds im Archiv lässt sich nicht lesen", 502)
        folgen = feed_data.get("episodes", [])
        with db_session() as conn:
            bekannt = [z[0] for z in conn.execute("""SELECT pe.audio_url FROM podcast_episodes pe
                JOIN podcast_subscriptions ps ON ps.id = pe.podcast_id WHERE ps.feed_url = ? AND pe.audio_url != ''""",
                                                  (feed_url,))]
        dateien = await wa.dateien([ep["audio_url"] for ep in folgen] + bekannt)
        groessen = {_ohne_schema(ep["guid"]): ep.get("groesse", 0) for ep in folgen}

        neu = 0
        with db_session() as conn:
            c = conn.cursor()
            c.execute('''INSERT INTO podcast_subscriptions
                (feed_url, title, author, description, image_url, last_updated, created_at, archiv_feed)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(feed_url) DO UPDATE SET
                    title = excluded.title, author = excluded.author, description = excluded.description,
                    image_url = excluded.image_url, last_updated = excluded.last_updated, archiv_feed = excluded.archiv_feed''',
                (feed_url, feed_data["title"], feed_data["author"], (feed_data["description"] or "")[:1000],
                 feed_data["image_url"], datetime.now().isoformat(), datetime.now().isoformat(), archiv_feed))
            podcast_id = c.execute("SELECT id FROM podcast_subscriptions WHERE feed_url = ?", (feed_url,)).fetchone()[0]
            if feed_data.get("categories"):
                c.execute("UPDATE podcast_subscriptions SET categories = ? WHERE id = ?",
                          (",".join(feed_data["categories"]), podcast_id))
            for ep in folgen:
                neu += self._folge_einfuegen(c, podcast_id, ep)
            for f in c.execute("SELECT id, guid, audio_url, is_downloaded, local_path FROM podcast_episodes WHERE podcast_id = ?",
                               (podcast_id,)).fetchall():
                aufnahme = dateien.get(archiv.schluessel(f["audio_url"] or ""))
                archivfolgen.eintragen(conn, f["id"], wa.abrufadresse(aufnahme) if aufnahme else "",
                                       groessen.get(_ohne_schema(f["guid"]), 0), bool(f["is_downloaded"] and f["local_path"]))

        if feed_data.get("image_url"):
            await self.download_image(feed_data["image_url"], podcast_id)   # über das Archiv (_bildquelle)
        return neu

    async def archiv_sichern(self, podcast_id: int, an: bool, pause_s: Optional[int] = None) -> bool:
        """Schalter eines Abos: alle Folgen schonend in die Ablage sichern, eine nach der anderen (RAD-175, für gewöhnliche
        Abos RAD-194; deren Folgen bekommen dabei ihre Zeile). `pause_s`: eigene Pause nach jeder Folge (None: bleibt).
        False, wenn es das Abo nicht gibt oder es eine eigene Sammlung ist (sie hat keine Quelle)."""
        with db_session() as conn:
            abo = conn.execute("SELECT feed_url, archiv_feed FROM podcast_subscriptions WHERE id = ?", (podcast_id,)).fetchone()
            if abo is None or ist_sammlung(abo["feed_url"]):
                return False
            conn.execute("UPDATE podcast_subscriptions SET archiv_sichern = ?, sichern_pause_s = COALESCE(?, sichern_pause_s) "
                         "WHERE id = ?", (1 if an else 0, pause_s, podcast_id))
            if an and not abo["archiv_feed"]:
                archivfolgen.feedfolgen_eintragen(conn, podcast_id)
            return True

    async def update_subscription_categories(self, podcast_id: int, categories: str) -> bool:
        with db_session() as conn:
            c = conn.cursor()
            c.execute("UPDATE podcast_subscriptions SET categories = ? WHERE id = ?",
                      (categories, podcast_id))
            return c.rowcount > 0

    async def anheften(self, podcast_id: int, an: bool) -> bool:
        """Abo oben anheften (angeheftete stehen vor den übrigen, untereinander in ihrer Reihenfolge)."""
        with db_session() as conn:
            c = conn.execute("UPDATE podcast_subscriptions SET angeheftet = ? WHERE id = ?", (1 if an else 0, podcast_id))
            return c.rowcount > 0

    async def art_setzen(self, podcast_id: int, art: str, gattung: str = "hoerspiel") -> bool:
        """Art des Abos (RAD-181): Podcast oder Hörspiel, bestimmt den Menüpunkt; die Gattung (Hörspiel oder Hörbuch) gilt
        unter Hörspiele, ein Podcast trägt die Vorgabe. False ohne Abo."""
        if art not in ABOARTEN:
            raise PodcastFehler(f"Unbekannte Art: {art}", 422)
        if gattung not in GATTUNGEN:
            raise PodcastFehler(f"Unbekannte Gattung: {gattung}", 422)
        gattung = gattung if art == "hoerspiel" else GATTUNGEN[0]
        with db_session() as conn:
            return conn.execute("UPDATE podcast_subscriptions SET art = ?, gattung = ? WHERE id = ?",
                                (art, gattung, podcast_id)).rowcount > 0

    async def sortierung_setzen(self, podcast_id: int, sortierung: str) -> bool:
        """Sortierung der Folgen dieses Abos merken (neu, alt, titel, laenge; leer: die der Ansicht)."""
        with db_session() as conn:
            c = conn.execute("UPDATE podcast_subscriptions SET sortierung = ? WHERE id = ?", (sortierung, podcast_id))
            return c.rowcount > 0

    async def set_auto_download(self, podcast_id: int, enabled: bool) -> bool:
        with db_session() as conn:
            c = conn.cursor()
            c.execute("UPDATE podcast_subscriptions SET auto_download = ? WHERE id = ?",
                      (1 if enabled else 0, podcast_id))
            return c.rowcount > 0

    # =========================================================================
    # Episoden
    # =========================================================================

    async def get_episodes(self, podcast_id: int, limit: int = 50, offset: int = 0,
                           filter_status: str = "all", sort_by: str = "published_at",
                           sort_order: str = "desc") -> dict:
        """Episoden eines Abos mit Filter und Sortierung (wie über alle Abos, ohne die Angaben des Abos je Folge)"""
        seite = await self.get_all_episodes(limit=limit, offset=offset, filter_status=filter_status, sort_by=sort_by,
                                            sort_order=sort_order, podcast_ids=[podcast_id])
        for folge in seite["episodes"]:
            folge.pop("podcast_title", None)
            folge.pop("podcast_image_url", None)
        return seite

    async def get_all_episodes(self, limit: int = 50, offset: int = 0,
                               filter_status: str = "all", sort_by: str = "published_at",
                               sort_order: str = "desc", podcast_ids: Optional[List[int]] = None,
                               suchtext: Optional[str] = None, art: Optional[str] = None) -> dict:
        """Episoden über alle Abos, mit optionalem Podcast-Filter, Art der Abos (RAD-181) und Suchtext (Titel,
        Beschreibung, Transkript)"""
        if sort_by not in FOLGENSORTIERUNG:
            sort_by = "published_at"
        if sort_order not in ("asc", "desc"):
            sort_order = "desc"

        where_clauses = []
        params = []

        if podcast_ids:
            placeholders = ",".join("?" * len(podcast_ids))
            where_clauses.append(f"pe.podcast_id IN ({placeholders})")
            params.extend(podcast_ids)

        if art:
            where_clauses.append("ps.art = ?")
            params.append(art)

        if suchtext and len(suchtext.strip()) >= 2:
            where_clauses.append("(pe.title LIKE ? OR pe.description LIKE ? OR pe.transcript LIKE ?)")
            params.extend([f"%{suchtext.strip()}%"] * 3)

        if filter_status in FOLGENFILTER:
            where_clauses.append(FOLGENFILTER[filter_status])

        where = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""

        with db_session() as conn:
            c = conn.cursor()
            c.execute(f'''SELECT pe.*, ps.title as podcast_title, ps.image_url as podcast_image_url, {FOLGEN_SPALTEN}
                FROM podcast_episodes pe
                JOIN podcast_subscriptions ps ON pe.podcast_id = ps.id
                {where} ORDER BY pe.{sort_by} {sort_order} LIMIT ? OFFSET ?''',
                params + [limit, offset])
            episodes = [dict(row) for row in c.fetchall()]

            c.execute(f'''SELECT COUNT(*) FROM podcast_episodes pe
                {("JOIN podcast_subscriptions ps ON pe.podcast_id = ps.id " + where) if where else ""}''',
                params)
            total = c.fetchone()[0]

        return {"episodes": episodes, "total": total}

    async def search_episodes(self, query: str, limit: int = 50, offset: int = 0,
                               search_in: str = "all") -> dict:
        """Volltextsuche über Episoden (Titel, Beschreibung, Transkript).
        search_in: 'all' | 'title' | 'description' | 'transcript'
        Gibt Ergebnisse mit Kontext-Snippets zurück.
        """
        if not query or len(query) < 2:
            return {"episodes": [], "total": 0}

        like_pattern = f"%{query}%"

        # Suchfelder je nach Scope
        fields = []
        if search_in in ("all", "title"):
            fields.append("pe.title LIKE ?")
        if search_in in ("all", "description"):
            fields.append("pe.description LIKE ?")
        if search_in in ("all", "transcript"):
            fields.append("pe.transcript LIKE ?")

        if not fields:
            fields = ["pe.title LIKE ?"]

        where_clause = " OR ".join(fields)
        params = [like_pattern] * len(fields)

        with db_session() as conn:
            c = conn.cursor()

            c.execute(f'''SELECT pe.*, ps.title as podcast_title, ps.image_url as podcast_image_url, {FOLGEN_SPALTEN}
                FROM podcast_episodes pe
                JOIN podcast_subscriptions ps ON pe.podcast_id = ps.id
                WHERE ({where_clause})
                ORDER BY pe.published_at DESC
                LIMIT ? OFFSET ?''',
                params + [limit, offset])
            episodes = [dict(row) for row in c.fetchall()]

            c.execute(f'''SELECT COUNT(*) FROM podcast_episodes pe
                JOIN podcast_subscriptions ps ON pe.podcast_id = ps.id
                WHERE ({where_clause})''', params)
            total = c.fetchone()[0]

        # Kontext-Snippets extrahieren
        for ep in episodes:
            ep["match_context"] = self._extract_match_context(ep, query)

        return {"episodes": episodes, "total": total}

    def _extract_match_context(self, episode: dict, query: str) -> dict:
        """Extrahiert Treffer-Kontext aus Titel, Beschreibung, Transkript."""
        context = {"title": False, "description": None, "transcript": None}
        q_lower = query.lower()

        if q_lower in (episode.get("title") or "").lower():
            context["title"] = True

        desc = episode.get("description") or ""
        if q_lower in desc.lower():
            # HTML-Tags entfernen für Snippet
            import re
            clean = re.sub(r'<[^>]+>', ' ', desc)
            clean = re.sub(r'\s+', ' ', clean).strip()
            idx = clean.lower().find(q_lower)
            if idx >= 0:
                start = max(0, idx - 80)
                end = min(len(clean), idx + len(query) + 80)
                snippet = clean[start:end]
                if start > 0:
                    snippet = "..." + snippet
                if end < len(clean):
                    snippet = snippet + "..."
                context["description"] = snippet

        transcript = episode.get("transcript") or ""
        if q_lower in transcript.lower():
            idx = transcript.lower().find(q_lower)
            if idx >= 0:
                start = max(0, idx - 80)
                end = min(len(transcript), idx + len(query) + 80)
                snippet = transcript[start:end]
                if start > 0:
                    snippet = "..." + snippet
                if end < len(transcript):
                    snippet = snippet + "..."
                context["transcript"] = snippet

        return context

    async def search_subscriptions(self, query: str) -> list:
        """Sucht in lokalen Podcast-Abos (Titel, Autor)."""
        if not query or len(query) < 2:
            return []
        like_pattern = f"%{query}%"
        with db_session() as conn:
            c = conn.cursor()
            c.execute('''SELECT * FROM podcast_subscriptions
                WHERE title LIKE ? OR author LIKE ?
                ORDER BY title''',
                (like_pattern, like_pattern))
            return [dict(row) for row in c.fetchall()]

    async def get_episode(self, episode_id: int) -> Optional[dict]:
        """Eine Folge mit Abo; bei einem Archiv-Abo dazu archiv_feed, archiv_adresse, archiv_stand und archiv_fehler (RAD-175)."""
        with db_session() as conn:
            c = conn.cursor()
            c.execute(f'''SELECT pe.*, ps.title as podcast_title, ps.image_url as podcast_image_url, {FOLGEN_SPALTEN},
                ps.archiv_feed, af.adresse AS archiv_adresse, af.stand AS archiv_stand, af.fehler AS archiv_fehler
                FROM podcast_episodes pe
                JOIN podcast_subscriptions ps ON pe.podcast_id = ps.id
                LEFT JOIN archiv_folgen af ON af.folge_id = pe.id
                WHERE pe.id = ?''', (episode_id,))
            row = c.fetchone()
            return dict(row) if row else None

    async def update_episode_position(self, episode_id: int, position: int) -> bool:
        with db_session() as conn:
            c = conn.cursor()
            c.execute("UPDATE podcast_episodes SET resume_position = ? WHERE id = ?",
                     (position, episode_id))
            return c.rowcount > 0

    async def mark_played(self, episode_id: int) -> bool:
        with db_session() as conn:
            c = conn.cursor()
            # gehört ist ein Merkzeichen, die Stelle bleibt: man hört dort weiter (RAD-162)
            c.execute("UPDATE podcast_episodes SET is_played = 1 WHERE id = ?", (episode_id,))
            return c.rowcount > 0

    async def mark_unplayed(self, episode_id: int) -> bool:
        with db_session() as conn:
            c = conn.cursor()
            c.execute("UPDATE podcast_episodes SET is_played = 0 WHERE id = ?",
                      (episode_id,))
            return c.rowcount > 0

    async def mark_all_played(self, podcast_id: int) -> int:
        with db_session() as conn:
            c = conn.cursor()
            c.execute("UPDATE podcast_episodes SET is_played = 1 WHERE podcast_id = ?", (podcast_id,))   # Stellen bleiben (RAD-162)
            return c.rowcount

    # =========================================================================
    # Bild-Download
    # =========================================================================

    async def download_image(self, url: str, podcast_id: int, episode_id: int = None) -> Optional[str]:
        """Bild herunterladen und lokal speichern; war es gerade nicht zu holen, erst nach einer Weile wieder"""
        if not url:
            return None
        quelle = self._bildquelle(podcast_id, url)     # die Merkfrist gilt ihr: als Archiv-Abo kommt dasselbe Bild woanders her
        if time.monotonic() - self._bild_fehlt.get(quelle, -math.inf) < BILD_WIEDER_S:
            return None

        image_dir = _bilder_dir(podcast_id)
        image_dir.mkdir(parents=True, exist_ok=True)

        filename = "cover.jpg" if not episode_id else f"ep_{episode_id}.jpg"
        target = image_dir / filename

        try:
            client = await self._get_client()
            resp = await client.get(quelle)
            if resp.status_code != 200:
                self._bild_fehlt[quelle] = time.monotonic()
                return None
            self._bild_fehlt.pop(quelle, None)

            # Dateiendung aus Content-Type ableiten
            content_type = resp.headers.get("content-type", "")
            if "png" in content_type:
                target = target.with_suffix(".png")
            elif "webp" in content_type:
                target = target.with_suffix(".webp")

            target.write_bytes(resp.content)
            local_path = str(target)

            # DB aktualisieren
            with db_session() as conn:
                c = conn.cursor()
                if episode_id:
                    c.execute("UPDATE podcast_episodes SET local_image_path = ? WHERE id = ?",
                              (local_path, episode_id))
                else:
                    c.execute("UPDATE podcast_subscriptions SET local_image_path = ? WHERE id = ?",
                              (local_path, podcast_id))

            return local_path
        except Exception as e:
            self._bild_fehlt[quelle] = time.monotonic()
            logger.warning(f"Bild-Download fehlgeschlagen ({url}): {e}")
            return None

    @staticmethod
    def _bildquelle(podcast_id: int, url: str) -> str:
        """Woher ein Bild des Abos kommt: bei einem Archiv-Abo aus dem Archiv, zur Zeit der Aufnahme seines Feeds (das
        Archiv nimmt die nächste Aufnahme des Bildes); sonst von seiner Adresse (RAD-175)."""
        with db_session() as conn:
            zeile = conn.execute("SELECT archiv_feed FROM podcast_subscriptions WHERE id = ?", (podcast_id,)).fetchone()
        if zeile and zeile["archiv_feed"]:
            return archiv.webarchiv().nahe_adresse(url, zeile["archiv_feed"])
        return url

    def get_image_path(self, podcast_id: int, episode_id: int = None) -> Optional[Path]:
        """Lokalen Bild-Pfad ermitteln"""
        image_dir = _bilder_dir(podcast_id)

        if episode_id:
            # Episode-Bild suchen
            for ext in (".jpg", ".png", ".webp"):
                path = image_dir / f"ep_{episode_id}{ext}"
                if path.exists():
                    return path

        # Podcast-Cover als Fallback
        for ext in (".jpg", ".png", ".webp"):
            path = image_dir / f"cover{ext}"
            if path.exists():
                return path

        return None

    # =========================================================================
    # Episode-Download
    # =========================================================================

    async def download_episode(self, episode_id: int) -> dict:
        """Episode herunterladen: in den Arbeitsordner laden, in der Ablage unter Podcasts/<Abo>/ ablegen,
        lokal löschen. local_path ist der Pfad in der Ablage."""
        if episode_id in self._downloading:
            return {"success": False, "error": "Download läuft bereits"}

        episode = await self.get_episode(episode_id)
        if not episode:
            return {"success": False, "error": "Episode nicht gefunden"}

        try:
            if episode.get("is_downloaded") and episode.get("local_path"):
                if await ablage().eintrag(episode["local_path"]) is not None:
                    return {"success": True, "already_downloaded": True, "path": episode["local_path"]}
        except AblageFehler as e:
            return {"success": False, "error": str(e)}

        try:
            audio_url = self.tonquelle(episode)
        except PodcastFehler as f:
            return {"success": False, "error": str(f), "status": f.status}
        ext = tondatei.endung(episode.get("audio_url") or audio_url)
        # das Archiv liefert manche Dateien aus langsamem Speicher und schweigt dann lange (RAD-175)
        frist = httpx.Timeout(30.0, read=einstellungen_stand().archiv_lesefrist_s) if episode.get("archiv_feed") else 30.0

        arbeit = get_arbeit_dir("downloads")
        target = arbeit / f"{episode_id}{ext}"

        # Speicherplatz für den Zwischenstand prüfen
        total, used, free = shutil.disk_usage(arbeit)
        if free < 100 * 1024 * 1024:  # 100 MB Minimum
            return {"success": False, "error": "Nicht genug Speicherplatz"}

        self._downloading.add(episode_id)
        try:
            client = await self._get_client()
            async with client.stream("GET", audio_url, timeout=frist) as resp:
                if resp.status_code != 200:
                    return {"success": False, "error": f"HTTP {resp.status_code}"}

                file_size = 0
                with open(target, "wb") as f:
                    async for chunk in resp.aiter_bytes(chunk_size=65536):
                        f.write(chunk)
                        file_size += len(chunk)

            try:
                ton = await asyncio.to_thread(tondatei.aufbereiten, target, ext)
            except tondatei.Untauglich as f:
                return {"success": False, "error": str(f), "status": 422}
            try:
                ziel, groesse = await self.folge_ablegen(episode, ton.datei, ton.endung)
            finally:
                ton.datei.unlink(missing_ok=True)
            return {"success": True, "path": ziel, "size": groesse}

        except Exception as e:
            return {"success": False, "error": str(e)}
        finally:
            target.unlink(missing_ok=True)
            self._downloading.discard(episode_id)

    def tonquelle(self, episode: dict) -> str:
        """Die eine Wahrheit, woher der Ton einer Folge kommt (RAD-175): bei einem Archiv-Abo ihre Adresse im Archiv,
        sonst ihre Adresse im Feed. Wiedergabe, Datei, Ausschnitt, Herunterladen und Sichern fragen nur hier.
        `episode` wie von get_episode. PodcastFehler 404, wenn es keine Quelle gibt."""
        if episode.get("archiv_feed"):
            if not episode.get("archiv_adresse"):
                raise PodcastFehler(archivfolgen.NICHT_IM_ARCHIV, 404)
            return episode["archiv_adresse"]
        if not episode.get("audio_url"):
            raise PodcastFehler("Keine Audio-URL vorhanden", 404)
        return episode["audio_url"]

    async def folge_ablegen(self, episode: dict, datei: Path, endung: str) -> tuple[str, int]:
        """Datei einer Folge in der Ablage ablegen (Podcasts/<Abo>/<Datum> <Titel><endung>) und die Folge als
        gespeichert merken; eine Stelle für Herunterladen, Sichern aus dem Archiv und Übernehmen einer Datei.
        Liefert Pfad in der Ablage und Größe."""
        ziel = await ablage().freier_pfad(orte.folge(
            episode.get("podcast_title") or "", episode.get("title") or "",
            episode.get("published_at"), endung))
        eintrag = await ablage().ablegen(ziel, datei)
        with db_session() as conn:
            conn.execute("UPDATE podcast_episodes SET is_downloaded = 1, local_path = ?, file_size = ? WHERE id = ?",
                         (ziel, eintrag.groesse, episode["id"]))
            archivfolgen.gesichert(conn, episode["id"])
        return ziel, eintrag.groesse

    async def datei_uebernehmen(self, episode_id: int, datei: Path, name: str = "") -> tuple[str, int]:
        """Eine vorhandene Datei als gespeicherte Folge übernehmen (RAD-175), etwa eine, die das Archiv nicht hat. Die
        Endung kommt aus `name`, sonst aus der Adresse der Folge; Dateikopf und, wo bekannt, Größe müssen passen.
        PodcastFehler 404 (keine Folge), 409 (schon gespeichert), 422 (Datei passt nicht)."""
        episode = await self.get_episode(episode_id)
        if not episode:
            raise PodcastFehler("Folge nicht gefunden", 404)
        if episode.get("is_downloaded") and episode.get("local_path"):
            raise PodcastFehler("Die Folge ist schon gespeichert; erst die gespeicherte löschen", 409)
        endung = tondatei.endung(name, tondatei.endung(episode.get("audio_url") or ""))
        try:
            ton = await asyncio.to_thread(tondatei.aufbereiten, datei, endung, archivfolgen.erwartete_groesse(episode_id))
        except tondatei.Untauglich as f:
            raise PodcastFehler(str(f), 422) from f
        try:
            return await self.folge_ablegen(episode, ton.datei, ton.endung)
        finally:
            if ton.datei != datei:
                ton.datei.unlink(missing_ok=True)

    async def download_episodes_batch(self, episode_ids: List[int]) -> dict:
        """Mehrere Episoden herunterladen"""
        results = {"total": len(episode_ids), "success": 0, "failed": 0, "skipped": 0}

        for eid in episode_ids:
            result = await self.download_episode(eid)
            if result.get("success"):
                if result.get("already_downloaded"):
                    results["skipped"] += 1
                else:
                    results["success"] += 1
            else:
                results["failed"] += 1

        return results

    async def delete_episode_download(self, episode_id: int) -> bool:
        """Lokale Episode-Datei löschen"""
        episode = await self.get_episode(episode_id)
        if not episode:
            return False

        if episode.get("local_path"):
            await ablage().loeschen(episode["local_path"])  # Papierkorb der Ablage

        with db_session() as conn:
            c = conn.cursor()
            c.execute('''UPDATE podcast_episodes
                SET is_downloaded = 0, local_path = NULL, file_size = 0, fassung = ''
                WHERE id = ?''', (episode_id,))
            c.execute("DELETE FROM podcast_fassungen WHERE folge_id = ?", (episode_id,))   # ihre Dateien gehen mit
            archivfolgen.freigegeben(conn, episode_id)
            # Auch aus podcast_saved_episodes entfernen
            c.execute("DELETE FROM podcast_saved_episodes WHERE episode_id = ?", (episode_id,))

        return True

    def get_episode_audio_path(self, episode_id: int, fassung: str = "") -> Optional[str]:
        """Pfad der heruntergeladenen Episode in der Ablage (None, wenn nicht heruntergeladen); mit `fassung` der ihrer
        vertonten Fassung in dieser Sprache (RAD-26)"""
        with db_session() as conn:
            c = conn.cursor()
            if fassung:
                c.execute("SELECT pfad FROM podcast_fassungen WHERE folge_id = ? AND sprache = ?", (episode_id, fassung))
                row = c.fetchone()
                return row[0] if row else None
            c.execute("SELECT local_path FROM podcast_episodes WHERE id = ? AND is_downloaded = 1",
                      (episode_id,))
            row = c.fetchone()
            return row[0] if row and row[0] else None

    async def _auto_download_new(self, podcast_id: int, nach_id: int):
        """Die eben neu eingetragenen Folgen (ID über `nach_id`) laden, die noch nicht gespeichert und ungehört sind. Nur
        diese: früher lud es jede ungespeicherte Folge des Abos, bei einem großen Portal zehntausende am Stück (RAD-194)."""
        with db_session() as conn:
            c = conn.cursor()
            c.execute('''SELECT id FROM podcast_episodes
                WHERE podcast_id = ? AND id > ? AND is_downloaded = 0 AND is_played = 0
                ORDER BY published_at DESC''', (podcast_id, nach_id))
            episode_ids = [row[0] for row in c.fetchall()]

        if episode_ids:
            await self.download_episodes_batch(episode_ids)

    async def delete_played_downloads(self, podcast_id: int = None) -> int:
        """Gehörte Downloads löschen (Speicher freigeben)"""
        where = "WHERE is_downloaded = 1 AND is_played = 1"
        params = []
        if podcast_id:
            where += " AND podcast_id = ?"
            params.append(podcast_id)

        with db_session() as conn:
            rows = conn.execute(f"SELECT id, local_path FROM podcast_episodes {where}", params).fetchall()

        deleted = 0
        for row in rows:
            if row[1] and await ablage().loeschen(row[1]):  # Papierkorb der Ablage
                deleted += 1
            with db_session() as conn:
                conn.execute('''UPDATE podcast_episodes
                    SET is_downloaded = 0, local_path = NULL, file_size = 0, fassung = ''
                    WHERE id = ?''', (row[0],))
                conn.execute("DELETE FROM podcast_fassungen WHERE folge_id = ?", (row[0],))
                archivfolgen.freigegeben(conn, row[0])

        return deleted

    # =========================================================================
    # Transkription
    # =========================================================================

    async def abrufen(self, adresse: str) -> tuple[str, str]:
        """Inhalt und Typ einer Adresse des Feeds (etwa eines Transkripts)."""
        antwort = await (await self._get_client()).get(adresse)
        antwort.raise_for_status()
        return antwort.text, antwort.headers.get("content-type", "")

    # =========================================================================
    # Statistiken
    # =========================================================================

    async def get_stats(self) -> dict:
        """Umfassende Podcast-Statistiken; der Platz ist der der Kellerwolke, in der die Folgen liegen"""
        platz = await ablage().platz()

        with db_session() as conn:
            c = conn.cursor()

            c.execute("SELECT COUNT(*) FROM podcast_subscriptions")
            sub_count = c.fetchone()[0]

            c.execute("SELECT COUNT(*) FROM podcast_episodes")
            ep_count = c.fetchone()[0]

            c.execute("SELECT COUNT(*) FROM podcast_episodes WHERE is_downloaded = 1")
            dl_count = c.fetchone()[0]

            c.execute("SELECT COUNT(*) FROM podcast_episodes WHERE is_played = 0")
            unplayed_count = c.fetchone()[0]

            c.execute("SELECT COALESCE(SUM(file_size), 0) FROM podcast_episodes WHERE is_downloaded = 1")
            dl_size = c.fetchone()[0]

            c.execute("SELECT COUNT(*) FROM podcast_episodes WHERE datetime(published_at) >= datetime('now', 'localtime', '-1 day')")
            today_count = c.fetchone()[0]

            c.execute("SELECT COUNT(*) FROM podcast_episodes WHERE datetime(published_at) >= datetime('now', 'localtime', '-1 day') AND is_played = 0")
            today_unplayed = c.fetchone()[0]

            c.execute("SELECT COUNT(*) FROM podcast_episodes WHERE datetime(published_at) >= datetime('now', 'localtime', '-7 days')")
            week_count = c.fetchone()[0]

            c.execute("SELECT COUNT(*) FROM podcast_episodes WHERE datetime(published_at) >= datetime('now', 'localtime', '-7 days') AND is_played = 0")
            week_unplayed = c.fetchone()[0]

        return {
            "subscriptions": sub_count,
            "episodes": ep_count,
            "downloaded": dl_count,
            "unplayed": unplayed_count,
            "today": today_count,
            "today_unplayed": today_unplayed,
            "week": week_count,
            "week_unplayed": week_unplayed,
            "download_size_mb": round(dl_size / (1024 * 1024), 1) if dl_size else 0,
            "frei_bytes": platz.frei,
            "gesamt_bytes": platz.gesamt,
        }

    async def get_storage_stats(self) -> dict:
        """Speicher-Statistiken (Kompatibilität)"""
        stats = await self.get_stats()
        return {
            "frei_bytes": stats["frei_bytes"],
            "saved_episodes": stats["downloaded"],
            "saved_size_mb": stats["download_size_mb"],
        }

    # =========================================================================
    # Feed-Parser
    # =========================================================================

    async def _parse_feed(self, feed_url: str, bekannt: frozenset[str] = frozenset()) -> Optional[dict]:
        """RSS-Feed laden und parsen mit iTunes-Namespace-Support; Adressen einer Seitenquelle (die ganze Reihe steht auf
        der Seite des Anbieters, nicht im Feed) liest diese Quelle (RAD-176)."""
        try:
            client = await self._get_client()
            quelle = seitenquellen.quelle_fuer(feed_url)
            if quelle is not None:
                return await quelle.lesen(client, feed_url, self._feed_zerlegen, bekannt,
                                          einstellungen_stand().seitenquelle_seiten_je_abruf)
            resp = await client.get(feed_url, headers={"User-Agent": "RadioHub/0.2"})

            if resp.status_code != 200:
                return None
            return self._feed_zerlegen(resp.content)
        except Exception as e:
            logger.warning(f"Feed parse error: {e}")
            return None

    def _feed_zerlegen(self, inhalt: bytes) -> Optional[dict]:
        """Inhalt eines RSS-Feeds in Angaben des Podcasts und Folgen (auch für die Aufnahme im Archiv, RAD-175)"""
        try:
            root = ET.fromstring(inhalt)
            channel = root.find("channel")
            if channel is None:
                return None

            itunes_ns = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
            podcast_ns = "{https://podcastindex.org/namespace/1.0}"

            # Podcast-Info
            title = self._get_text(channel, "title")
            author = self._get_text(channel, "itunes:author") or self._get_text(channel, "author")
            description = self._get_text(channel, "description")

            # Bild
            image_url = ""
            itunes_image = channel.find(f"{itunes_ns}image")
            if itunes_image is not None:
                image_url = itunes_image.get("href", "")
            if not image_url:
                image_el = channel.find("image/url")
                if image_el is not None:
                    image_url = image_el.text or ""

            # Kategorien (dedupliziert, Reihenfolge erhalten)
            categories_seen = set()
            categories = []
            for cat in channel.findall(f"{itunes_ns}category"):
                cat_text = cat.get("text", "")
                if cat_text and cat_text not in categories_seen:
                    categories.append(cat_text)
                    categories_seen.add(cat_text)
                # Subkategorien
                for subcat in cat.findall(f"{itunes_ns}category"):
                    sub_text = subcat.get("text", "")
                    if sub_text and sub_text not in categories_seen:
                        categories.append(sub_text)
                        categories_seen.add(sub_text)

            # Episoden
            episodes = []
            for item in channel.findall("item"):
                enclosure = item.find("enclosure")
                if enclosure is None:
                    continue

                audio_url = enclosure.get("url", "")
                if not audio_url:
                    continue
                # Größe der Datei laut Feed (0: unbekannt); prüft Dateien aus dem Archiv (RAD-175)
                try:
                    groesse = max(0, int(enclosure.get("length") or 0))
                except ValueError:
                    groesse = 0

                guid = self._get_text(item, "guid") or audio_url
                ep_title = self._get_text(item, "title")
                ep_desc = self._get_text(item, "description") or self._get_text(item, "itunes:summary")
                pub_date = self._parse_pub_date(self._get_text(item, "pubDate"))

                # Episode-Bild
                ep_image = ""
                ep_itunes_image = item.find(f"{itunes_ns}image")
                if ep_itunes_image is not None:
                    ep_image = ep_itunes_image.get("href", "")

                # Duration
                duration = 0
                dur_text = self._get_text(item, "itunes:duration")
                if dur_text:
                    duration = self._parse_duration(dur_text)

                # Transkript-URL (podcast:transcript oder podlove:transcript)
                transcript_url = ""
                for transcript_tag in item.findall(f"{podcast_ns}transcript"):
                    url = transcript_tag.get("url", "")
                    mime = transcript_tag.get("type", "")
                    # Bevorzuge text/plain, text/html, application/srt, text/vtt
                    if url and mime in ("text/plain", "text/html", "text/vtt",
                                        "application/srt", "application/x-subrip"):
                        transcript_url = url
                        break
                    elif url and not transcript_url:
                        transcript_url = url

                # Kapitel (podcast:chapters, JSON): Quelle der Werbestellen (RAD-32)
                chapters_url = ""
                kapitel = item.find(f"{podcast_ns}chapters")
                if kapitel is not None:
                    chapters_url = kapitel.get("url", "")

                episodes.append({
                    "chapters_url": chapters_url,
                    "guid": guid,
                    "title": ep_title,
                    "description": ep_desc,
                    "audio_url": audio_url,
                    "duration": duration,
                    "published_at": pub_date,
                    "image_url": ep_image,
                    "transcript_url": transcript_url,
                    "groesse": groesse,
                })

            return {
                "title": title,
                "author": author,
                "description": description,
                "image_url": image_url,
                "categories": categories,
                "episodes": episodes,
            }

        except Exception as e:
            logger.warning(f"Feed parse error: {e}")
            return None

    def _get_text(self, element, tag: str) -> str:
        """Text aus XML-Element holen"""
        if ":" in tag:
            ns, local = tag.split(":")
            namespaces = {
                "itunes": "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
            }
            tag = namespaces.get(ns, "") + local

        el = element.find(tag)
        return el.text.strip() if el is not None and el.text else ""

    def _parse_duration(self, duration_str: str) -> int:
        """Duration-String zu Sekunden"""
        try:
            parts = duration_str.split(":")
            if len(parts) == 3:
                return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
            elif len(parts) == 2:
                return int(parts[0]) * 60 + int(parts[1])
            else:
                return int(parts[0])
        except:
            return 0

    def _parse_pub_date(self, date_str: str) -> str:
        """RFC 2822 pubDate nach ISO 8601 in Ortszeit konvertieren, für Sortierung und Anzeige."""
        if not date_str:
            return ""
        try:
            dt = parsedate_to_datetime(date_str)
            if dt.tzinfo is not None:            # Ortszeit, wie sie gezeigt und für "neu in 24 Stunden" gezählt wird
                dt = dt.astimezone()
            return dt.strftime("%Y-%m-%dT%H:%M:%S")
        except Exception:
            # Fallback: Original-String zurückgeben
            return date_str


# Singleton
podcast_service = PodcastService()
