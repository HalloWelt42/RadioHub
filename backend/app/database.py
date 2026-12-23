"""Datenbank des RadioHub (`radiohub.db`): Sender, Favoriten, Filter und Sperren, Aufnahmen, Abos und Folgen, Wecker.

Das Schema kommt in Stufen über die Datenbank des Appkerns (`appkern.datenbank`, Baustein `radiohub`): `einrichten`
spielt beim Start nur die noch fehlenden Stufen ein und merkt sich den Stand in der Tabelle `appkern_schema`. Stufe 1
ist der Bestand bis Fassung 0.15.6, wie ihn der frühere Start mit `CREATE ... IF NOT EXISTS` und Nachträgen per `ALTER`
in `try/except` anlegte. Eine Datenbank aus dieser Zeit wird ohne Umbau übernommen: sie bekommt nur die Stufe gesetzt
(`bestand_uebernehmen`). Nur einem älteren Bestand, dem Spalten fehlen, die der frühere Start nachgetragen hätte, trägt
die Übernahme genau diese nach (`NACHTRAEGE`); nichts wird gelöscht. Jede weitere Änderung am Schema ist eine neue Stufe
am Ende von `STUFEN`, nie eine Änderung an einer alten.

Die Senderquelle (RAD-7) liest und schreibt über die Datenbank des Appkerns (`oeffnen`, `lesen`, `schreiben`): ein
Vorrat an Leseverbindungen neben einer schreibenden, alles in Fäden, die Ereignisschleife wartet nie auf die Platte.
Die übrigen Dienste lesen und schreiben bis zu ihrem Umbau über `get_db` und `db_session`.
"""
from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TypeVar

from appkern.datenbank import Datenbank

from .config import DB_PATH, DATA_DIR

log = logging.getLogger("radiohub.datenbank")

# === Konfiguration ===
DB_TIMEOUT = 30.0
BAUSTEIN = "radiohub"           # Name der Stufen in appkern_schema


