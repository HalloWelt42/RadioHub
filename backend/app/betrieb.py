"""Der Betrieb des RadioHub als Begleiter des Gerüsts (RAD-6): was die App beim Start, nach jedem Aufbau der Zugänge
und beim Beenden tut. Das Gerüst ruft `starten` nach Datenbank, Einstellungen, Protokoll und Zugängen, dann
`verbunden`; beim Beenden `stoppen`.

Start:
1. Einstellungen binden (Dienste lesen sie über `einstellungen.stand()`)
2. Datenbank des RadioHub auf den Stand der Stufen (`database.einrichten`; ein Bestand wird ohne Umbau übernommen) und
   für die Senderquelle öffnen; ist der Senderbestand noch nicht aufbereitet (erster Start mit Stufe 2), geschieht das
   gleich, sonst bei neuer Fassung des Bausteins als Auftrag; ohne einen einzigen Sender (frisch) startet gleich der
   Abgleich mit dem Senderverzeichnis
3. einmal: Werte der Tabelle config, die jetzt Einstellungen sind, übernehmen (`uebergang.config_uebernehmen`)
4. Ablage über den Zugang des Gerüsts zur Kellerwolke, verwaiste Aufnahmen bereinigen, Werbedomains, Podcast-Abruf
   alle `podcast_refresh_interval` Sekunden, liegengebliebene Aufnahmen nachträglich ablegen, Abgleich mit dem
   Senderverzeichnis jede Nacht zur Uhrzeit `abgleich_uhrzeit` (Auftrag `sender_abgleich`), ausgebliebene nachgeholt
5. Sichern der Archiv-Abos (RAD-175): ein Taktgeber reiht immer nur eine Folge ein (Auftrag `archiv_folge_sichern`),
   damit kein tagelanges Sichern die Warteschlange der Aufträge belegt

Was dabei geschieht, steht im Protokoll der App (Datenbank, Übertrag, Ablage, Abruf der Podcasts) und im Log.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

import httpx

from appkern.app import Begleiter, Geruest

from . import ablage as ablage_paket
from . import database, einstellungen, uebergang
from .ablage import AblageEinstellungen, AblageFehler
from .config import DB_PATH, VERSION, get_arbeit_dir
from .services import buffer_manager, hls_buffer, podcast_service, rec_manager, timeshift_buffer
from .services import anhaengen
from .services.aktualisierung import aktualisierung
from .services.messung import messung
from .services.ad_detector import seed_domain_blacklist
from .services.archivsicherung import archivsicherung
from .services.aufnahmen import aufnahmen
from .services.musik import bestand as musikbestand
from .services.musik import liedtext as musikliedtext
from .services.musik import aehnlich as musikaehnlich
from .services.musik import gehoert as liedhoeren
from .services.musik import export as musikexport
from .services.musik import abgleich as musikabgleich
from .services.musik import pruefung as musikpruefung
from .services.musik import netzbilder as musiknetzbilder
from .services.empfang import empfaenge, mitschnitte_raeumen
from .services.folgentranskript import folgentranskripte
from .services.folgenvertonung import folgenvertonung
from .services.mitlesen import mitleser
from .services.mitschrift import Mitschriften
from .services import lernliste, propagandafilter, uebersetzerstimme, zeitstimmen
from .services.vertonungsdienst import Vertonungsdienst
from .services.senderquelle import abgleich, dienst as senderquelle

log = logging.getLogger("radiohub.betrieb")

ERSTER_ABRUF_S = 60
NACHHOLEN_ERST_S = 120       # erster Blick nach einem ausgebliebenen Abgleich
LERNLISTE_ERST_S, LERNLISTE_ALLE_S = 300, 6 * 3600
AKTUALISIERUNG_ALLE_S = 600
LERNLISTE_RUHE_S = 60          # nach einem Anstoß (neu gehörter Sender) so lange warten, dann weitergeben (RAD-165)


def naechster_lauf(uhrzeit: str, ab: datetime) -> datetime | None:
    """Nächster Zeitpunkt zur Uhrzeit "HH:MM" nach `ab`; None ohne Uhrzeit."""
    if not uhrzeit:
        return None
    stunde, minute = (int(x) for x in uhrzeit.split(":"))
    lauf = ab.replace(hour=stunde, minute=minute, second=0, microsecond=0)
    return lauf if lauf > ab else lauf + timedelta(days=1)


#: so lange wartet das Beenden auf den Feinschnitt einer eben beendeten Aufnahme
FEINSCHNITT_BEIM_ENDE_S = 6.0


class Radiobetrieb(Begleiter):
    def __init__(self, geruest: Geruest, transport: httpx.AsyncBaseTransport | None = None) -> None:
        """`transport` nur für Tests (Senderverzeichnis nachgestellt)."""
        self.geruest = geruest
        self.datenbank: database.Einrichtung | None = None
        self.datenbank_fehler: str | None = None      # /health meldet ihn
        self._aufgaben: list[asyncio.Task] = []
        geruest.auftraege.anmelden(*abgleich.arten(abgleich.client_fabrik(transport)), folgentranskripte.art(),
                                   folgenvertonung.art(), archivsicherung.art(), *musiknetzbilder.arten(), *musikabgleich.arten(),
                                   liedhoeren.art(), musikexport.art())

    async def _eintragen(self, ereignis: str, text: str, stufe: str = "info") -> None:
        (log.warning if stufe != "info" else log.info)("%s: %s", ereignis, text)
        await self.geruest.protokoll.eintragen(ereignis, text, stufe=stufe)

    async def _melden_warnung(self, ereignis: str, text: str) -> None:
        await self._eintragen(ereignis, text, "warnung")

    async def starten(self) -> None:
        einstellungen.binden(self.geruest.einstellungen)
        self.geruest.einstellungen.anbieten("zeitstimme", lambda: zeitstimmen.angebot(self.geruest.verbund))
        self.geruest.einstellungen.anbieten("uebersetzerstimme", lambda: zeitstimmen.angebot(self.geruest.verbund))
        self.geruest.einstellungen.anbieten("podcast_stimme", lambda: zeitstimmen.angebot_folgen(self.geruest.verbund))
        self.geruest.einstellungen.anbieten("podcast_hoerdienst", self.geruest.leitstelle_angebot("hoeren"))
        self.geruest.einstellungen.anbieten("transkription_app", self.geruest.kellerwolke_apps_angebot())
        self.geruest.einstellungen.anbieten("mitlesen_hoerdienst", self.geruest.leitstelle_angebot("hoeren"))
        self.geruest.einstellungen.anbieten("mitlesen_modell", self.geruest.leitstelle_angebot("uebersetzen"))
        self.geruest.einstellungen.anbieten("musik_aehnlich_modell", self.geruest.leitstelle_angebot("einbettung"))
        self.geruest.einstellungen.anbieten("musik_hoerdienst", self.geruest.leitstelle_angebot("hoeren"))
        self.geruest.einstellungen.anbieten("musik_textmodell", self.geruest.leitstelle_angebot("text"))
        self.geruest.einstellungen.regel(einstellungen.regeln_pruefen)
        try:
            self.datenbank = await database.einrichten(DB_PATH)
        except Exception as f:  # noqa: BLE001 - ohne Datenbank läuft nichts; /health und Protokoll sagen es
            self.datenbank_fehler = f"{type(f).__name__}: {f}"
            await self._eintragen("radio.datenbank", f"Datenbank {DB_PATH} nicht eingerichtet: {self.datenbank_fehler}",
                                  "fehler")
            raise
        await self._eintragen("radio.datenbank", f"{DB_PATH.name}: {self.datenbank.satz()}")
        await database.oeffnen(DB_PATH)
        await self._config_uebernehmen()
        await self._senderbestand_pruefen()
        self._ablage_einrichten()
        musiknetzbilder.netz = podcast_service.netz
        musikliedtext.dienst_von = lambda: (musikliedtext.Liedtextdienst(a) if (a := einstellungen.stand().liedtext_dienst.strip())
                                            else None)
        musikaehnlich.leitstelle = lambda: self.geruest.leitstelle
        liedhoeren.leitstelle = lambda: self.geruest.leitstelle
        musikaehnlich.modell = lambda: einstellungen.stand().musik_aehnlich_modell
        musikaehnlich.ki_an = lambda: einstellungen.stand().musik_aehnlich_ki
        mitleser.leitstelle = lambda: self.geruest.leitstelle
        mitleser.hoerdienst = lambda: einstellungen.stand().mitlesen_hoerdienst
        mitleser.modell = lambda: einstellungen.stand().mitlesen_modell
        mitleser.nachfolger = empfaenge.von_sender
        mitleser.stimme = lambda text, sprache: uebersetzerstimme.sprechen(self.geruest.verbund, text, sprache)
        mitleser.stimme_da = uebersetzerstimme.eingerichtet
        mitleser.ziel_name = lambda k: einstellungen.SPRACHEN.get(k, k)
        folgentranskripte.folge = podcast_service.get_episode
        folgentranskripte.speichern = podcast_service.download_episode
        folgentranskripte.abruf = podcast_service.abrufen
        folgenvertonung.dienst = self._vertonungsdienst
        mitschriften = Mitschriften(lambda: get_arbeit_dir("mitlesen"), lambda text, stufe: self._eintragen("radio.mitlesen", text, stufe))
        mitleser.mitschriften = lambda: mitschriften if einstellungen.stand().mitlesen_ablegen else None
        rec_manager.melden = lambda ereignis, text: self._eintragen(ereignis, text, "warnung")
        rec_manager.startup()           # verwaiste Aufnahmen bereinigen (ihr Rest wird unten nachgeholt)
        mitschnitte_raeumen()           # Mitschnitte der Empfänge eines vorigen Laufs
        seed_domain_blacklist()         # Werbedomains der Erkennung
        aufnahmen.aufraeumen()          # alte Arbeitskopien
        if repariert := await asyncio.to_thread(musikbestand.namen_reparieren):   # falsch gelesene Zeichen (RAD-182)
            await self._eintragen("radio.musik", f"{repariert} Namen der Musik mit falsch gelesenen Zeichen gerichtet")
        if gerichtet := await asyncio.to_thread(musikbestand.alben_richten):   # Künstler ohne Titel tragen keine Alben
            await self._eintragen("radio.musik", f"{gerichtet} Alben von Künstlern ohne eigene Titel umgehängt")
        if vorgeschlagen := await asyncio.to_thread(musikpruefung.bestand_pruefen):   # nur Vorschläge, ändert nichts (RAD-182)
            await self._eintragen("radio.musik", f"{vorgeschlagen} neue Vorschläge zur Bereinigung der Musik")
        messung.lage = rec_manager.messlage
        self._aufgaben = [asyncio.create_task(messung.laufen(), name="messung"),
                          asyncio.create_task(self._podcasts_abrufen(), name="podcast-abruf"),
                          asyncio.create_task(self._liegengebliebene_ablegen(), name="aufnahmen-nachholen"),
                          asyncio.create_task(mitschriften.nachholen(), name="mitschriften-nachholen"),
                          asyncio.create_task(self._abgleich_planen(), name="abgleich-plan"),
                          asyncio.create_task(self._lernliste_weitergeben(), name="lernliste"),
                          asyncio.create_task(self._nachts_aktualisieren(), name="aktualisierung"),
                          asyncio.create_task(archivsicherung.takt(self.geruest.auftraege, self._melden_warnung),
                                              name="archiv-sichern")]
        log.info("RadioHub %s gestartet, Daten in %s", VERSION, DB_PATH.parent)

    async def verbunden(self) -> None:
        """Nach jedem Aufbau der Zugänge (geänderte Kellerwolke): Ablage neu über den neuen Zugang."""
        ablage = self._ablage_einrichten()
        zustand = await ablage.zustand()
        await self._eintragen("radio.ablage", str(zustand.get("meldung") or ""),
                              "info" if zustand.get("verbunden") else "warnung")

    async def stoppen(self) -> None:
        for aufgabe in self._aufgaben:
            aufgabe.cancel()
        await asyncio.gather(*self._aufgaben, return_exceptions=True)
        self._aufgaben = []
        if rec_manager.active_session:
            await rec_manager.stop()
        try:                                # der letzte Abschnitt des Feinschnitts, solange das Beenden warten darf
            await asyncio.wait_for(asyncio.shield(rec_manager.feinschnitt_abwarten()), FEINSCHNITT_BEIM_ENDE_S)
        except asyncio.TimeoutError:
            log.warning("Feinschnitt beim Beenden nicht fertig: die groben Stücke bleiben")
        messung.schreiben()
        await buffer_manager.stop_buffering()
        await timeshift_buffer.stop_buffering()
        await hls_buffer.stop()
        await mitleser.beenden()
        await empfaenge.alle_beenden()
        await podcast_service.close()
        await ablage_paket.ablage().schliessen()
        await database.schliessen()
        einstellungen.binden(None)
        log.info("RadioHub %s gestoppt", VERSION)

    # --- Teile ----------------------------------------------------------------------------------------------------

    def _ablage_einrichten(self):
        return ablage_paket.starten(self.geruest.kellerwolke, AblageEinstellungen.aus(einstellungen.stand()))

    async def _config_uebernehmen(self) -> None:
        """Je Übertrag einmal: Werte der Tabelle config, die jetzt Einstellungen sind; danach merkt sich das Gerüst den
        Übertrag (Baustein in appkern_schema). Ein neuer Übertrag (RAD-11) läuft auch dort, wo der erste schon lief."""
        db = self.geruest.db
        for baustein, felder in einstellungen.UEBERTRAEGE:
            if await db.zeile("SELECT stufe FROM appkern_schema WHERE baustein=?", (baustein,)):
                continue
            uebernommen, uebergangen = await uebergang.config_uebernehmen(self.geruest.einstellungen, DB_PATH, felder,
                                                                          einstellungen.ZUSAMMEN)
            if uebernommen:
                await self._eintragen("radio.uebertrag", f"Aus der Tabelle config in die Einstellungen: {', '.join(uebernommen)}")
            for grund in uebergangen:
                await self._eintragen("radio.uebertrag", f"Nicht übernommen, es gilt die Vorgabe: {grund}", "warnung")
            await db.einrichten(baustein, [""])

    async def _senderbestand_pruefen(self) -> None:
        """Erster Start mit Stufe 2: Bestand gleich aufbereiten (ohne ihn kennt die Senderquelle keinen Sender). Eine
        neue Fassung des Bausteins oder ein abweichender Bestand: Auftrag, die bisherige Aufbereitung gilt so lange."""
        if await senderquelle.ohne_sender():
            self._aufgaben.append(asyncio.create_task(self._einreihen(abgleich.ART, "start"), name="erster-abgleich"))
            return
        grund = await senderquelle.aufbereitung_noetig()
        if grund == "leer":
            anzahl = await senderquelle.aufbereiten()
            await self._eintragen("radio.senderquelle", f"Senderbestand erstmals aufbereitet: {anzahl} Sender")
        elif grund:
            self._aufgaben.append(asyncio.create_task(self._einreihen(abgleich.ART_AUFBEREITEN, "start"),
                                                      name="aufbereiten"))

    async def _einreihen(self, art: str, anlass: str) -> None:
        await self.geruest.auftraege.gestartet.wait()
        eingabe = {"anlass": anlass} if art == abgleich.ART else None
        await self.geruest.auftraege.einreihen(art, eingabe, von="Zeitplan" if anlass == "zeitplan" else "RadioHub")

    def _vertonungsdienst(self) -> Vertonungsdienst | None:
        adresse = einstellungen.stand().vertonung_adresse.strip()
        schluessel = einstellungen.stand().kellerwolke_schluessel.get_secret_value().strip()
        return Vertonungsdienst(self.geruest.verbund, adresse) if adresse and schluessel else None

    async def _abgleich_planen(self) -> None:
        """Jede Nacht zur Uhrzeit der Einstellung abgleich_uhrzeit (leer: nie); eine geänderte Uhrzeit gilt ohne
        Neustart. Einen ausgebliebenen Abgleich meldet und holt der Plan nach (RAD-119)."""
        gemerkt, naechster = None, None
        nachholen_ab = datetime.now() + timedelta(seconds=NACHHOLEN_ERST_S)
        while True:
            uhrzeit = einstellungen.stand().abgleich_uhrzeit
            if uhrzeit != gemerkt:
                gemerkt, naechster = uhrzeit, naechster_lauf(uhrzeit, datetime.now())
            try:
                if naechster and datetime.now() >= naechster:
                    naechster = naechster_lauf(uhrzeit, datetime.now() + timedelta(minutes=1))
                    await self._einreihen(abgleich.ART, "zeitplan")
                elif datetime.now() >= nachholen_ab:
                    nachholen_ab = datetime.now() + abgleich.NACHHOLEN_ALLE
                    await self._abgleich_nachholen(uhrzeit)
            except Exception as f:  # noqa: BLE001 - der nächste Durchgang versucht es wieder
                await self._eintragen("radio.abgleich", f"Abgleich nicht eingereiht: {f}", "warnung")
            await asyncio.sleep(30)

    async def _abgleich_nachholen(self, uhrzeit: str) -> None:
        zuletzt = await senderquelle.abgleich_zuletzt()
        if not abgleich.ueberfaellig(zuletzt, uhrzeit, datetime.now(timezone.utc)):
            return
        await self._eintragen("radio.abgleich", "Nächtlicher Abgleich mit dem Senderverzeichnis ist ausgeblieben (letzter: "
                              f"{zuletzt or 'nie'}), er wird nachgeholt", "warnung")
        await self._einreihen(abgleich.ART, "nachholen")

    async def _nachts_aktualisieren(self) -> None:
        """Beauftragt nachts den Helfer (RAD-199), wenn eine neue Version da ist und weder aufgenommen noch gehört wird"""
        while True:
            await asyncio.sleep(AKTUALISIERUNG_ALLE_S)
            beschaeftigt = bool(rec_manager.get_status().get("recording")) or hls_buffer.is_active()
            try:
                if await aktualisierung.nachts(datetime.now().hour, beschaeftigt):
                    await self._eintragen("radio.aktualisierung", "Neue Version da, Aktualisierung beauftragt")
            except Exception as f:  # noqa: BLE001 - der nächste Durchgang versucht es wieder
                await self._eintragen("radio.aktualisierung", f"Aktualisierung nicht beauftragt: {f}", "warnung")

    async def _lernliste_weitergeben(self) -> None:
        """Alle paar Stunden und kurz nachdem ein Sender zum ersten Mal gehört wurde (RAD-165): was man hört und was dazu passt,
        an den Lernlauf des Propaganda-Filters (HELF-256)."""
        anstoss = lernliste.anstoss_bereiten()
        await asyncio.sleep(LERNLISTE_ERST_S)
        while True:
            anstoss.clear()
            if propagandafilter.FilterEinstellungen.jetzt().eingerichtet:
                try:
                    log.info("Lernlauf: %d Sender zur Wahl", await lernliste.weitergeben())
                except Exception as f:  # noqa: BLE001 - der nächste Durchgang versucht es wieder
                    log.info("Lernlauf: Liste nicht weitergegeben (%s)", f)
            try:
                await asyncio.wait_for(anstoss.wait(), LERNLISTE_ALLE_S)
                await asyncio.sleep(LERNLISTE_RUHE_S)
            except TimeoutError:
                pass

    async def _podcasts_abrufen(self) -> None:
        """Abruf der Feeds aller Abos im eingestellten Abstand (erster Abruf eine Minute nach dem Start)."""
        podcast_service.set_next_refresh(datetime.now() + timedelta(seconds=ERSTER_ABRUF_S))
        await asyncio.sleep(ERSTER_ABRUF_S)
        while True:
            if podcast_service.auto_refresh_enabled:
                try:
                    ergebnis = await podcast_service.refresh_all()
                    await self._eintragen("radio.podcasts", f"{ergebnis.get('refreshed', 0)} von {ergebnis.get('total', 0)} "
                                          f"Feeds abgerufen, {ergebnis.get('new_episodes', 0)} neue Folgen")
                except Exception as f:  # noqa: BLE001 - der nächste Abruf versucht es wieder
                    await self._eintragen("radio.podcasts", f"Abruf fehlgeschlagen: {f}", "warnung")
            podcast_service.reset_refresh_timer()
            await asyncio.sleep(podcast_service.refresh_interval)

    async def _liegengebliebene_ablegen(self) -> None:
        """Aufnahmen, die ein Neustart oder eine fehlende Ablage im Arbeitsordner gelassen hat, nachträglich ablegen."""
        try:
            anzahl = await aufnahmen.liegengebliebene_ablegen()
            if anzahl:
                await self._eintragen("radio.ablage", f"{anzahl} liegengebliebene Stücke nachträglich abgelegt")
            await anhaengen.nachholen()
        except AblageFehler as f:
            await self._eintragen("radio.ablage", f"Nachholen nicht möglich: {f}", "warnung")
