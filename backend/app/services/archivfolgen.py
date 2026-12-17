"""Stand des schonenden Sicherns je Folge (RAD-175), Tabelle archiv_folgen: wo die Datei liegt, wie groß sie ist und wie
weit das Sichern ist. Eine Zeile je Folge eines Archiv-Abos (Adresse im Webarchiv) und je Folge eines gewöhnlichen Abos,
für das Sichern eingeschaltet wurde (Adresse aus dem Feed, RAD-194); Folgen ohne Zeile ändern die Funktionen hier nicht.

Stände: offen (im Archiv, noch nicht gesichert), gesichert (liegt in der Ablage, wie `is_downloaded`), spaeter (ein
Versuch ist vorübergehend gescheitert, der nächste kommt zu `naechster_versuch`), verloren (nicht im Archiv, oder die
Datei dort taugt nicht; `fehler` sagt, was). Zeiten stehen als ISO-Text in UTC, so vergleicht SQLite sie als Text.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel

from ..database import db_session

Stand = Literal["offen", "gesichert", "spaeter", "verloren"]
NICHT_IM_ARCHIV = "Folge ist nicht im Archiv"


class Zahlen(BaseModel):
    """Stand der Folgen eines Archiv-Abos."""

    gesamt: int = 0
    im_archiv: int = 0
    gesichert: int = 0
    offen: int = 0
    spaeter: int = 0
    verloren: int = 0
    #: frühester nächster Versuch einer Folge, die später drankommt (ISO, UTC); None: keine wartet
    naechster_versuch: str | None = None


class Faellig(BaseModel):
    folge_id: int
    titel: str


def zeit(wert: datetime) -> str:
    return wert.astimezone(timezone.utc).isoformat(timespec="seconds")


def jetzt() -> datetime:
    return datetime.now(timezone.utc)


def neuer_stand(alt: Stand | None, adresse: str, gespeichert: bool) -> Stand:
    """Stand nach einem Abgleich mit dem Archiv: gespeichert heißt gesichert, ohne Adresse verloren; eine Folge, die
    schon wartet, behält ihren Stand (und damit ihre Wartezeit), alle übrigen sind offen."""
    if gespeichert:
        return "gesichert"
    if not adresse:
        return "verloren"
    return alt if alt in ("offen", "spaeter") else "offen"


def eintragen(conn: sqlite3.Connection, folge_id: int, adresse: str, groesse: int, gespeichert: bool) -> None:
    """Zeile einer Folge nach dem Abgleich mit dem Archiv anlegen oder auffrischen. Wer neu offen wird (auch eine
    früher verlorene), beginnt ohne Versuche."""
    alt = conn.execute("SELECT stand, groesse FROM archiv_folgen WHERE folge_id = ?", (folge_id,)).fetchone()
    stand = neuer_stand(alt["stand"] if alt else None, adresse, gespeichert)
    groesse = groesse or (alt["groesse"] if alt else 0)
    if alt and alt["stand"] == stand:
        conn.execute("UPDATE archiv_folgen SET adresse = ?, groesse = ? WHERE folge_id = ?", (adresse, groesse, folge_id))
        return
    conn.execute("""INSERT INTO archiv_folgen (folge_id, adresse, groesse, stand, fehler) VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(folge_id) DO UPDATE SET adresse = excluded.adresse, groesse = excluded.groesse,
                    stand = excluded.stand, versuche = 0, naechster_versuch = NULL, fehler = excluded.fehler""",
                 (folge_id, adresse, groesse, stand, NICHT_IM_ARCHIV if stand == "verloren" else ""))


def feedfolgen_eintragen(conn: sqlite3.Connection, podcast_id: int) -> int:
    """Folgen eines gewöhnlichen Abos, die noch keine Zeile haben, zum Sichern eintragen (RAD-194): Adresse aus dem Feed,
    Größe unbekannt. Gespeicherte gelten als gesichert, Folgen ohne Adresse als verloren. Liefert die Zahl neuer Zeilen."""
    return conn.execute("""INSERT OR IGNORE INTO archiv_folgen (folge_id, adresse, groesse, stand, fehler)
        SELECT id, COALESCE(audio_url, ''), 0,
               CASE WHEN is_downloaded = 1 AND local_path IS NOT NULL THEN 'gesichert'
                    WHEN COALESCE(audio_url, '') = '' THEN 'verloren' ELSE 'offen' END,
               CASE WHEN COALESCE(audio_url, '') = '' AND NOT (is_downloaded = 1 AND local_path IS NOT NULL)
                    THEN 'Die Folge hat keine Tonadresse' ELSE '' END
        FROM podcast_episodes WHERE podcast_id = ?""", (podcast_id,)).rowcount


def pause_nach(folge_id: int) -> int:
    """Eigene Pause des Abos einer Folge nach jeder gesicherten Folge in Sekunden (0: keine eigene)."""
    with db_session() as conn:
        zeile = conn.execute("""SELECT ps.sichern_pause_s FROM podcast_episodes pe
            JOIN podcast_subscriptions ps ON ps.id = pe.podcast_id WHERE pe.id = ?""", (folge_id,)).fetchone()
    return int(zeile["sichern_pause_s"]) if zeile else 0


def gesichert(conn: sqlite3.Connection, folge_id: int) -> None:
    """Die Folge liegt jetzt in der Ablage (Sichern, Herunterladen oder Übernehmen einer Datei)."""
    conn.execute("UPDATE archiv_folgen SET stand = 'gesichert', versuche = 0, naechster_versuch = NULL, fehler = '' "
                 "WHERE folge_id = ?", (folge_id,))


def freigegeben(conn: sqlite3.Connection, folge_id: int) -> None:
    """Die gespeicherte Datei der Folge ist gelöscht: wieder offen (oder verloren, wenn das Archiv sie nicht hat)."""
    conn.execute("""UPDATE archiv_folgen SET stand = CASE WHEN adresse = '' THEN 'verloren' ELSE 'offen' END, versuche = 0,
                    naechster_versuch = NULL, fehler = CASE WHEN adresse = '' THEN ? ELSE '' END
                    WHERE folge_id = ? AND stand = 'gesichert'""", (NICHT_IM_ARCHIV, folge_id))


def spaeter(folge_id: int, fehler: str, erste_s: float, hoechste_s: float, ab: datetime | None = None) -> datetime:
    """Vorübergehend gescheitert: ein Versuch mehr, der nächste nach `erste_s * 2^(versuche - 1)`, höchstens nach
    `hoechste_s`. Liefert den Zeitpunkt des nächsten Versuchs."""
    with db_session() as conn:
        zeile = conn.execute("SELECT versuche FROM archiv_folgen WHERE folge_id = ?", (folge_id,)).fetchone()
        versuche = (zeile["versuche"] if zeile else 0) + 1
        termin = (ab or jetzt()) + timedelta(seconds=min(hoechste_s, erste_s * 2 ** (versuche - 1)))
        conn.execute("UPDATE archiv_folgen SET stand = 'spaeter', versuche = ?, naechster_versuch = ?, fehler = ? "
                     "WHERE folge_id = ?", (versuche, zeit(termin), fehler, folge_id))
    return termin


def verloren(folge_id: int, fehler: str) -> None:
    """Die Datei im Archiv taugt nicht (fehlt dort, falsche Größe, falscher Inhalt); erst ein neuer Abgleich mit dem
    Archiv gibt ihr eine neue Chance."""
    with db_session() as conn:
        conn.execute("UPDATE archiv_folgen SET stand = 'verloren', naechster_versuch = NULL, fehler = ? WHERE folge_id = ?",
                     (fehler, folge_id))


def umlenken(folge_id: int, adresse: str) -> None:
    """Die Folge auf eine andere Aufnahme derselben Datei setzen (die bisherige lieferte nicht); sie kommt gleich wieder
    dran, die Zahl der Versuche bleibt."""
    with db_session() as conn:
        conn.execute("UPDATE archiv_folgen SET adresse = ?, stand = 'offen', naechster_versuch = NULL WHERE folge_id = ?",
                     (adresse, folge_id))


def versuche(folge_id: int) -> int:
    with db_session() as conn:
        zeile = conn.execute("SELECT versuche FROM archiv_folgen WHERE folge_id = ?", (folge_id,)).fetchone()
    return int(zeile["versuche"]) if zeile else 0


def erwartete_groesse(folge_id: int) -> int:
    """Größe der Datei laut Feed eines Archiv-Abos; 0: unbekannt (auch bei Folgen gewöhnlicher Abos)."""
    with db_session() as conn:
        zeile = conn.execute("SELECT groesse FROM archiv_folgen WHERE folge_id = ?", (folge_id,)).fetchone()
    return int(zeile["groesse"]) if zeile else 0


_ZU_SICHERN = """FROM archiv_folgen af JOIN podcast_episodes pe ON pe.id = af.folge_id
    JOIN podcast_subscriptions ps ON ps.id = pe.podcast_id
    WHERE ps.archiv_sichern = 1 AND af.adresse != '' AND pe.is_downloaded = 0
      AND af.stand IN ('offen', 'spaeter')"""


def faellig(ab: datetime | None = None) -> Faellig | None:
    """Die älteste Folge (nach Erscheinen) eines Abos mit eingeschaltetem Sichern, die jetzt drankommt."""
    with db_session() as conn:
        zeile = conn.execute(f"""SELECT pe.id, pe.title {_ZU_SICHERN}
            AND (af.naechster_versuch IS NULL OR af.naechster_versuch <= ?)
            ORDER BY pe.published_at, pe.id LIMIT 1""", (zeit(ab or jetzt()),)).fetchone()
    return Faellig(folge_id=zeile["id"], titel=zeile["title"] or "") if zeile else None


def naechster_termin() -> datetime | None:
    """Wann die nächste wartende Folge drankommt; None: keine wartet."""
    with db_session() as conn:
        zeile = conn.execute(f"SELECT MIN(af.naechster_versuch) AS termin {_ZU_SICHERN} AND af.stand = 'spaeter'").fetchone()
    return datetime.fromisoformat(zeile["termin"]) if zeile and zeile["termin"] else None


def zahlen(podcast_id: int) -> Zahlen:
    with db_session() as conn:
        z = conn.execute("""SELECT COUNT(*) AS gesamt, COALESCE(SUM(af.adresse != ''), 0) AS im_archiv,
            COALESCE(SUM(af.stand = 'gesichert'), 0) AS gesichert, COALESCE(SUM(af.stand = 'offen'), 0) AS offen,
            COALESCE(SUM(af.stand = 'spaeter'), 0) AS spaeter, COALESCE(SUM(af.stand = 'verloren'), 0) AS verloren,
            MIN(CASE WHEN af.stand = 'spaeter' THEN af.naechster_versuch END) AS naechster_versuch
            FROM podcast_episodes pe JOIN archiv_folgen af ON af.folge_id = pe.id WHERE pe.podcast_id = ?""",
                         (podcast_id,)).fetchone()
    return Zahlen(**dict(z))