def get_db() -> sqlite3.Connection:
    """Verbindung zur Datenbank mit den Einstellungen des RadioHub."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(
        str(DB_PATH),
        check_same_thread=False,
        timeout=DB_TIMEOUT
    )
    conn.row_factory = sqlite3.Row

    # Optimale SQLite-Einstellungen
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.execute("PRAGMA cache_size = -64000")  # 64MB Cache

    return conn


@contextmanager
def db_session():
    """Context Manager für DB-Sessions"""
    conn = get_db()
    try:
        yield conn
        conn.commit()
    except sqlite3.OperationalError as e:
        conn.rollback()
        if "locked" in str(e):
            log.warning("Datenbank gesperrt: %s", e)
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ----- Stufen ----------------------------------------------------------------------------------------------------------

# Stufe 1: der Bestand bis Fassung 0.15.6. Spalten stehen in der Reihenfolge, die der frühere Start ergab (Nachträge per
# ALTER hängten sich hinten an), damit ein frischer Bestand genauso aussieht wie ein übernommener.
STUFE_1 = """
CREATE TABLE IF NOT EXISTS stations (
    uuid TEXT PRIMARY KEY,
    name TEXT,
    url TEXT,
    url_resolved TEXT,
    favicon TEXT,
    country TEXT,
    countrycode TEXT,
    language TEXT,
    tags TEXT,
    codec TEXT,
    bitrate INTEGER,
    votes INTEGER,
    clickcount INTEGER,
    homepage TEXT,
    lastcheck TEXT,
    cached_at TEXT,
    last_seen TEXT
);
CREATE TABLE IF NOT EXISTS favorites (
    uuid TEXT PRIMARY KEY,
    name TEXT,
    url TEXT,
    url_resolved TEXT,
    favicon TEXT,
    country TEXT,
    countrycode TEXT,
    tags TEXT,
    bitrate INTEGER,
    added_at TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    station_uuid TEXT,
    station_name TEXT,
    stream_url TEXT,
    bitrate INTEGER,
    start_time TEXT,
    end_time TEXT,
    duration REAL DEFAULT 0,
    file_path TEXT,
    file_size INTEGER DEFAULT 0,
    status TEXT DEFAULT 'recording',
    codec TEXT,
    file_format TEXT,
    meta_file_path TEXT,
    rec_type TEXT DEFAULT 'direct',
    folder_id INTEGER REFERENCES recording_folders(id) ON DELETE SET NULL,
    quality_json TEXT
);
CREATE TABLE IF NOT EXISTS podcast_subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    feed_url TEXT UNIQUE NOT NULL,
    title TEXT,
    author TEXT,
    description TEXT,
    image_url TEXT,
    last_updated TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    auto_download INTEGER DEFAULT 0,
    last_auto_download TEXT,
    local_image_path TEXT,
    categories TEXT DEFAULT '',
    sort_order INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS podcast_episodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    podcast_id INTEGER REFERENCES podcast_subscriptions(id) ON DELETE CASCADE,
    guid TEXT,
    title TEXT,
    description TEXT,
    audio_url TEXT,
    duration INTEGER,
    published_at TEXT,
    resume_position INTEGER DEFAULT 0,
    is_downloaded INTEGER DEFAULT 0,
    local_path TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    is_played INTEGER DEFAULT 0,
    file_size INTEGER DEFAULT 0,
    image_url TEXT,
    local_image_path TEXT,
    transcript_url TEXT,
    transcript TEXT,
    UNIQUE(podcast_id, guid)
);
CREATE TABLE IF NOT EXISTS podcast_saved_episodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    podcast_id INTEGER REFERENCES podcast_subscriptions(id) ON DELETE CASCADE,
    episode_id INTEGER REFERENCES podcast_episodes(id) ON DELETE CASCADE,
    file_path TEXT,
    size_mb REAL DEFAULT 0,
    saved_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS filter_cache (
    type TEXT PRIMARY KEY,
    data TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS config (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS blocklist (
    uuid TEXT PRIMARY KEY,
    name TEXT,
    reason TEXT,
    category TEXT DEFAULT 'manual',
    blocked_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS detected_bitrates (
    uuid TEXT PRIMARY KEY,
    bitrate INTEGER,
    codec TEXT,
    sample_rate INTEGER,
    detected_at TEXT DEFAULT CURRENT_TIMESTAMP,
    icy INTEGER DEFAULT 0,
    icy_quality TEXT
);
CREATE TABLE IF NOT EXISTS cache_meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS station_ad_status (
    station_uuid TEXT PRIMARY KEY,
    stream_url TEXT,
    block_status TEXT DEFAULT 'clean',
    confidence REAL DEFAULT 0.0,
    reasons_json TEXT,
    detection_method TEXT,
    first_detected TEXT,
    last_checked TEXT,
    blocked_at TEXT,
    manually_set INTEGER DEFAULT 0,
    manual_note TEXT,
    user_action TEXT,
    ad_detections INTEGER DEFAULT 0,
    false_positives INTEGER DEFAULT 0,
    check_count INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS ad_detections_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    station_uuid TEXT,
    detected_at TEXT DEFAULT CURRENT_TIMESTAMP,
    method TEXT,
    reason_code TEXT,
    detail TEXT,
    confidence REAL DEFAULT 0.0,
    resolved INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS domain_blacklist (
    domain TEXT PRIMARY KEY,
    category TEXT,
    source TEXT DEFAULT 'builtin',
    confidence REAL DEFAULT 0.9,
    added_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS recording_folders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    path TEXT NOT NULL UNIQUE,
    is_active INTEGER DEFAULT 0,
    sort_order INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS segments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT REFERENCES sessions(id) ON DELETE CASCADE,
    segment_index INTEGER,
    title TEXT,
    start_ms INTEGER,
    end_ms INTEGER,
    duration_ms INTEGER,
    file_path TEXT,
    file_size INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(session_id, segment_index)
);
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    tags TEXT NOT NULL DEFAULT '',
    scope TEXT NOT NULL DEFAULT 'radio',
    sort_order INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS category_stations (
    category_id INTEGER NOT NULL,
    station_uuid TEXT NOT NULL,
    added_at TEXT DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (category_id, station_uuid),
    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS category_podcasts (
    category_id INTEGER NOT NULL,
    podcast_id INTEGER NOT NULL,
    added_at TEXT DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (category_id, podcast_id),
    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE,
    FOREIGN KEY (podcast_id) REFERENCES podcast_subscriptions(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS category_sessions (
    category_id INTEGER NOT NULL,
    session_id TEXT NOT NULL,
    added_at TEXT DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (category_id, session_id),
    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE,
    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS wecker (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    aktiv INTEGER DEFAULT 1,
    zeit TEXT NOT NULL,
    tage TEXT NOT NULL DEFAULT '[1,2,3,4,5]',
    quelle TEXT NOT NULL DEFAULT 'sender',
    sender_json TEXT,
    podcast_id INTEGER,
    lautstaerke INTEGER DEFAULT 60,
    anstieg_s INTEGER DEFAULT 60,
    schlummern_min INTEGER DEFAULT 9,
    herkunft TEXT
);
CREATE TABLE IF NOT EXISTS icy_title_ignore (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pattern TEXT UNIQUE NOT NULL,
    match_type TEXT DEFAULT 'exact',
    source TEXT DEFAULT 'user',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
INSERT OR IGNORE INTO icy_title_ignore (pattern, match_type, source) VALUES
    ('THIS STATION WILL CONTINUE AFTER THIS BREAK', 'exact', 'builtin'),
    ('ADBREAK', 'contains', 'builtin'),
    ('AD BREAK', 'contains', 'builtin');
CREATE TABLE IF NOT EXISTS station_tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    station_uuid TEXT NOT NULL,
    tag_key TEXT NOT NULL,
    tag_value TEXT NOT NULL DEFAULT 'true',
    source TEXT NOT NULL DEFAULT 'user',
    confidence REAL DEFAULT 1.0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(station_uuid, tag_key, source)
);
CREATE TABLE IF NOT EXISTS station_custom_urls (
    station_uuid TEXT PRIMARY KEY,
    custom_url TEXT NOT NULL,
    original_url TEXT NOT NULL,
    original_url_resolved TEXT,
    note TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_stations_votes ON stations(votes DESC);
CREATE INDEX IF NOT EXISTS idx_stations_country ON stations(countrycode);
CREATE INDEX IF NOT EXISTS idx_stations_name ON stations(name);
CREATE INDEX IF NOT EXISTS idx_sessions_status ON sessions(status);
CREATE INDEX IF NOT EXISTS idx_podcast_episodes_podcast ON podcast_episodes(podcast_id);
CREATE INDEX IF NOT EXISTS idx_podcast_episodes_published ON podcast_episodes(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_blocklist_reason ON blocklist(reason);
CREATE INDEX IF NOT EXISTS idx_blocklist_category ON blocklist(category);
CREATE INDEX IF NOT EXISTS idx_ad_status_block ON station_ad_status(block_status);
CREATE INDEX IF NOT EXISTS idx_ad_log_station ON ad_detections_log(station_uuid);
CREATE INDEX IF NOT EXISTS idx_domain_blacklist_cat ON domain_blacklist(category);
CREATE INDEX IF NOT EXISTS idx_segments_session ON segments(session_id);
CREATE INDEX IF NOT EXISTS idx_sessions_folder ON sessions(folder_id);
CREATE INDEX IF NOT EXISTS idx_rec_folders_active ON recording_folders(is_active);
CREATE INDEX IF NOT EXISTS idx_categories_sort ON categories(sort_order);
CREATE INDEX IF NOT EXISTS idx_categories_scope ON categories(scope);
CREATE INDEX IF NOT EXISTS idx_cat_stations_uuid ON category_stations(station_uuid);
CREATE INDEX IF NOT EXISTS idx_cat_stations_cat ON category_stations(category_id);
CREATE INDEX IF NOT EXISTS idx_cat_podcasts_pod ON category_podcasts(podcast_id);
CREATE INDEX IF NOT EXISTS idx_cat_podcasts_cat ON category_podcasts(category_id);
CREATE INDEX IF NOT EXISTS idx_cat_sessions_ses ON category_sessions(session_id);
CREATE INDEX IF NOT EXISTS idx_cat_sessions_cat ON category_sessions(category_id);
CREATE INDEX IF NOT EXISTS idx_station_tags_uuid ON station_tags(station_uuid);
CREATE INDEX IF NOT EXISTS idx_station_tags_key ON station_tags(tag_key);
CREATE INDEX IF NOT EXISTS idx_podcast_episodes_downloaded ON podcast_episodes(is_downloaded);
CREATE INDEX IF NOT EXISTS idx_podcast_episodes_played ON podcast_episodes(is_played);
"""

# Stufe 2 (RAD-7, Etappe 3 Filterung): nur dazu, nichts umgebaut oder geleert. Die Felder des Verzeichnisses, die der
# frühere Abgleich verwarf, kommen als Spalten an stations; was der Senderdaten-Baustein daraus macht, steht in eigenen
# Tabellen (sender_*), ebenso die lebenden Regeln, ihre Treffer, Einzelsperren und Freigaben. Die Sperrliste blocklist
# bleibt unverändert stehen: bis zur Überführung (python -m app.werkzeuge.regeln_ueberfuehren) gilt sie über die Regel
# "altbestand", die es nur gibt, wenn die Sperrliste Einträge hat.
STUFE_2 = """
ALTER TABLE stations ADD COLUMN languagecodes TEXT;
ALTER TABLE stations ADD COLUMN iso_3166_2 TEXT;
ALTER TABLE stations ADD COLUMN state TEXT;
ALTER TABLE stations ADD COLUMN geo_lat REAL;
ALTER TABLE stations ADD COLUMN geo_long REAL;
ALTER TABLE stations ADD COLUMN hls INTEGER;
ALTER TABLE stations ADD COLUMN ssl_error INTEGER;
ALTER TABLE stations ADD COLUMN clicktrend INTEGER;
ALTER TABLE stations ADD COLUMN lastcheckok INTEGER;
ALTER TABLE stations ADD COLUMN lastcheckoktime TEXT;
ALTER TABLE stations ADD COLUMN lastchangetime TEXT;
ALTER TABLE stations ADD COLUMN has_extended_info INTEGER;
ALTER TABLE stations ADD COLUMN verschwunden_am TEXT;
UPDATE stations SET lastcheckok = CASE WHEN lastcheck IN ('1', 'true') THEN 1 ELSE 0 END;
CREATE INDEX IF NOT EXISTS idx_stations_last_seen ON stations(last_seen);
CREATE TABLE sender_index (
    nr INTEGER PRIMARY KEY,
    uuid TEXT NOT NULL UNIQUE,
    name_klein TEXT NOT NULL DEFAULT '',
    land TEXT NOT NULL DEFAULT '',
    codec TEXT NOT NULL DEFAULT 'unbekannt',
    kbps INTEGER NOT NULL DEFAULT 0,
    kbps_gemessen INTEGER,
    qualitaet TEXT NOT NULL DEFAULT 'unbekannt',
    qualitaet_rang INTEGER NOT NULL DEFAULT 0,
    stimmen INTEGER NOT NULL DEFAULT 0,
    erreichbar INTEGER NOT NULL DEFAULT 0,
    gruppe TEXT NOT NULL DEFAULT '',
    sprachen TEXT NOT NULL DEFAULT '[]',
    genres TEXT NOT NULL DEFAULT '[]',
    verschwunden INTEGER NOT NULL DEFAULT 0,
    favorit INTEGER NOT NULL DEFAULT 0,
    freigegeben INTEGER NOT NULL DEFAULT 0,
    werbe_stufe INTEGER NOT NULL DEFAULT 0,
    getroffen INTEGER NOT NULL DEFAULT 0,
    sichtbar INTEGER NOT NULL DEFAULT 1,
    vertreter INTEGER NOT NULL DEFAULT 1,
    varianten INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX sender_index_stimmen ON sender_index (sichtbar, vertreter, stimmen DESC, uuid, erreichbar, favorit);
CREATE INDEX sender_index_name ON sender_index (sichtbar, vertreter, name_klein, uuid, erreichbar, favorit);
CREATE INDEX sender_index_qualitaet ON sender_index (sichtbar, vertreter, qualitaet_rang DESC, kbps DESC, uuid, erreichbar,
                                                     favorit);
CREATE INDEX sender_index_bitrate ON sender_index (sichtbar, vertreter, kbps DESC, uuid, erreichbar, favorit);
CREATE INDEX sender_index_land ON sender_index (land, sichtbar, vertreter, stimmen DESC, uuid, erreichbar, favorit);
CREATE INDEX sender_index_stufe ON sender_index (sichtbar, vertreter, qualitaet, erreichbar, favorit);
CREATE INDEX sender_index_codec ON sender_index (sichtbar, vertreter, codec, erreichbar, favorit);
CREATE INDEX sender_index_favorit ON sender_index (favorit, sichtbar, stimmen DESC) WHERE favorit = 1;
CREATE INDEX sender_index_gruppe ON sender_index (gruppe);
CREATE TABLE sender_genre (genre TEXT NOT NULL, nr INTEGER NOT NULL, PRIMARY KEY (genre, nr)) WITHOUT ROWID;
CREATE INDEX sender_genre_nr ON sender_genre (nr, genre);
CREATE TABLE sender_sprache (schluessel TEXT NOT NULL, nr INTEGER NOT NULL, PRIMARY KEY (schluessel, nr)) WITHOUT ROWID;
CREATE TABLE sender_spracheintrag (eintrag TEXT NOT NULL, nr INTEGER NOT NULL, PRIMARY KEY (eintrag, nr)) WITHOUT ROWID;
CREATE TABLE sender_tag (tag TEXT NOT NULL, nr INTEGER NOT NULL, PRIMARY KEY (tag, nr)) WITHOUT ROWID;
CREATE VIRTUAL TABLE sender_suche USING fts5(text, content='', tokenize='trigram remove_diacritics 1');
CREATE TABLE regel (
    id TEXT PRIMARY KEY,
    art TEXT NOT NULL,
    wert TEXT NOT NULL DEFAULT '{}',
    an INTEGER NOT NULL DEFAULT 1,
    herkunft TEXT NOT NULL DEFAULT 'nutzer',
    angelegt_am TEXT NOT NULL,
    geaendert_am TEXT NOT NULL
);
CREATE TABLE sender_ausblendung (
    regel TEXT NOT NULL REFERENCES regel(id) ON DELETE CASCADE,
    nr INTEGER NOT NULL,
    PRIMARY KEY (regel, nr)
) WITHOUT ROWID;
CREATE INDEX sender_ausblendung_nr ON sender_ausblendung (nr, regel);
CREATE TABLE sender_sperre (
    uuid TEXT PRIMARY KEY,
    name TEXT NOT NULL DEFAULT '',
    herkunft TEXT NOT NULL DEFAULT 'auge',
    angelegt_am TEXT NOT NULL
);
CREATE TABLE sender_freigabe (uuid TEXT PRIMARY KEY, angelegt_am TEXT NOT NULL);
INSERT INTO regel (id, art, wert, an, herkunft, angelegt_am, geaendert_am)
    VALUES ('einzelsperren', 'einzeln', '{}', 1, 'bestand', datetime('now'), datetime('now'));
INSERT INTO regel (id, art, wert, an, herkunft, angelegt_am, geaendert_am)
    SELECT 'altbestand', 'altsperren', '{}', 1, 'bestand', datetime('now'), datetime('now')
    WHERE EXISTS (SELECT 1 FROM blocklist);
"""

# Stufe 3 (RAD-15): jeder Wecker hat seinen Weckton; die Töne selbst entstehen im Gerät (frontend lib/telefon/wecktoene.js)
STUFE_3 = """
ALTER TABLE wecker ADD COLUMN weckton TEXT NOT NULL DEFAULT 'doppelpiep';
"""

# Stufe 4 (RAD-17): ein Abo lässt sich oben anheften und merkt sich die Sortierung seiner Folgen (leer: die der Ansicht)
STUFE_4 = """
ALTER TABLE podcast_subscriptions ADD COLUMN angeheftet INTEGER NOT NULL DEFAULT 0;
ALTER TABLE podcast_subscriptions ADD COLUMN sortierung TEXT NOT NULL DEFAULT '';
"""

# Stufe 5 (RAD-23): eigene Ordner der Abos (Gruppierung); ein Ordner zu löschen nimmt nur die Gruppierung (die Abos stehen
# danach lose), die Abos bleiben
STUFE_5 = """
CREATE TABLE podcast_ordner (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    reihenfolge INTEGER NOT NULL DEFAULT 0,
    offen INTEGER NOT NULL DEFAULT 1,
    angelegt_am TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
ALTER TABLE podcast_subscriptions ADD COLUMN ordner_id TEXT REFERENCES podcast_ordner(id) ON DELETE SET NULL;
"""

# RAD-17: Schritte des Schnitts je Gegenstand ("sitzung:<id>" oder "datei:<pfad>"), damit Rückgängig auch nach dem
# Neuladen geht; `daten` sagt, wie (Sitzung: Ordner mit der vorigen Fassung und die Titel; Datei: neue Dateien)
STUFE_6 = """
CREATE TABLE schnitt_schritte (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    gegenstand TEXT NOT NULL,
    was TEXT NOT NULL,
    daten TEXT NOT NULL DEFAULT '{}',
    zeit TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_schnitt_schritte_gegenstand ON schnitt_schritte(gegenstand, id);
"""

# RAD-32: Werbestellen je Folge (Sekunden) mit Herkunft; verworfen heißt "keine Werbung" (vom Nutzer), damit eine
# neue Suche sie nicht wieder einträgt. Je Abo: überspringen und neue Folgen von selbst prüfen; je Folge die Adresse
# der Kapitel aus dem Feed (podcast:chapters)
STUFE_7 = """
CREATE TABLE werbestellen (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    folge_id INTEGER NOT NULL REFERENCES podcast_episodes(id) ON DELETE CASCADE,
    von REAL NOT NULL,
    bis REAL NOT NULL,
    herkunft TEXT NOT NULL,
    text TEXT NOT NULL DEFAULT '',
    verworfen INTEGER NOT NULL DEFAULT 0,
    angelegt TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_werbestellen_folge ON werbestellen(folge_id, von);
ALTER TABLE podcast_episodes ADD COLUMN chapters_url TEXT NOT NULL DEFAULT '';
ALTER TABLE podcast_subscriptions ADD COLUMN werbung_ueberspringen INTEGER NOT NULL DEFAULT 1;
ALTER TABLE podcast_subscriptions ADD COLUMN werbung_pruefen INTEGER NOT NULL DEFAULT 0;
"""

# Stufe 8 (RAD-33): Werbung aus den Sendedaten. Spots, die Sender in ihren Sendedaten ankündigen (je Sender, Format
# und Kennung einmal, mit Zähler), und je Sender, ob angekündigte Werbung übersprungen wird (ohne Zeile: ja)
STUFE_8 = """
CREATE TABLE werbespots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sender_uuid TEXT NOT NULL,
    format TEXT NOT NULL,
    kennung TEXT NOT NULL,
    werbender TEXT NOT NULL DEFAULT '',
    titel TEXT NOT NULL DEFAULT '',
    dauer_ms INTEGER,
    beim_verbinden INTEGER NOT NULL DEFAULT 0,
    anzahl INTEGER NOT NULL DEFAULT 1,
    zuerst TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    zuletzt TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(sender_uuid, format, kennung)
);
CREATE INDEX idx_werbespots_sender ON werbespots(sender_uuid, zuletzt);
CREATE TABLE sender_werbung (
    uuid TEXT PRIMARY KEY,
    ueberspringen INTEGER NOT NULL DEFAULT 1
);
"""

# Stufe 9 (RAD-33, Schritt 7): Werbestellen gehören zu einer Quelle, einer Folge oder einer Aufnahme (genau einer).
# SQLite ändert keine Spalte: die Tabelle wird mit denselben Zeilen und Kennungen neu angelegt
STUFE_9 = """
CREATE TABLE werbestellen_neu (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    folge_id INTEGER REFERENCES podcast_episodes(id) ON DELETE CASCADE,
    aufnahme_id TEXT REFERENCES sessions(id) ON DELETE CASCADE,
    von REAL NOT NULL,
    bis REAL NOT NULL,
    herkunft TEXT NOT NULL,
    text TEXT NOT NULL DEFAULT '',
    verworfen INTEGER NOT NULL DEFAULT 0,
    angelegt TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK ((folge_id IS NULL) <> (aufnahme_id IS NULL))
);
INSERT INTO werbestellen_neu (id, folge_id, von, bis, herkunft, text, verworfen, angelegt)
    SELECT id, folge_id, von, bis, herkunft, text, verworfen, angelegt FROM werbestellen;
DROP TABLE werbestellen;
ALTER TABLE werbestellen_neu RENAME TO werbestellen;
CREATE INDEX idx_werbestellen_folge ON werbestellen(folge_id, von);
CREATE INDEX idx_werbestellen_aufnahme ON werbestellen(aufnahme_id, von);
"""

# Stufe 10 (RAD-59): ein Sender mit bekannten Spots trägt die Marke Werbung, bis man sie entfernt; entfernt bleibt sie
# weg, auch wenn der Sender später wieder Werbung ankündigt
STUFE_10 = """
CREATE TABLE werbemarke_aus (
    uuid TEXT PRIMARY KEY,
    seit TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

# Stufe 11 (HELF-256): wie lange ein Sender je Tag lief, damit der Lernlauf nachts das hört, was man selbst hört
STUFE_11 = """
CREATE TABLE hoerverlauf (
    uuid TEXT NOT NULL,
    tag TEXT NOT NULL,
    sekunden INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (uuid, tag)
) WITHOUT ROWID;
CREATE INDEX hoerverlauf_tag ON hoerverlauf(tag);
"""

# Stufe 12 (RAD-26): vertonte Fassungen einer Folge (je Sprache eine) und welche man hört (leer: das Original). Ton und Text
# liegen als Begleitdateien neben der Folge in der Ablage, hier steht nur, was es gibt
STUFE_12 = """
CREATE TABLE podcast_fassungen (
    folge_id INTEGER NOT NULL REFERENCES podcast_episodes(id) ON DELETE CASCADE,
    sprache TEXT NOT NULL,
    pfad TEXT NOT NULL,
    stimme TEXT NOT NULL DEFAULT '',
    angelegt TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (folge_id, sprache)
) WITHOUT ROWID;
ALTER TABLE podcast_episodes ADD COLUMN fassung TEXT NOT NULL DEFAULT '';
"""

# Stufe 13 (RAD-145): eine Aufnahme kann an eine andere angehängt werden; hier steht, an welche
STUFE_13 = """
ALTER TABLE sessions ADD COLUMN ziel_id TEXT;
"""

# Stufe 14 (RAD-175): Archiv-Abos. archiv_feed ist die Abrufadresse der archivierten Aufnahme des Feeds (nicht leer: das
# Abo liest nur noch das Archiv; feed_url bleibt die Originaladresse und Kennung des Abos), archiv_sichern der Schalter,
# alle Folgen schonend in die Ablage zu sichern. Je Folge eines Archiv-Abos: Adresse im Archiv (leer: nicht im Archiv),
# Größe aus dem Feed (0: unbekannt) und Stand des Sicherns mit Versuchen und nächstem Versuch
STUFE_14 = """
ALTER TABLE podcast_subscriptions ADD COLUMN archiv_feed TEXT NOT NULL DEFAULT '';
ALTER TABLE podcast_subscriptions ADD COLUMN archiv_sichern INTEGER NOT NULL DEFAULT 0;
CREATE TABLE archiv_folgen (
    folge_id INTEGER PRIMARY KEY REFERENCES podcast_episodes(id) ON DELETE CASCADE,
    adresse TEXT NOT NULL DEFAULT '',
    groesse INTEGER NOT NULL DEFAULT 0,
    stand TEXT NOT NULL DEFAULT 'offen' CHECK (stand IN ('offen', 'gesichert', 'spaeter', 'verloren')),
    versuche INTEGER NOT NULL DEFAULT 0,
    naechster_versuch TEXT,
    fehler TEXT NOT NULL DEFAULT ''
);
CREATE INDEX idx_archiv_folgen_stand ON archiv_folgen(stand, naechster_versuch);
"""

# Stufe 15 (RAD-175): ein Abo kann ein eigenes Cover haben, das dem aus dem Feed vorgeht (etwa wenn das Bild des Feeds
# nirgends mehr liegt). Es ist Nutzerdatum, kein Zwischenstand: darum in der Datenbank und mit ihr gesichert, nicht im Cache.
STUFE_15 = """
CREATE TABLE abo_bilder (
    podcast_id INTEGER PRIMARY KEY REFERENCES podcast_subscriptions(id) ON DELETE CASCADE,
    inhalt BLOB NOT NULL,
    typ TEXT NOT NULL,
    geaendert_am TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

# Stufe 16 (RAD-181): die Art eines Abos legt fest, unter welchem Menüpunkt es steht (Podcasts oder Hörspiele; die Seite ist
# dieselbe, nur danach gefiltert). Kapitel einer Folge als JSON-Liste [{"start": Sekunden, "titel": Text}], leer ohne:
# etwa eine aus Kapiteldateien zusammengefügte Hörspielfolge
STUFE_16 = """
ALTER TABLE podcast_subscriptions ADD COLUMN art TEXT NOT NULL DEFAULT 'podcast' CHECK (art IN ('podcast', 'hoerspiel'));
ALTER TABLE podcast_episodes ADD COLUMN kapitel TEXT NOT NULL DEFAULT '';
"""

# Stufe 17 (RAD-181): eine Folge kann ein eigenes Bild haben wie ein Abo sein eigenes Cover (Stufe 15), etwa das Cover
# einer Hörspielfolge aus ihrer Datei. Nutzerdatum: in der Datenbank und mit ihr gesichert
STUFE_17 = """
CREATE TABLE folgen_bilder (
    folge_id INTEGER PRIMARY KEY REFERENCES podcast_episodes(id) ON DELETE CASCADE,
    inhalt BLOB NOT NULL,
    typ TEXT NOT NULL,
    geaendert_am TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

# Stufe 18 (RAD-181): unter Hörspiele stehen auch Hörbücher, klar als solche gekennzeichnet. Die Art bleibt der Menüpunkt
# (Podcast oder Hörspiel), die Gattung sagt, was ein Werk unter Hörspiele ist: Hörspiel oder Hörbuch (eine Lesung)
STUFE_18 = """
ALTER TABLE podcast_subscriptions ADD COLUMN gattung TEXT NOT NULL DEFAULT 'hoerspiel' CHECK (gattung IN ('hoerspiel', 'hoerbuch'));
"""

# Stufe 19 (RAD-181): Zusatzmaterial zu einem Abo oder einer Folge (Vorder- und Rückseite einer Kassette, Booklet,
# Inhaltsangabe). Nutzerdatum: in der Datenbank und mit ihr gesichert; je Besitzer ein Inhalt nur einmal
STUFE_19 = """
CREATE TABLE zusatzmaterial (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    podcast_id INTEGER REFERENCES podcast_subscriptions(id) ON DELETE CASCADE,
    folge_id INTEGER REFERENCES podcast_episodes(id) ON DELETE CASCADE,
    titel TEXT NOT NULL,
    typ TEXT NOT NULL,
    inhalt BLOB NOT NULL,
    pruefsumme TEXT NOT NULL,
    reihenfolge INTEGER NOT NULL DEFAULT 0,
    angelegt TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK ((podcast_id IS NULL) <> (folge_id IS NULL))
);
CREATE UNIQUE INDEX idx_zusatzmaterial_abo ON zusatzmaterial(podcast_id, pruefsumme) WHERE podcast_id IS NOT NULL;
CREATE UNIQUE INDEX idx_zusatzmaterial_folge ON zusatzmaterial(folge_id, pruefsumme) WHERE folge_id IS NOT NULL;
"""

# Stufe 20 (RAD-181): Zusatzmaterial einer Sammlung gegliedert, etwa nach Folgen ("Folge 16: Kurs auf Wega 5"); leer: ohne Gruppe
STUFE_20 = """
ALTER TABLE zusatzmaterial ADD COLUMN gruppe TEXT NOT NULL DEFAULT '';
"""

# Stufe 21 (RAD-181): ein Ordner gehört zu dem Bereich, in dem er angelegt wurde (Podcasts oder Hörspiele); leer zeigt
# ihn nur dieser Bereich, mit Abos jeder Bereich, dessen Abos er enthält
STUFE_21 = """
ALTER TABLE podcast_ordner ADD COLUMN art TEXT NOT NULL DEFAULT 'podcast' CHECK (art IN ('podcast', 'hoerspiel'));
"""

# Stufe 22 (RAD-184): Ordner in Ordnern; leer heißt oberste Ebene. Auflösen hebt den Inhalt eine Ebene höher.
STUFE_22 = """
ALTER TABLE podcast_ordner ADD COLUMN eltern_id TEXT;
"""

# Stufe 23 (RAD-194): schonendes Sichern auch für gewöhnliche Abos (etwa das Portal freie-radios.net); je Abo die Pause
# nach jeder gesicherten Folge (0: die allgemeine aus den Einstellungen)
STUFE_23 = """
ALTER TABLE podcast_subscriptions ADD COLUMN sichern_pause_s INTEGER NOT NULL DEFAULT 0;
"""

# Stufe 24 (RAD-182): Musik. Jede Datei liegt genau einmal vor (eine Fassung, eindeutig nach Pfad und Prüfsumme); ein Titel
# bündelt seine Fassungen (etwa FLAC und MP3), Alben und Listen verweisen nur auf Titel, so stehen Best-of und Album
# nebeneinander, ohne dass etwas doppelt liegt. Künstler haben Schreibweisen: jede Schreibweise aus den Dateien gehört
# genau einem Künstler, von selbst ("auto") oder von Hand ("hand"); Titel und Alben merken sich, unter welcher
# Schreibweise sie kamen, damit eine neue Zuordnung sie mitnimmt. Die Sperrliste weist gelöschte Titel ab, wenn sie
# wiederkommen. Das Cover eines Albums ist Nutzerdatum (aus der Datei oder von Hand) und liegt wie die Bilder der Abos
# in der Datenbank. MIDI gehört nicht hierher (eigener Bereich, Nutzer 17.12.2026)
STUFE_24 = """
CREATE TABLE musik_kuenstler (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    sortname TEXT NOT NULL,
    angelegt TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_musik_kuenstler_sort ON musik_kuenstler(sortname);
CREATE TABLE musik_schreibweise (
    schluessel TEXT PRIMARY KEY,
    text TEXT NOT NULL,
    kuenstler_id TEXT NOT NULL REFERENCES musik_kuenstler(id) ON DELETE CASCADE,
    herkunft TEXT NOT NULL DEFAULT 'auto' CHECK (herkunft IN ('auto', 'hand')),
    angelegt TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) WITHOUT ROWID;
CREATE INDEX idx_musik_schreibweise_kuenstler ON musik_schreibweise(kuenstler_id);
CREATE TABLE musik_album (
    id TEXT PRIMARY KEY,
    titel TEXT NOT NULL,
    schluessel TEXT NOT NULL,
    kuenstler_id TEXT REFERENCES musik_kuenstler(id) ON DELETE SET NULL,
    schreibweise TEXT NOT NULL DEFAULT '',
    jahr INTEGER,
    angelegt TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_musik_album_kuenstler ON musik_album(kuenstler_id, schluessel);
CREATE TABLE musik_titel (
    id TEXT PRIMARY KEY,
    kuenstler_id TEXT NOT NULL REFERENCES musik_kuenstler(id),
    schreibweise TEXT NOT NULL,
    titel TEXT NOT NULL,
    schluessel TEXT NOT NULL,
    dauer_s REAL NOT NULL DEFAULT 0,
    favorit INTEGER NOT NULL DEFAULT 0,
    gespielt INTEGER NOT NULL DEFAULT 0,
    zuletzt_gespielt TEXT,
    angelegt TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_musik_titel_kuenstler ON musik_titel(kuenstler_id, schluessel);
CREATE INDEX idx_musik_titel_schreibweise ON musik_titel(schreibweise);
CREATE TABLE musik_albumplatz (
    album_id TEXT NOT NULL REFERENCES musik_album(id) ON DELETE CASCADE,
    titel_id TEXT NOT NULL REFERENCES musik_titel(id) ON DELETE CASCADE,
    scheibe INTEGER NOT NULL DEFAULT 1,
    nummer INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (album_id, titel_id)
) WITHOUT ROWID;
CREATE INDEX idx_musik_albumplatz_titel ON musik_albumplatz(titel_id);
CREATE TABLE musik_fassung (
    id TEXT PRIMARY KEY,
    titel_id TEXT NOT NULL REFERENCES musik_titel(id) ON DELETE CASCADE,
    pfad TEXT NOT NULL UNIQUE,
    pruefsumme TEXT NOT NULL UNIQUE,
    format TEXT NOT NULL,
    verlustfrei INTEGER NOT NULL DEFAULT 0,
    bits INTEGER,
    rate INTEGER,
    kbit INTEGER,
    groesse INTEGER NOT NULL,
    dauer_s REAL NOT NULL DEFAULT 0,
    angelegt TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_musik_fassung_titel ON musik_fassung(titel_id);
CREATE TABLE musik_sperre (
    id TEXT PRIMARY KEY,
    kuenstler TEXT NOT NULL,
    titel TEXT NOT NULL,
    schluessel TEXT NOT NULL UNIQUE,
    gesperrt_am TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE musik_sperrsumme (
    pruefsumme TEXT PRIMARY KEY,
    sperre_id TEXT NOT NULL REFERENCES musik_sperre(id) ON DELETE CASCADE
) WITHOUT ROWID;
CREATE TABLE musik_albumbild (
    album_id TEXT PRIMARY KEY REFERENCES musik_album(id) ON DELETE CASCADE,
    inhalt BLOB NOT NULL,
    typ TEXT NOT NULL,
    geaendert_am TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE musik_liste (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    angelegt TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE musik_listenplatz (
    liste_id TEXT NOT NULL REFERENCES musik_liste(id) ON DELETE CASCADE,
    platz INTEGER NOT NULL,
    titel_id TEXT NOT NULL REFERENCES musik_titel(id) ON DELETE CASCADE,
    PRIMARY KEY (liste_id, platz)
) WITHOUT ROWID;
"""

# Magische Liste "Zufall" der Musik (RAD-182, 17.12.2026): die zuletzt gewürfelten Titel, bis neu gewürfelt wird
STUFE_25 = """
CREATE TABLE musik_zufall (
    platz INTEGER PRIMARY KEY,
    titel_id TEXT NOT NULL REFERENCES musik_titel(id) ON DELETE CASCADE
);
"""

# Eigene Reihenfolge der Titel eines Künstlers (RAD-182, 17.12.2026), per Ziehen auf der Künstlerseite
STUFE_26 = """
CREATE TABLE musik_kuenstlerfolge (
    titel_id TEXT PRIMARY KEY REFERENCES musik_titel(id) ON DELETE CASCADE,
    kuenstler_id TEXT NOT NULL REFERENCES musik_kuenstler(id) ON DELETE CASCADE,
    platz INTEGER NOT NULL
) WITHOUT ROWID;
CREATE INDEX idx_musik_kuenstlerfolge ON musik_kuenstlerfolge(kuenstler_id, platz);
"""

# Liedtext je Titel (RAD-182, 17.12.2026): aus der Datei oder vom Liedtextdienst; "keiner" merkt sich die erfolglose Suche
STUFE_27 = """
CREATE TABLE musik_liedtext (
    titel_id TEXT PRIMARY KEY REFERENCES musik_titel(id) ON DELETE CASCADE,
    herkunft TEXT NOT NULL CHECK (herkunft IN ('datei', 'dienst', 'keiner')),
    text TEXT NOT NULL DEFAULT '',
    geholt_am TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) WITHOUT ROWID;
"""

# Bereinigung der Musik (RAD-182, 17.12.2026): eigene Künstlerbilder, Gäste eines Titels (feat.), Zusatz einer Fassung
# (Remastered, Radio Edit), Vorschläge aus Abgleich und Prüfung des Bestands (geändert wird erst beim Annehmen)
STUFE_28 = """
CREATE TABLE musik_kuenstlerbild (
    kuenstler_id TEXT PRIMARY KEY REFERENCES musik_kuenstler(id) ON DELETE CASCADE,
    inhalt BLOB NOT NULL,
    typ TEXT NOT NULL
) WITHOUT ROWID;
ALTER TABLE musik_titel ADD COLUMN gaeste TEXT NOT NULL DEFAULT '';
ALTER TABLE musik_fassung ADD COLUMN zusatz TEXT NOT NULL DEFAULT '';
CREATE TABLE musik_vorschlag (
    id TEXT PRIMARY KEY,
    album_id TEXT REFERENCES musik_album(id) ON DELETE CASCADE,
    titel_id TEXT REFERENCES musik_titel(id) ON DELETE CASCADE,
    feld TEXT NOT NULL CHECK (feld IN ('jahr', 'nummer', 'scheibe', 'titel', 'kuenstler', 'gaeste')),
    alt TEXT NOT NULL,
    neu TEXT NOT NULL,
    stand TEXT NOT NULL DEFAULT 'offen' CHECK (stand IN ('offen', 'verworfen')),
    UNIQUE (album_id, titel_id, feld)
);
CREATE TABLE musik_abgleich (
    album_id TEXT PRIMARY KEY REFERENCES musik_album(id) ON DELETE CASCADE,
    gefunden INTEGER NOT NULL,
    am TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) WITHOUT ROWID;
"""

# Genre je Titel (RAD-182, 18.12.2026): aus den Tags der Datei, dem Musikdienst oder von Hand (Titel bearbeiten)
STUFE_29 = """
ALTER TABLE musik_titel ADD COLUMN genre TEXT NOT NULL DEFAULT '';
"""

# Liedtext von Hand (RAD-182, 18.12.2026: "wie geh ich mit falschen liedtexten um"): gewählter Treffer oder bearbeiteter
# Text heißt "hand" und wird wie einer aus der Datei nicht mehr überschrieben; SQLite ändert keine CHECK-Regel, daher neu
STUFE_30 = """
CREATE TABLE musik_liedtext_neu (
    titel_id TEXT PRIMARY KEY REFERENCES musik_titel(id) ON DELETE CASCADE,
    herkunft TEXT NOT NULL CHECK (herkunft IN ('datei', 'dienst', 'hand', 'keiner')),
    text TEXT NOT NULL DEFAULT '',
    geholt_am TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) WITHOUT ROWID;
INSERT INTO musik_liedtext_neu (titel_id, herkunft, text, geholt_am) SELECT titel_id, herkunft, text, geholt_am FROM musik_liedtext;
DROP TABLE musik_liedtext;
ALTER TABLE musik_liedtext_neu RENAME TO musik_liedtext;
"""

# Ähnliches (RAD-182, 18.12.2026): Einbettung der Merkmale je Titel und Modell; das Merkmal zeigt, ob sie noch passt
STUFE_31 = """
CREATE TABLE musik_einbettung (
    titel_id TEXT NOT NULL REFERENCES musik_titel(id) ON DELETE CASCADE,
    modell TEXT NOT NULL,
    merkmal TEXT NOT NULL,
    vektor BLOB NOT NULL,
    angelegt TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (titel_id, modell)
) WITHOUT ROWID;
"""

# Künstlerbild mit Zeilennummer (RAD-182, 18.12.2026, gemessen im Betrieb): ohne sie lag die Kennung in derselben Zeile
# wie das Bild, jede Prüfung "hat ein Bild" las die Bilddaten mit (0,56 s für 1000 Künstler, danach 0,003 s)
STUFE_32 = """
CREATE TABLE musik_kuenstlerbild_neu (
    kuenstler_id TEXT PRIMARY KEY REFERENCES musik_kuenstler(id) ON DELETE CASCADE,
    inhalt BLOB NOT NULL,
    typ TEXT NOT NULL
);
INSERT INTO musik_kuenstlerbild_neu (kuenstler_id, inhalt, typ) SELECT kuenstler_id, inhalt, typ FROM musik_kuenstlerbild;
DROP TABLE musik_kuenstlerbild;
ALTER TABLE musik_kuenstlerbild_neu RENAME TO musik_kuenstlerbild;
"""

# Liedtext aus dem Gesang gehört (RAD-182): nur ein Vorschlag je Titel, gilt erst nach Prüfung im Abgleich
STUFE_33 = """
CREATE TABLE musik_liedtext_gehoert (
    titel_id TEXT PRIMARY KEY REFERENCES musik_titel(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    sprache TEXT NOT NULL DEFAULT '',
    modell TEXT NOT NULL DEFAULT '',
    gehoert_am TEXT NOT NULL
);
"""

# Abspielprotokoll der Musik (RAD-182, 18.12.2026) für Ähnliches nach Hörverlauf: je Abspielen eine Zeile; den Anfang
# machen die letzten Abspielzeiten, die es schon gab
STUFE_34 = """
CREATE TABLE musik_abspiel (
    id TEXT PRIMARY KEY,
    titel_id TEXT NOT NULL REFERENCES musik_titel(id) ON DELETE CASCADE,
    zeit TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) WITHOUT ROWID;
CREATE INDEX idx_musik_abspiel_zeit ON musik_abspiel(zeit);
CREATE INDEX idx_musik_abspiel_titel ON musik_abspiel(titel_id);
INSERT INTO musik_abspiel (id, titel_id, zeit)
    SELECT lower(hex(randomblob(16))), id, zuletzt_gespielt FROM musik_titel WHERE zuletzt_gespielt IS NOT NULL;
"""

# Sammelalbum (RAD-182, Nutzer 18.12.2026: "künstler die garkein album haben kommen zudem in eine sammelalbum mixed"):
# genau ein Album trägt die Marke; es gehört keinem Künstler und füllt sich nur nach der Regel in bestand.sammelalbum_richten
STUFE_35 = """
ALTER TABLE musik_album ADD COLUMN sammel INTEGER NOT NULL DEFAULT 0;
"""

# Albumtitel als Vorschlag (RAD-182, 18.12.2026: "sammel-CDs haben keine künstler ... was fehlt ist der albentitel"): der
# Abgleich findet den Namen eines Albums mit Platzhalter ("<Unbekannt>") über seine Titelliste; SQLite ändert keine CHECK-Regel
STUFE_36 = """
CREATE TABLE musik_vorschlag_neu (
    id TEXT PRIMARY KEY,
    album_id TEXT REFERENCES musik_album(id) ON DELETE CASCADE,
    titel_id TEXT REFERENCES musik_titel(id) ON DELETE CASCADE,
    feld TEXT NOT NULL CHECK (feld IN ('album', 'jahr', 'nummer', 'scheibe', 'titel', 'kuenstler', 'gaeste')),
    alt TEXT NOT NULL,
    neu TEXT NOT NULL,
    stand TEXT NOT NULL DEFAULT 'offen' CHECK (stand IN ('offen', 'verworfen')),
    UNIQUE (album_id, titel_id, feld)
);
INSERT INTO musik_vorschlag_neu SELECT id, album_id, titel_id, feld, alt, neu, stand FROM musik_vorschlag;
DROP TABLE musik_vorschlag;
ALTER TABLE musik_vorschlag_neu RENAME TO musik_vorschlag;
"""

# Ereignisse mit Countdown (RAD-198): Silvester ist dabei und lässt sich nur ausschalten, eigene kommen dazu. Datum und
# Uhrzeit gelten in der Zeit des Geräts, das sie anzeigt; der Name von Silvester kommt aus der Sprache der Oberfläche.
STUFE_37 = """
CREATE TABLE ereignis (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    datum TEXT NOT NULL,
    zeit TEXT NOT NULL,
    jaehrlich INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    vorlauf_tage INTEGER NOT NULL,
    aktiv INTEGER NOT NULL
) WITHOUT ROWID;
INSERT INTO ereignis VALUES ('silvester', '', '2027-01-01', '00:00', 1, 'fa-champagne-glasses', 14, 1);
"""

STUFEN: list[str] = [STUFE_1, STUFE_2, STUFE_3, STUFE_4, STUFE_5, STUFE_6, STUFE_7, STUFE_8, STUFE_9, STUFE_10, STUFE_11, STUFE_12, STUFE_13,
                     STUFE_14, STUFE_15, STUFE_16, STUFE_17, STUFE_18, STUFE_19, STUFE_20, STUFE_21, STUFE_22, STUFE_23, STUFE_24,
                     STUFE_25, STUFE_26, STUFE_27, STUFE_28, STUFE_29, STUFE_30, STUFE_31, STUFE_32, STUFE_33, STUFE_34, STUFE_35,
                     STUFE_36, STUFE_37]

# Spalten, die der frühere Start einem älteren Bestand per ALTER nachgetragen hat (Tabelle, Spalte, Festlegung).
NACHTRAEGE: list[tuple[str, str, str]] = [
    ("stations", "last_seen", "TEXT"),
    ("blocklist", "category", "TEXT DEFAULT 'manual'"),
    ("station_ad_status", "user_action", "TEXT"),
    ("detected_bitrates", "icy", "INTEGER DEFAULT 0"),
    ("detected_bitrates", "icy_quality", "TEXT"),
    ("sessions", "codec", "TEXT"),
    ("sessions", "file_format", "TEXT"),
    ("sessions", "meta_file_path", "TEXT"),
    ("sessions", "rec_type", "TEXT DEFAULT 'direct'"),
    ("sessions", "folder_id", "INTEGER REFERENCES recording_folders(id) ON DELETE SET NULL"),
    ("sessions", "quality_json", "TEXT"),
    ("categories", "scope", "TEXT NOT NULL DEFAULT 'radio'"),
    ("podcast_subscriptions", "local_image_path", "TEXT"),
    ("podcast_subscriptions", "categories", "TEXT DEFAULT ''"),
    ("podcast_subscriptions", "sort_order", "INTEGER DEFAULT 0"),
    ("podcast_episodes", "is_played", "INTEGER DEFAULT 0"),
    ("podcast_episodes", "file_size", "INTEGER DEFAULT 0"),
    ("podcast_episodes", "image_url", "TEXT"),
    ("podcast_episodes", "local_image_path", "TEXT"),
    ("podcast_episodes", "transcript_url", "TEXT"),
    ("podcast_episodes", "transcript", "TEXT"),
]


class FremderBestand(RuntimeError):
    """Die Datei sieht nicht wie eine Datenbank des RadioHub aus; sie wird nicht angefasst."""


@dataclass(frozen=True)
class Einrichtung:
    """Ergebnis von `einrichten`: Stand der Stufen und was mit dem Bestand geschah."""

    stufe: int
    bestand: str            # "neu", "übernommen", "nachgetragen", "vorhanden"
    nachgetragen: tuple[str, ...] = ()

    def satz(self) -> str:
        if self.bestand == "übernommen":
            return f"Bestand ohne Änderung als Stufe 1 übernommen, Stand Stufe {self.stufe}"
        if self.bestand == "nachgetragen":
            return (f"älterer Bestand als Stufe 1 übernommen, nachgetragen: {', '.join(self.nachgetragen)}; "
                    f"Stand Stufe {self.stufe}")
        if self.bestand == "neu":
            return f"neu angelegt, Stand Stufe {self.stufe}"
        return f"Stand Stufe {self.stufe}"


def _spalten(v: sqlite3.Connection, tabelle: str) -> set[str]:
    return {z[1] for z in v.execute(f"PRAGMA table_info({tabelle})")}


def bestand_uebernehmen(v: sqlite3.Connection) -> tuple[str, tuple[str, ...]]:
    """Übernimmt einen Bestand ohne Stufe als Stufe 1 (läuft in einer Transaktion). Ein Bestand ist eine Datei, in der
    der frühere Start die Tabelle `stations` angelegt hat. Fehlen ihm Spalten, die der frühere Start nachgetragen hätte,
    kommen genau diese dazu (wie dort, mit der Einordnung der Sperren beim Nachtrag von `blocklist.category`); dazu
    fehlende Tabellen und Indizes aus Stufe 1 (ohne die Einträge der Ignorierliste). Liefert ("vorhanden" | "neu" |
    "übernommen" | "nachgetragen", nachgetragene Spalten)."""
    if v.execute("SELECT 1 FROM appkern_schema WHERE baustein=?", (BAUSTEIN,)).fetchone():
        return "vorhanden", ()
    if not v.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='stations'").fetchone():
        _fremd_pruefen(v)
        return "neu", ()
    nachgetragen: list[str] = []
    for tabelle, spalte, festlegung in NACHTRAEGE:
        vorhanden = _spalten(v, tabelle)
        if vorhanden and spalte not in vorhanden:
            v.execute(f"ALTER TABLE {tabelle} ADD COLUMN {spalte} {festlegung}")
            nachgetragen.append(f"{tabelle}.{spalte}")
            if (tabelle, spalte) == ("blocklist", "category"):
                v.execute("UPDATE blocklist SET category = 'ad' WHERE reason LIKE 'ad:%'")
                v.execute("""UPDATE blocklist SET category = 'filter'
                             WHERE category = 'manual'
                             AND (reason LIKE '%language:%' OR reason LIKE '%country:%'
                                  OR reason LIKE '%tag:%' OR reason LIKE '%votes<%')""")
    vorher = {z[0] for z in v.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'index')")}
    for satz in _anlegen_saetze():
        v.execute(satz)
    dazu = {z[0] for z in v.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'index')")} - vorher
    nachgetragen += sorted(dazu)
    v.execute("INSERT INTO appkern_schema (baustein, stufe) VALUES (?, 1)", (BAUSTEIN,))
    return ("nachgetragen" if nachgetragen else "übernommen"), tuple(nachgetragen)


def _fremd_pruefen(v: sqlite3.Connection) -> None:
    """Tabellen ohne Senderliste und ohne Stufe: das ist keine Datenbank des RadioHub."""
    if v.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='stations'").fetchone():
        return
    if v.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
                 "AND name != 'appkern_schema'").fetchone():
        raise FremderBestand("Tabellen vorhanden, aber keine Senderliste: keine Datenbank des RadioHub")


def _vorab_pruefen(pfad: Path) -> None:
    """Vor dem Öffnen, nur lesend: eine fremde Datei bekommt nicht einmal die Tabelle der Stufen."""
    if not pfad.is_file() or pfad.stat().st_size == 0:
        return
    v = sqlite3.connect(f"{pfad.resolve().as_uri()}?mode=ro", uri=True)
    try:
        if not v.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='appkern_schema'").fetchone():
            _fremd_pruefen(v)
    finally:
        v.close()


def _anlegen_saetze() -> list[str]:
    """Die Sätze von Stufe 1, die nur anlegen, was fehlt (ohne Einträge)."""
    saetze, puffer = [], ""
    for zeile in STUFE_1.splitlines(keepends=True):
        puffer += zeile
        if sqlite3.complete_statement(puffer):
            satz = puffer.strip()
            if satz.upper().startswith("CREATE"):
                saetze.append(satz)
            puffer = ""
    return saetze


async def einrichten(pfad: Path | str = DB_PATH) -> Einrichtung:
    """Bringt die Datenbank auf den Stand der Stufen (beim Start, vor jedem anderen Zugriff)."""
    _vorab_pruefen(Path(pfad))
    async with Datenbank(pfad) as db:
        bestand, nachgetragen = await db.transaktion(bestand_uebernehmen)
        stufe = await db.einrichten(BAUSTEIN, STUFEN)
    return Einrichtung(stufe, bestand, nachgetragen)


# ----- Datenbank des Appkerns für die Senderquelle --------------------------------------------------------------------

T = TypeVar("T")
_offen: Datenbank | None = None


async def oeffnen(pfad: Path | str = DB_PATH) -> Datenbank:
    """Öffnet die Datenbank des Radios für die Senderquelle (beim Start nach `einrichten`, in Werkzeugen selbst)."""
    global _offen
    if _offen is None:
        _offen = await Datenbank(pfad).oeffnen()
    return _offen


async def schliessen() -> None:
    global _offen
    if _offen is not None:
        await _offen.schliessen()
        _offen = None


def radio_db() -> Datenbank:
    if _offen is None:
        raise RuntimeError("Datenbank des Radios ist nicht geöffnet")
    return _offen


async def lesen(arbeit: Callable[[sqlite3.Connection], T]) -> T:
    """Mehrere Abfragen in einem Lesestand, in einer der Leseverbindungen (nur lesend). Offene Frage an den Appkern:
    `Datenbank` bietet das bisher nur intern an (`_lesen`); sobald es öffentlich ist, ruft diese eine Stelle es dort."""
    return await radio_db()._lesen(arbeit)


async def schreiben(arbeit: Callable[[sqlite3.Connection], T]) -> T:
    """`arbeit` in einer Transaktion über die schreibende Verbindung (alles oder nichts)."""
    return await radio_db().transaktion(arbeit)


# ----- Prüfen ----------------------------------------------------------------------------------------------------------

def datenbank_erreichbar() -> dict:
    """Leichte Probe für /health (alle 30 Sekunden vom Docker-Healthcheck): öffnet die Datenbank und fragt SELECT 1.
    Die volle Prüfung über die ganze Datei steht in datenbank_pruefen."""
    try:
        with db_session() as conn:
            conn.execute("SELECT 1").fetchone()
        return {"status": "healthy"}
    except Exception as e:
        return {"status": "error", "error": str(e)}


def datenbank_pruefen() -> dict:
    """Volle Prüfung (PRAGMA integrity_check über die ganze Datei, dauert bei der großen Datenbank lange) und WAL-Modus;
    nur auf ausdrücklichen Aufruf (GET /api/datenbank/pruefung)."""
    result = {
        "status": "healthy",
        "timestamp": datetime.now().isoformat()
    }
    try:
        with db_session() as conn:
            c = conn.cursor()
            c.execute("PRAGMA integrity_check")
            result["integrity"] = c.fetchone()[0] == "ok"
            c.execute("PRAGMA journal_mode")
            result["wal_mode"] = c.fetchone()[0] == "wal"
            if not result["integrity"]:
                result["status"] = "unhealthy"
    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)
    return result
