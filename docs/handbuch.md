---
zweck: "Internetradio, Podcasts, Aufnahmen und Wecker im HiFi-Look: Senderverzeichnis mit Schnellfiltern, Ausschlussregeln und Favoriten, Zeitversatz, Aufnahmen mit Schnitt, Podcast-Abos, Weckeransicht mit Zeitansage am Telefon; Aufnahmen und Folgen liegen in der Kellerwolke."
geraet: [pi]
abhaengigkeiten: [kellerwolke]
daten:
  - "Pi: `{{wurzel}}/data/radiohub.db` (Sender mit Aufbereitung, Favoriten, Ausschlussregeln, Einzelsperren und Freigaben, Index der Aufnahmen, Abos und Folgen, Wecker, Stand der Oberfläche), `{{wurzel}}/data/appkern/radiohub.sqlite` (Einstellungen, Protokoll, Aufträge des Appkerns), `{{wurzel}}/data/cache` (Senderlogos, Zwischenstände, Arbeitsordner laufender Aufnahmen und Downloads), `{{wurzel}}/data/storage.json` (Speicherzonen)"
  - "Kellerwolke, Ordner `Apps/RadioHub`: Aufnahmen mit Titelliste und Wellenform, heruntergeladene Podcast-Folgen, Mitgelesenes (Ton, Übersetzung, Transkript), Bausteine der Zeitansage"
sicherung:
  - "nach der Regel des Appkerns eine Kopie von `radiohub.db` nach `{{wurzel}}/sicherungen` und eine der Datenbank des Gerüsts nach `{{wurzel}}/sicherungen/appkern`: regelmäßig von der App (Vorgabe alle 7 Tage) und vor jedem Ausrollen (nur wenn die jüngste älter als 24 Stunden ist und sich etwas geändert hat, höchstens drei je Datenbank)"
  - "Aufnahmen, Folgen und Bausteine hängen an der Sicherung der Kellerwolke"
schluessel_orte:
  - "Pi: `{{wurzel}}/.env`, Modus 0600: App-Schlüssel und Adresse der Kellerwolke als feste Einstellungen (RADIOHUB_FEST_KELLERWOLKE_SCHLUESSEL und _ADRESSE, vom Ausrollen), Schlüssel und Adresse der Leitstelle (RADIOHUB_FEST_LEITSTELLE_SCHLUESSEL und _ADRESSE, ebenso), dazu Adressen der Kellerwolke und der Vertonung, Zertifikatsstelle, Kennung der Zeit-Stimme"
  - "Pi: `{{wurzel}}/data/kellerwolke.schluessel`, Modus 0600: der App-Schlüssel von vor RAD-6; gilt nur noch, solange die .env keinen festen hat"
  - "Pi: `{{wurzel}}/zertifikate/`, Blattzertifikat mit Schlüssel aus der Hausstelle (vom Ausrollen)"
einrichten: einrichten.sh
stand: 1fc2070
---

# RadioHub

## Zweck

RadioHub ist das Radio des Hauses, Fassung {{fassung}}: tausende Sender aus dem Senderverzeichnis (jede Nacht
abgeglichen, Sprachen, Genres, Qualität und Varianten aufbereitet) mit Suche, Schnellfiltern,
Ausschlussregeln, die auch für neue Sender gelten (mit Grund je ausgeblendetem Sender) und Favoriten, Zeitversatz (zurückspulen im laufenden Sender), Aufnahmen von Hand oder nach Zeitplan mit
Schnitt in der Wellenform, Podcast-Abos zum Hören und Herunterladen. Am Telefon gibt es eine eigene Ansicht (der
große Spieler liegt auf einem Farbschein aus dem Logo, die Bedienung darauf aus Glas) und quer
gelegt die Weckeransicht für den Nachttisch mit Wecker, Sonnenband und Zeitansage. Aufnahmen und heruntergeladene
Folgen liegen in der [[Kellerwolke]]; RadioHub hält lokal nur die Datenbank und Zwischenstände.

Erreichbar über HTTPS am eigenen Vorschaltdienst auf Port {{port:ziel/vorne}} des Pi und im Heimnetz unter
`radio.<Rufname des Pi>.lan` über den [[Vorbau]]. Die frühere Adresse ohne TLS ({{adresse}}) leitet der Vorbau auf
HTTPS um. Die App (Backend auf dem Gerüst des [[Appkern]], liefert die Oberfläche selbst aus) ist nur im eigenen Netz
der Container erreichbar. Angemeldet wird mit dem Konto der [[Kellerwolke]], dem der App-Schlüssel gehört; Telefone
koppelt man einmal mit einem Code aus der Kellerwolke. Architektur und harte Regeln stehen in `docs/ARCHITEKTUR.md`,
der Plan der Überarbeitung liegt nur lokal in `docs/umbau/PLAN.md` (Pläne und Entwürfe gehören nicht ins Repo).

Radio bedienen: am Rechner stehen links die Schnellfilter (oben fest das Gerät mit Nur Favoriten, Erreichbare und
Beliebtheit, darunter Länder, Genres, Qualität, Codec und Bitrate mit der Mindestbitrate, eigene Bewertung und Kategorien
mit Zahlen; lange Gruppen zeigen die häufigsten sechs und "Alle zeigen"); unter 1100 Pixeln
fährt die Leiste über den Knopf Filter ein. Alle Schnellfilter, Suche und Sortierung stehen in der Adresse
(`/radio?land=DE&genre=Rock&sort=name`, ein aufgeklappter Sender als `/radio/<Kennung>?...`), Neuladen und Lesezeichen
behalten sie; frühere Adressen `/radio/search/<Suche>` gelten weiter. Das leere Suchfeld klappt die letzten zehn Suchen
auf (auch bei Aufnahmen und Podcasts); ein Tipp wählt eine, auch in Safari, und am Telefon geht danach die Tastatur weg
(RAD-155). Der Knopf mit dem durchgestrichenen Auge blendet einen einzelnen Sender aus
und bietet Rückgängig, nichts anderes startet. Am Telefon dieselben Filter als Blatt von unten. Schickt ein Sender im Titel Zusatzdaten mit (etwa
text="..." song_spot="..." length="..."), zeigen Anzeige, Puffer und Aufnahmen nur Künstler und Titel (RAD-164). Dauerhafte Ausschlüsse
nur unter Einstellungen > Radio: Ausschlussregeln (erst Vorschau, dann anlegen, danach Rückgängig; Entfernen nennt
vorher die Folgen), Ausgeblendete Sender (Grund je Sender, Freigeben), Länder der Seitenleiste (blendet nichts aus),
Werbeerkennung, Senderverzeichnis (letzter Abgleich, Uhrzeit, Jetzt abgleichen) und Kategorien.
Die Fokus-Taste der Spielerleiste (Fadenkreuz, blaues Licht heißt ein, gemerkt im Gerät): ein springt zum laufenden
Sender, klappt ihn auf und folgt ihm bei jedem Wechsel (Weiter, Zurück, neuer Sender), dazwischen rollt man frei; aus
rollt nur frei. Wird der aufgeklappte Sender ausgeblendet, rückt der nächste der Reihe nach. Ein ausgeblendeter Favorit bleibt
gedämpft mit dem Hinweis "ausgeblendet, Favorit" stehen; das Auge blendet ihn wieder ein, ohne Stern verschwindet er.
Basic merkt sich die Sprache (Deutsch oder Englisch) je Gerät unter Einstellungen > Allgemein; ohne Wahl gilt die des
Browsers.

Werbung im Radio (RAD-33): viele Sender kündigen Werbung in ihren Sendedaten an, oft mit der Länge auf die Millisekunde;
das Ende sitzt an der Stille danach. Ist "Angekündigte Werbung überspringen" an (Einstellungen > Radio >
Werbeerkennung, für alle Sender, je Sender abschaltbar im Steckbrief), spielt RadioHub einen Sender von Anfang an aus
dem Zeitversatz (eine Verbindung zum Sender, sonst gehörte die erkannte Werbung zu einem anderen Ton): einen Spot beim
Verbinden spielt es nicht, die Wiedergabe beginnt danach (Hinweis mit Restzeit und "Trotzdem hören"); im Zeitversatz
springt es über Werbung ("Zurück und anhören"), live schaltet es stumm, bis sie vorbei ist ("Ton an"). Solange
Werbung nicht zu hören ist, steht die Kanzel in Bernstein auf WERBUNG; die Stellen stehen bernsteinfarben auf dem
Balken des Zeitversatzes. Ein Sender mit einem einzigen gefundenen Spot trägt in der Liste die Marke "Werbung". Woran
Werbung in den Sendedaten zu erkennen ist, steht als Regeln in `backend/app/sendewerbung/angaben.toml`. Start und Sprung
gehen nie näher an die Kante des Puffers als "live" (8 s, RAD-142): nach einem Spot beginnt die Wiedergabe, sobald sein Ende
so weit zurückliegt, vorher zählt die Restzeit; ist das Ende einer Werbung noch nicht erreichbar, geht es stumm hindurch. Manche Sender
spielen beim Verbinden je Hörer einen Vorlauf ein und nennen dabei als Titel nur ihren Namen (RAD-47); er zählt als
Werbung beim Verbinden, wenn an seinem Ende eine Stille liegt, sonst war es nur ein später gemeldeter Titel.

Ein aufgeklappter Sender (RAD-35) zeigt drei schmale Spalten: den Steckbrief (Läuft, Stream mit Kopieren und eigener
Adresse, Codec, Homepage, Sprache, Ort, Prüfung, Titel pünktlich oder ungenau; Erklärungen als Tooltip am Info-Zeichen),
die Werbung (Werbende nach Häufigkeit, aufklappbar bis zu den einzelnen Spots, Schalter Überspringen und das Ergebnis
der Prüfung) und die eigene Einschätzung. Dort steht nur, was gewählt ist; ein Klick auf das x wählt ab, das Plus
öffnet die Tafel mit Bewertung, Markierungen und Kategorien. Werbelisten ab sechs Einträgen rollen in sich und zeigen
höchstens die 40 häufigsten.

Podcasts am Rechner (wie die Radioseite): links oben die Wahl Alle, Ungehört oder Gespeichert, darunter die Abos mit
der Zahl ungehörter Folgen. Ein Klick wählt ein Abo, noch einmal alle; mit Befehls- oder Strg-Taste mehrere. Die Nadel
heftet ein Abo oben an; die Reihenfolge ändert Ziehen am Griff (ein gestrichelter Platzhalter zeigt, wo es landet).
Neue Podcasts über "Abonnieren" oben in der Werkzeugleiste (Suche im Verzeichnis oder die Adresse eines Feeds). Ist die Liste der Folgen leer, sagt
sie warum, und ein Klick auf den Hinweis führt weiter (RAD-149): ohne Abos zur Suche, sonst Suche leeren, alle Folgen oder alle
Abos; antwortet kein Feed, steht der Grund da. In Basic stehen Podcasts, deren Server den Browser nicht laden lässt, blass mit
"Nur in RadioHub PRO" in der Suche, ein Feed hat 20 s Zeit. Oben
Zählwerk, Suche in Titeln und Beschreibungen, Sortierung (jedes Abo merkt sich seine) und Aktualisieren. Ein
gewähltes Abo zeigt seinen Kopf mit "Neue speichern", Aktualisieren, "Alle speichern" mit Fortschritt, Oben anheften
und Abbestellen (mit Rückgängig). Je Folge: hören; Speichern legt sie in der Kellerwolke ab (Podcasts/<Abo>/),
Herunterladen lädt sie als Datei auf das Gerät, das gerade bedient; eine gespeicherte löschen fragt vorher und nennt
die Datei, die in den Papierkorb geht; als gehört setzen; Details. Eine Folge hört an der gemerkten Stelle weiter; eine zu
Ende gehörte (oder in den letzten zehn Sekunden angehaltene) beginnt wieder von vorn (RAD-158). Gehört ist nur ein
Merkzeichen: Haken setzen oder entfernen lässt die Stelle stehen, Weiter ab bleibt, Von vorn ebenso (RAD-162). Die Liste zeigt jeden
neuen Stand sofort, ohne die Seite neu aufzurufen: die beim Hören gemerkte Stelle, gehört am Ende und den Haken, samt der
Zahl ungehörter Folgen am Abo (RAD-163). Die Zeile einer Folge und eines
Senders zeigt nur, solange sie hörbar läuft, den Lautsprecher; angehalten, gestoppt oder zu Ende wieder die
Abspieltaste. Startet eine Folge nicht, steht sie auf Pause (Browser verlangt einen Tipp) oder es kommt eine Meldung
(Datei fehlt, Format geht nicht), nie ein Pause, hinter dem nichts läuft (RAD-159). Spielt eine Folge, hat die Abspielleiste statt der
Bitrate eine Drehwahl für das Tempo; die Fokus-Taste folgt auch der laufenden Folge. Bei Titeln einer Aufnahme öffnet sie die
Aufnahme und rollt zum laufenden Titel, bei einer Datei der Kellerwolke öffnet sie deren Ordner (RAD-140). Zurück geht bei
Titeln an den Anfang, kurz nach dem Anfang zum vorherigen; Vor und Zurück folgen der Reihenfolge (rückwärts, Schleife,
Zufall) und sind gesperrt, wo es keinen Nachbarn gibt. Der Hinweis jeder Taste sagt, was sie jetzt bewirkt.

Werbung am Klang (HELF-256): ist der Propaganda-Filter eingerichtet, geht der laufende Ton eines Senders (MP3, AAC) in
Stücken an ihn; erkennt er einen bekannten Spot, der an diesem Sender gefiltert wird, entsteht eine Werbestelle wie aus
den Sendedaten. Angekündigte Spots bekommt der Filter als Ausschnitt, damit er sie auch ohne Ankündigung wiedererkennt.
Ist der Filter fort, ruht nur das Erkennen; Gefundenes wirkt weiter. Für den Lernlauf des Filters stellt RadioHub alle
sechs Stunden die Senderliste zusammen: was man hört (Tabelle hoerverlauf, 60 Tage), die Favoriten, ähnliche Sender nach
Genre, Sprache und Land und die bekanntesten der eigenen Länder; ausgeblendete Sender kommen nie hinein. Ein Sender, den
man zum ersten Mal eine Minute lang hört, geht nach einer weiteren Minute mit der Liste an den Filter, nicht erst beim
nächsten Takt; und was man hört, wertet der Filter danach selbst wie einen Mitschnitt des Lernlaufs aus (Mitlernen beim
Hören, ab zwei Minuten, RAD-165).
Einstellungen > Radio > Werbefilter zeigt, was der Filter kennt: gefundene Spots anhören und "Filtern" (wirkt bei den
Sendern, an denen sie liefen) oder "Verwerfen" (kommt nie wieder), den Lernlauf mit Schalter, Zeitfenster, laufenden
Sendern und letzten Nächten, und je Sender den Grund, aus dem er gehört wird, mit Schalter.

Live mitlesen (RAD-129, Pro): im aufgeklappten Sender links neben Werbung (Symbol CC); spielt er noch nicht, startet die
Taste ihn. An blendet
den Steckbrief mit einem Textfeld über, das mitschreibt, was gesprochen wird: es beginnt bis zu 90 Sekunden zurück im Puffer,
sammelt Stücke von 15 bis 30 Sekunden (geschnitten an der leisesten Stelle) und zeigt Absätze aus ganzen Sätzen. Das Feld
läuft mit, bis man nach oben rollt oder "Mitlaufen" ausschaltet; Kopieren nimmt die Auswahl oder alles. Spricht der Sender
laut seinem Sprachlabel eine andere Sprache als die Oberfläche, steht die Übersetzung oben und das Original klein darunter,
mit Schalter; ohne eindeutiges Label erkennt der Hördienst die Sprache. Aus beendet auch die Arbeit am Server, ebenso wenn
das Radio endet oder zweieinhalb Minuten niemand liest; startet der Sender nur neu, geht es dort weiter. Hören und Übersetzen rechnet die Leitstelle (Einstellungen > Dienste); ohne
Leitstelle fehlt die Taste. Übersprungene Werbung wird nicht mitgeschrieben.

Übersetzer (RAD-130): im Mitlesefeld eines fremdsprachigen Senders spricht die Zeitstimme die übersetzten Absätze, sobald zwei
davon fertig sind (Vertonung; die Stimme wählt man im Feld, ohne Wahl die Zeitstimme). Gedolmetscht wird knapp, jeder
Absatz dauert etwa so lange wie im Original. Vom Einschalten bis zum Ausschalten ist der Sender stumm, auch während die
Stimme auf den nächsten Absatz wartet; er läuft weiter, Puffer und Aufnahme bleiben unverändert. Der Text folgt der
gesprochenen Stelle (ohne Übersetzer dem neuesten Text); wer selbst rollt, bleibt dort, bis "Mitlaufen" ihn zurückholt. Staut
sich etwas, spricht sie schneller (höchstens 1,4-fach) und lässt notfalls die ältesten Absätze aus. Pause am Radio hält sie
an, die Lautstärke ist die des Radios. Feste Stimmen rechnen schneller als private (geklonte): kommt der Text deutlich
schneller, als die Stimme fertig wird, ist eine feste Stimme die bessere Wahl.
Solange der Übersetzer spricht, gilt das Übersetzen in der [[Leitstelle]] als wichtig (Entscheidung des Nutzers, 23.11.2026): es wartet
nicht auf den Nachlauf der Sprachausgabe. Nur Mitlesen gilt als gewöhnliche Arbeit.

Nach dem Ausschalten spielt der Sender sofort weiter; hat das Telefon ihn unter der Stimme angehalten oder steht er nach
zweieinhalb Sekunden noch, setzt die Wiedergabe neu an. Starten und Beenden des Zeitversatzes laufen am Server nacheinander
(`POST /api/hls/stop?sid=` beendet nur diese Sitzung, von mehreren wartenden Starts läuft der jüngste). Lädt das Abspielpaket
dasselbe Tonstück in einer Schleife, ruht es kurz und setzt notfalls neu an (`src/lib/stueckwache.js`).

Ablage beim Mitlesen (RAD-131): nach jedem Ende liegt in der Kellerwolke unter `Mitlesen/<Sender>/` der gehörte Ton des
Senders (`<Datum> <Uhrzeit>.mp3`), daneben als Begleitdateien die gesprochene Übersetzung (`.sprache.mp3`, wenn der
Übersetzer lief) und das Transkript mit Zeiten und Übersetzung (`.transkript.json`, Format der [[Transkription]]). Die Stimme
liegt am Stück, ihre Stellen stehen im Transkript. Bis dahin wächst alles im Arbeitsordner `arbeit/mitlesen`; nach einem
Neustart oder ohne Kellerwolke wird nachgeholt, das Protokoll sagt es (radio.mitlesen). Abschalten: Einstellungen > Dienste.

Mitlesen am Telefon (RAD-133): die Taste Mitlesen steht beim laufenden Sender in der Liste und im großen Spieler. Das Feld
nimmt den Platz der Liste ein, zwischen Suche und Spielerleiste, und rollt nur in sich; oben kleine Tasten (Mitlaufen,
Richtung, Übersetzer, Stimme, Kopieren). Das Kreuz führt zurück zur Liste und lässt das Mitlesen laufen, Mitlesen aus
beendet es.

Aufnahmen am Telefon (RAD-134): eine geöffnete Aufnahme zeigt Angaben (Datum, Art, Titel, Länge, Größe, Aussetzer), Hören,
Laden (Titel als ZIP, eine Datei, jeder Titel einzeln), Ordner und Löschen mit Rückfrage. Läuft sie, stehen Spielerleiste und
großer Spieler wie bei Folgen: Position, Spulen, Titel vor und zurück, auch am Sperrbildschirm. Übergabe: das empfangende Gerät
holt sich die Titelreihe selbst; am Rechner springt die Ansicht zur Quelle, das Telefon öffnet den großen Spieler, und wer
abgibt, steuert vom Telefon aus weiter.

Titel speichern (RAD-132): ein Titel, dessen beide Grenzen im Puffer liegen, lässt sich mit einem Klick als eigene Aufnahme
sichern, auch während eine Aufnahme läuft: im Hinweis über der Spur der Kanzel, mit einem Klick auf den Titel in der
Zeitleiste der Großansicht (Doppelklick springt weiterhin hin) oder der Taste in seiner Zeile; am Telefon mit der Taste je
Titel im Puffer, ein Tipp auf den Balken klappt ihn auf. Gespeicherte tragen einen Haken; nach dem Löschen der Aufnahme
geht es wieder. Der laufende Titel und der erste, vorn abgeschnittene, lassen sich so nicht sichern (dafür Aufnahme, Bereich).

Transkripte der Folgen (RAD-22): die Taste Transkript in den Details einer Folge (am Telefon im großen Spieler) blendet alles
andere aus und zeigt den Text; spielt die Folge, läuft er mit, ein Klick auf die Zeit springt hin. Bringt der Feed ein Transkript
mit (VTT, SRT, JSON), gilt das; sonst entsteht der Text beim Öffnen von selbst: RadioHub speichert die Folge in der Kellerwolke
und gibt sie der [[Transkription]]. Der Auftrag wartet nach einem Neustart weiter; das Ergebnis liegt als `.transkript.json` neben der
Folge und geht dem des Feeds vor. Die Suche der Folgen findet den Text.

Folgen in einer anderen Sprache (RAD-26, RAD-138): eine einzige Taste (Deutsch) im Transkript. Beim ersten Mal gibt RadioHub Ton und
Text dem Dienst der [[Vertonung]]; sie übersetzt und spricht zeitgenau. Der übersetzte Text erscheint, sobald er da ist, der Ton
schaltet um, wenn er fertig ist. Danach wechselt die Taste jederzeit zwischen Fassung und Original, an derselben Stelle und für alle
Geräte; Ausschalten bricht nichts ab (das geht unter Aufträge). In der Kellerwolke liegen Original, Fassung
(`.de.sprache.m4a`) und beide Texte (`.transkript.json`, `.de.transkript.json`) beieinander. Löschen nennt vorher jede Datei und legt alle
zusammen in den Papierkorb. Wie transkribiert und vertont wird, steht unter Einstellungen > Dienste, "Transkription und Vertonung der
Podcast-Folgen": `podcast_hoersprache`, `podcast_sprecher`, `podcast_hoerdienst`, `podcast_sprache`, `podcast_stimme` (auch
Originalstimmen), `podcast_klang`. Das Symbol neben Kopieren lässt mit geänderten Voreinstellungen neu entstehen, was man gerade
sieht (Original: neu transkribieren, Fassung: neu vertonen); das bisherige wird eine frühere Version der Datei.

Neues der Abos (RAD-136): vor der Zahl ungehörter Folgen steht das Neue, grün die letzten 24 Stunden, gelb 7 Tage, blau 30 Tage;
am Abo und am Ordner die jüngste Stufe mit Neuem (3/53), bei "Alle Abos" alle drei (12/79/323/19320). Gezählt werden
ungehörte Folgen nach ihrer Erscheinungszeit (Ortszeit).

Endablage (RAD-135): Aufnahmen, Folgen, Mitgelesenes und Bausteine liegen in der [[Kellerwolke]], ihr Datenträger zählt; die
Aufnahmen und Einstellungen > Ablage zeigen dessen Platz (Kellerwolke ab 0.98). Lokal liegen nur Datenbank und Zwischenstände:
laufende Aufnahme, Puffer, Download, Mitlesen und Arbeitskopie beim Schneiden, bis sie abgelegt sind.

Werbung in Podcasts (RAD-32): die Details einer Folge zeigen ihre Werbestellen mit Herkunft. Sie kommen aus Kapiteln
des Feeds, deren Titel nach Werbung klingt, von Hand (beim Hören am Beginn und am Ende markieren) oder aus dem Vergleich
der Fassungen: viele Anbieter setzen Werbung erst beim Abruf ein, je Abruf andere. Für eine gespeicherte Folge
reicht RadioHub die Datei an den Propaganda-Filter (eigener Dienst am Mac, Einstellungen > Dienste > Propaganda-Filter),
der dieselbe Folge mehrmals neu holt (Vorgabe drei Fassungen), jede am Klang ausrichtet und auf 10 ms genau nennt, was
in der gespeicherten vorkommt, in einer anderen aber fehlt; aneinanderstoßende Spots werden ein Werbeplatz. Mehrere
Fassungen braucht es, weil an einem Platz oft mehrere Spots laufen und einer davon in einer Fassung zufällig gleich
sein kann. Die Zeiten gelten genau für diese Datei. "Werbung suchen" fragt alle Quellen, die für die Folge gehen, mit
Fortschritt; "Neue Folgen prüfen" im Kopf des Abos tut das von selbst nach dem Aktualisieren (nach dem Speichern neuer
Folgen, damit der Vergleich sie schon vorfindet). Beim Hören springt die Wiedergabe über die Stellen ("Überspringen" je
Abo), "Keine Werbung" verwirft eine Stelle (mit Rückgängig, eine neue Suche bringt sie nicht wieder), "Ohne Werbung
speichern" legt eine neue Datei ohne die Stellen neben das Original.

Archiv-Abos (RAD-175): Podcasts, deren Server abgeschaltet ist, gibt es oft noch im Webarchiv. Ein
Archiv-Abo liest Feed, Folgen und Cover nur noch von dort; die Originaladresse bleibt seine Kennung, ein bestehendes Abo
wird so umgewandelt, Hörstände, Kategorien und gespeicherte Folgen bleiben. Eine Oberfläche gibt es noch nicht, bedient
wird über die Schnittstelle: `POST /api/podcasts/archiv` mit `{"feed_url": "<Originaladresse>"}` sucht die
vollständigste Aufnahme des Feeds (die größte, nicht die neueste: spätere Aufnahmen toter Feeds sind oft fast leer),
legt die Folgen mit Titel und Datum des Originals an und ordnet jeder ihre Datei im Archiv zu; das dauert, weil das
Archiv langsam antwortet. Ein erneuter Aufruf sucht neu, Aktualisieren am Abo liest nur die gemerkte Aufnahme, der
regelmäßige Abruf lässt Archiv-Abos aus. Hören, Herunterladen, Ausschnitt und Datei holen den Ton aus dem Archiv; eine
Folge, die dort fehlt, meldet "Folge ist nicht im Archiv". `PUT /api/podcasts/<Abo>/archiv-sichern` mit `{"an": true}`
sichert alle Folgen in die Kellerwolke, älteste zuerst und immer nur eine als Auftrag ("Folge aus dem Archiv sichern"),
damit Transkripte und Vertonungen nicht warten. Ein Abruf setzt nach einem Abbruch fort, Größe und Dateikopf werden
geprüft. Liefert der Speicher eine verzeichnete Datei gerade nicht (dann antwortet es 404), kommt die Folge gleich mit
der nächsten Aufnahme derselben Datei wieder dran; sind alle einmal versucht, wartet sie wie bei einer Drosselung,
jedes Mal doppelt so lange, und die übrigen Folgen laufen weiter. Passt der Dateikopf nicht, wird der Ton erst
herausgeholt: die Art am Kopf gilt (etwa Ogg unter .mp3), MP3-Ton hinter Füllbytes oder in einer WAV-Hülle kommt ohne
Neukodierung heraus. Auch eine Datei ohne Ton, mit falscher Größe oder eine, die die Quelle verweigert, kommt mit
wachsender Wartezeit wieder dran; verloren ist eine Folge erst nach `archiv_versuche_bis_verloren` (Vorgabe 5) solchen
Versuchen. Scheitern mehrere Folgen hintereinander an einer Störung des ganzen Archivs (drosselt, fällt aus, schweigt), ruht
das Sichern und fragt in wachsenden Abständen mit einer kleinen Anfrage nach, bis das Archiv wieder antwortet; eine
einzelne fehlende Datei löst das nicht aus. Pausen, Wartezeiten und Lesefrist stehen unter Einstellungen >
Podcasts (`archiv_*`). `GET /api/podcasts/<Abo>/archiv` nennt den Stand: gesamt, im Archiv, gesichert, offen, später,
verloren, nächster Versuch und die laufende Folge. Wer eine gesicherte Folge löscht, während Sichern an ist, bekommt sie
wieder.

Schonendes Sichern für gewöhnliche Abos (RAD-194): Dieselbe Sicherung gibt es für jedes Abo mit einer Quelle, etwa das
Portal freie-radios.net mit rund 90.000 Beiträgen. `PUT /api/podcasts/<Abo>/archiv-sichern` mit `{"an": true,
"pause_s": 240}` trägt alle Folgen ein und holt sie von ihrer Adresse im Feed, älteste zuerst, eine nach der anderen;
nach jeder fertigen Folge wartet es `pause_s` Sekunden (hier 4 Minuten, also knapp 300 am Tag), mindestens aber
`archiv_pause_s`. Ohne `pause_s` bleibt die Pause, wie sie war; 0 heißt die allgemeine. Folgen, die das Aktualisieren
neu bringt, kommen von selbst dazu. Bei einer Störung fragt es die Quelle selbst nach (das erste Byte der zuletzt
gescheiterten Datei). "Neue speichern" lädt nur die Folgen, die ein Abruf neu bringt, nie den ganzen Bestand. Eine Datei, die das Archiv nicht hat, lässt sich übernehmen: `POST /api/podcasts/episodes/<Folge>/datei-uebernehmen`
mit der Datei als Körper und ihrem Namen im Kopf `X-Dateiname` (etwa `curl --data-binary @folge.mp3 -H 'X-Dateiname:
folge.mp3'`); geprüft und aufbereitet wird wie beim Sichern, abgelegt wie ein Download. Das geht für jede Folge, nicht nur im Archiv-Abo.
Manche Sendungen führen im Feed nur die letzten Folgen, die ganze Reihe aber offen auf ihrer Seite (RAD-176). Für solche
Seiten gibt es Seitenquellen: abonniert wird die Adresse der Seite, Abonnieren und Aktualisieren lesen dann die Seite
statt eines Feeds. Bekannt ist CC2 (`https://cc2.tv/daten/20161213180453.php`): welche Folgen es gibt, sagt das
Dateiverzeichnis des Spiegels, Datum und Themen die Seite (Titel "Folge N - erstes Thema"); eine Folge ohne Eintrag liegt
zeitlich zwischen ihren Nachbarn. Ebenso das ganze Audioportal freie-radios.net (RAD-177): abonniert wird
`https://www.freie-radios.net/portal/archiv.php`, die Archivliste nach Beitragsnummer absteigend, 100 Beiträge je Seite (das Portal antwortet sehr ungleich schnell),
rund 900 Seiten. Das Abonnieren liest nur die erste Seite, jeder weitere Abruf höchstens so viele Seiten wie die Einstellung `seitenquelle_seiten_je_abruf` sagt
(Vorgabe 10), erst das Neue oben, dann weiter, wo der Bestand endet; so füllt sich das Abo über viele Abrufe. Kennung einer
Folge ist die Beitragsadresse (`https://www.freie-radios.net/<Nummer>`), der Ton kommt beim Abspielen über
`download.php?id=<Nummer>`. Beiträge, die nur für Radios freigegeben sind oder zu denen das Portal keine Datei hat, stehen
mit Hinweis in der Beschreibung und ohne Ton im Abo; ein Beitrag ohne Datum (das Portal führt 00.00.0000 oder 01.01.1977)
bekommt das seines nächsten älteren Nachbarn.
Fehlen einem gewöhnlichen Abo die ersten Folgen, weil der Feed sie nicht mehr führt, lassen sie sich aus einer anderen
Quelle nachtragen, etwa aus einer alten Podcastseite im Archiv: `POST /api/podcasts/<Abo>/folgen` mit einer Liste aus
Titel, Erscheinen, Tonadresse und Beschreibung (`[{"titel": ..., "erschienen": "2008-09-03T00:00:00", "ton": "https://...",
"beschreibung": ...}]`). Die Antwort nennt, wie viele neu sind; eine schon vorhandene Folge (gleiche Kennung, sonst die
Tonadresse) bleibt, wie sie ist. Das Aktualisieren des Feeds fügt nur hinzu, darum bleiben nachgetragene Folgen.
Archiv-Abos bekommen ihre Folgen nur aus dem Archiv.
Aufnahmen, die es nirgends als Podcast gab (etwa mitgeschnittene Radiosendungen), kommen in eine eigene Sammlung:
`POST /api/podcasts/sammlung` mit Titel, Autor und Beschreibung legt ein Abo ohne Feed an (Kennung `sammlung:...`), das
Aktualisieren ruft dort nichts ab. Seine Folgen kommen über `POST /api/podcasts/<Abo>/folgen` ohne Tonadresse, dafür mit
einer Kennung (`"kennung"`), ihre Dateien über das Übernehmen. So lässt sich auch einem gewöhnlichen Abo eine Fassung
hinzufügen, die es nur als eigene Datei gibt (etwa eine lange Gesamtsendung). Gespielt wird aus der Ablage.
Liegt das Cover eines Abos nirgends mehr, bekommt es ein eigenes: `PUT /api/podcasts/<Abo>/bild` mit dem Bild als Körper
(PNG, JPEG, WebP oder GIF, höchstens 5 MB). Es geht dem Cover aus dem Feed vor, liegt in der Datenbank und kommt mit ihr in
die Sicherung; `DELETE /api/podcasts/<Abo>/bild` nimmt es wieder weg. Auch das geht für jedes Abo.

Hörspiele (RAD-181) sind dieselbe Seite wie die Podcasts, nur nach der Art der Abos gefiltert: jedes Abo ist entweder
Podcast oder Hörspiel (im Kopf eines gewählten Abos umzuschalten, `PUT /api/podcasts/<Abo>/art` mit `{"art": "hoerspiel"}`)
und steht danach unter `/podcasts` oder `/hoerspiele`. Was je Art anders ist, steht an einer Stelle
(`frontend/src/lib/podcasts/arten.ts`): Hörspiele zeigen die Folgen in Reihe (älteste zuerst), oben in der Seitenleiste
"Weiterhören" mit der angefangenen Folge je Serie (Filter `filter_status=started`), und keine Schalter der Werbung. Die
Folgenliste fragt mit `art=` nur Folgen der Abos dieser Art ab. Einstellungen stehen in der Navigation nur noch als Symbol.
Unter Hörspiele stehen auch Hörbücher (Lesungen), klar gekennzeichnet: der Kopf eines Abos bietet die Wahl Podcast,
Hörspiel oder Hörbuch (`{"art": "hoerspiel", "gattung": "hoerbuch"}`, Spalte `gattung`), ein Hörbuch trägt in der
Seitenleiste das Buch und im Kopf die Angabe "Hörbuch".
Zusatzmaterial (Stufe 19, `backend/app/services/zusatzmaterial.py`) hebt auf, was zu einem Werk gehört und nicht der Ton
ist: Vorder- und Rückseite einer Kassette, Booklet, Inhaltsangabe; je Abo (`/api/podcasts/<Abo>/material`) oder je Folge
(`/api/podcasts/episodes/<Folge>/material`), anlegen per POST mit dem Stück als Körper und dem Namen im Kopf `X-Titel`,
lesen und entfernen unter `/api/podcasts/material/<Kennung>`. Erlaubt sind Bilder, PDF und Text; dasselbe Stück legt sich je
Besitzer nur einmal an. Die Folgenliste nennt die Zahl je Folge (`zusatzmaterial`).

Musik (RAD-182, Plan in `docs/MUSIK.md`) ist die eigene Sammlung unter `/musik`, am Telefon der fünfte Reiter. Jeden Titel
gibt es einmal, mit allen Fassungen, die man von ihm hat (FLAC, MP3 und so weiter); abgespielt wird immer die beste
(verlustfrei vor Auflösung vor Bitrate). Derselbe Titel heißt: derselbe Künstler, derselbe Name ohne Satzzeichen und
höchstens vier Sekunden Unterschied in der Länge. Die Dateien liegen in der [[Kellerwolke]] unter
`Musik/<Künstler>/<Album>/<Nr> <Titel>.<Endung>`, Titel ohne Album unter `Einzeltitel`; die Datenbank (Stufe 24, Tabellen
`musik_*`) hält Künstler mit ihren Schreibweisen, Alben mit Cover, Titel, Fassungen mit Prüfsumme, Sperrliste und Listen.
Übernehmen (Taste oben am Rechner, `POST /api/musik/dateien` mit der Datei als Körper und dem Namen im Kopf `X-Dateiname`)
liest die Angaben der Datei, legt sie ab und sagt, ob sie neu, eine weitere Fassung, schon da (gleiche Prüfsumme) oder
abgelehnt (gesperrt) war; ein eingebettetes Cover wird Albumcover, wenn das Album noch keins hat. Am Rechner gibt es
Sammlung (Künstler, Alben, Titel, Suche, Zufall), Listen, Zuordnung (Schreibweisen per Ziehen einem Künstler geben, der
Vorschlag kommt aus dem Namen) und Aufräumen (schwächere Fassungen in den Papierkorb, Sperrliste zurücknehmen).
"Löschen" nennt vorher alle Dateien und legt sie in den Papierkorb der Kellerwolke; am Telefon muss man die Taste dafür
lange drücken. Gesperrt wird dabei nicht mehr (seit 17.12.2026); frühere Sperren stehen unter Aufräumen zum Zurücknehmen. Gespielte Titel zählen
(`POST /api/musik/titel/<id>/gespielt`), daraus kommen die magischen Listen und die Top-Titel eines Künstlers. Magische
Listen stehen in jeder Listenübersicht oben, getönt und mit eigenem Symbol, und füllen sich selbst: Zuletzt gehört und
Meistgehört (je 50), Favoriten und Zufall (50 Titel, die "Zufall" oder "Neu würfeln" frisch zieht,
`POST /api/musik/listen/magisch-zufall/wuerfeln`). Von Hand nehmen sie keine Titel auf und lassen sich nicht löschen.
An jeder Titelzeile steht Favorit als Taste, Listen und Löschen im Menü; wird der laufende Titel gelöscht, spielt vorher der nächste derselben Reihe an; in einer eigenen Liste nimmt das X den Titel nur aus der Liste (`DELETE /api/musik/listen/<id>/titel/<stelle>`), Löschen im Menü nimmt den Titel ganz aus der Sammlung. Titel und ganze Alben zieht man am Rechner aus der Sammlung auf eine eigene Liste rechts; beim Ziehen leuchten alle Ziele auf, das unter
dem Zeiger grün. Die Künstlerseite ordnet ihre Titel nach deinem Hören, wie auf den Alben, nach Namen oder in deiner
eigenen Reihenfolge, die man dort per Ziehen setzt (`PUT /api/musik/kuenstler/<id>/folge`); die Wahl gilt für alle
Künstler. Der Papierkorb im Kopf der Künstlerseite löscht alles von diesem Künstler (RAD-197): erst stehen die Folgen als
Zahlen da (Titel, Dateien mit Größe, Alben, die verschwinden oder Titel verlieren, Listen, Favoriten), dann setzt man den
Haken und hält die Taste eine Sekunde. Die Dateien gehen in den Papierkorb der Kellerwolke, gesperrt wird nichts, Titel, in
denen der Künstler nur Gast ist, bleiben. Hat sich der Bestand seit der Vorschau geändert, geschieht nichts und die Folgen
erscheinen neu (`GET` und `POST /api/musik/kuenstler/<id>/loeschen`). Liedtext ("Karaokemodus"): Am Rechner zeigt die rechte Spalte wahlweise
die Listen oder den Liedtext des laufenden Titels, am Telefon öffnet ihn das Mikrofon im großen Spieler. Die aktuelle
Zeile ist hervorgehoben und bleibt in der Mitte, ein Tipp auf eine Zeile springt dorthin. Der Text kommt aus der Datei
(eingebetteter Text in den ersten Bytes der besten Fassung) oder vom Liedtextdienst der Einstellungen (Dienste,
"Liedtextdienst", frei ohne Schlüssel; leer heißt nur Texte aus den Dateien), gemerkt in `musik_liedtext`, auch wenn
nichts gefunden wurde; "Neu suchen" fragt erneut (`GET /api/musik/titel/<id>/liedtext?neu=true`). Texte ohne Zeitmarken
stehen still da. Bereinigung: Beim Übernehmen trennt RadioHub Zusätze ab. "feat. X" in Titel oder Künstler wird zu
Gästen des Titels (angezeigt als "mit X"), "Remastered", "Radio Edit", "Single Version" und ähnliche werden zur Art der
Fassung desselben Titels (Spalte `zusatz` der Fassung, auch bei anderer Länge); Live, Remix und Akustik bleiben eigene
Titel. Eine Spurnummer vor dem Künstler ("(01) And One", "004 Elton John") wird zur Spur. Dateien ohne Angaben deutet
RadioHub nach dem Namen (`services/musik/dateiname.py`): Datenrate und Videovermerke fallen weg, Künstler und Titel
trennt ein Strich (auch der lange). Den vorhandenen Bestand ändert RadioHub nie von selbst: Beim Start prüft es ihn
nach denselben Regeln und legt Unterschiede als Vorschläge ab (`POST /api/musik/bestand-pruefen` auf Wunsch). An Album und Künstler sucht die Lupe Bilder im Netz zur Wahl, passende zuerst
markiert (Musikdienst, Katalog, Wikipedia, ohne Schlüssel; Vorschau über die eigene App). Unter Aufräumen, Bereinigung,
laufen zwei Aufträge: "Fehlende Bilder suchen" übernimmt nur Cover und Künstlerbilder, bei denen Künstler und Album
eindeutig passen; "Albumangaben abgleichen" vergleicht Jahr, Spur und Schreibweise mit dem Musikdienst und legt
Unterschiede als Vorschläge ab. Alle Vorschläge (Abgleich und Prüfung) stehen dort je Album oder Künstler und werden
einzeln, je Gruppe oder alle angenommen oder verworfen; beim Annehmen gehen gleiche Titel und Alben ineinander auf. Vorgeschlagen wird nur ein
früheres Jahr, Spurnummern nur bei genau gleichem Albumnamen, Schreibweisen nur ohne verlorene Satzzeichen; Verworfenes
kommt nicht wieder. MIDI gehört nicht zur Musik
und hat einen eigenen Bereich.
Eine Folge kann Kapitel als Sprungmarken haben (Spalte `kapitel`, JSON `[{"start": Sekunden, "titel": ...}]`), etwa eine
aus Kapiteldateien zusammengefügte Hörspielfolge; nachgetragen mit `"kapitel"` in `POST /api/podcasts/<Abo>/folgen`. Die
Zeile zeigt dann die Zahl der Kapitel und beim Hören "Kapitel k von n", aufgeklappt die Kapitel zum Anspringen.
Fehlt ein Cover, sucht "Cover suchen" im Kopf eines Abos im Netz (`GET /api/podcasts/<Abo>/cover-vorschlaege?q=`, Quellen
in `backend/app/services/coversuche.py`: der iTunes-Katalog mit Alben und Hörbüchern sowie die Wikipedia). Die Vorschau
kommt über die App (`/api/podcasts/cover-vorschau`), übernommen wird mit `POST /api/podcasts/<Abo>/bild-aus-netz`
als eigenes Cover; beides nur von den Bildservern dieser Quellen.
Auch eine Folge kann ein eigenes Bild haben (`PUT /api/podcasts/episodes/<Folge>/bild`, `DELETE` nimmt es weg), etwa das
Cover einer Hörspielfolge; es geht dem Bild aus dem Feed vor und liegt wie das eigene Cover in der Datenbank.

Aufnahmen am Rechner (RAD-17, wie die Podcasts): links oben die Quelle, eigene Aufnahmen oder die ganze Kellerwolke.
Bei den Aufnahmen die Ordner mit Zahl; das rote Licht und der Kreis zeigen, wohin neue Aufnahmen gehen (ein Klick auf
den Kreis macht einen Ordner zum Ziel), umbenennen an Ort und Stelle, löschen nur leer. Oben Zählwerk, Suche nach
Sender und Titel, Sortierung über den Tabellenkopf; alles steht in der Adresse (`/aufnahmen?ordner=3&sort=dauer`, eine
Aufnahme `/aufnahmen/<Kennung>`, ihr Schnitt `/aufnahmen/<Kennung>/schnitt`). Läuft eine Aufnahme, steht oben ihr Kopf
mit erkannten Titeln, Uhr und "Aufnahme beenden". Eine gewählte Aufnahme zeigt ihren Kopf (Hören, Schneiden, Nach
Titeln teilen, Titel als ZIP, als eine Datei, Ordner, Löschen mit Rückfrage) und ihre Titel (ab hier hören, laden,
schneiden, für künftige Aufnahmen sperren, löschen). Die Kellerwolke zeigt Ordner für Ordner nur Audiodateien zum
Hören, Schneiden und Laden; dafür braucht RadioHub dort die Freigabe "Alles lesen" (Kellerwolke > Einstellungen >
Zugänge), sonst sagt die Seite das.
Der Schnitt nimmt die ganze Breite: Wellenform mit Übersicht, Marker per Knopf, Doppelklick, Taste M oder aus den
Titeln, ziehen zum Verschieben, Entf entfernt den nächsten; zwischen den Markern die Stücke mit Namen und Behalten oder
Weg. Schneiden fragt vorher und nennt, wohin es geht: bei einer Aufnahme ersetzt es ihre Stücke (die verworfenen fehlen
danach, die übrigen rücken zusammen), bei einer Datei der Kellerwolke entsteht eine neue Datei daneben und das Original
bleibt (darf RadioHub dort nicht schreiben, im eigenen Ordner `Schnitt/<Ordner>`). Normalisieren auf -16 LUFS und
Umwandeln (MP3, OGG, AAC, Bitrate, Mono) gehen genauso. Jeder Schritt lässt sich zurücknehmen: eine Aufnahme hält die
vorige Fassung im Unterordner `Schritte/<Nr>` ihres Ordners, eine Datei legt das Ergebnis beim Rückgängig in den
Papierkorb; die letzten zehn Schritte bleiben. Am Telefon gibt es den Reiter Aufnahmen ohne Schneiden (Suche, Ordner,
Details, Titel).
Kopf, Werkzeuge, Wellenform und Übersicht bleiben dabei oben stehen, Schneiden, Lautheit und Umwandeln als Leiste über
der Kanzel; es rollt nur die Liste der Stücke (RAD-141). In niedrigen Fenstern wird alles knapper.
RadioHub schneidet jede Aufnahme fein (RAD-45): Grenzen an den Pausen zwischen den Titeln, bei Sendern mit Überblendung am tiefsten Pegeltal, Werbung als
eigenes Stück, Einstreuungen wie der Sendungsname mitten im Lied fallen weg, der Titel eines Stücks ist der mit dem
größten Anteil. Das geschieht schon während der Aufnahme, alle Viertelstunde für den fertigen Abschnitt (RAD-139); nach
dem Stopp bleibt nur der letzte (Status "feinschnitt", in der Liste "wird geschnitten" mit Stand: hören geht, ändern erst
danach). Die Messwerte (Wechsel der Sendedaten, Stillen, Pegel, Werbestellen) liegen als `Analyse.json`, bei langen
Aufnahmen je Abschnitt als eigene Datei, im Ordner der Aufnahme; `POST /api/recording/sessions/<Kennung>/feinschnitt` rechnet daraus neu und ersetzt den vorigen
Feinschnitt (als Schritt des Schnitts, also auch von Hand zurückzunehmen).
Eine Aufnahme läuft beliebig lang (RAD-139): fertige Stücke gehen gleich in die Kellerwolke, lokal und im Arbeitsspeicher
liegt nur der laufende Abschnitt (höchstens 400 MB); ein Stück ohne Titelwechsel endet nach einer Stunde. Ist die
Kellerwolke weg, sammeln sich die Stücke lokal und gehen nach, sobald sie wieder da ist. Bleibt auf dem Datenträger des
Servers oder in der Kellerwolke nur noch die Reserve frei (Einstellungen > Aufnahmen, Vorgabe 5 GB), endet die Aufnahme
sauber: sie heißt "Platz voll", Meldung und Protokoll nennen den Grund; unter der Reserve beginnt keine neue.
Weitere Titel dazu aufnehmen (RAD-145): Logo und Sendername einer Aufnahme springen zum Sender und spielen ihn; die Aufnahme ist
dann das Ziel, der Hinweis "Neue Titel kommen zu ..." nennt sie und löst sie mit dem X. Was man dort aufnimmt oder als Titel
oder Bereich aus dem Puffer sichert, entsteht als eigene Aufnahme und hängt sich nach dem Feinschnitt hinten an das Ziel
(Länge, Titelliste, Werbestellen und Messwerte zählen weiter; ihr Rest liegt danach unter `Angehängt/<Zeit>` im Ordner des
Ziels). Geht es nicht (Ziel weg oder im Schnitt, anderes Format), bleibt sie eine eigene. Rückgängig im Schnitt macht daraus
wieder eine eigene Aufnahme. Löschen nimmt Angehängtes mit.
Messmodus (RAD-143, Einstellungen > Allgemein > Bedienung, Fehlersuche): schreibt mit, was beim Hören und Aufnehmen geschieht,
um Auffälliges hinterher zu erklären. Server: Angaben und Abrisse des Senders, jedes Ablegen mit Dauer, jeder Durchgang des
Feinschnitts und jede Grenze mit ihrem Grund (an der Pause, im Pegeltal, bei der Angabe, Werbung) und ihrer Umgebung,
Aussetzer, alle 30 s Auslastung und laufende Aufnahme. Oberfläche: Ereignisse des Tonelements je Sekunde, Stocken mit Dauer,
Vorrat, Sprünge, Fehler, Netz, hängende Seite. Je Tag eine Datei in `{{wurzel}}/data/messung`, zusammen höchstens 200 MB,
danach schreibt er nichts mehr. Die Karte zeigt je Tag einen Bericht, lädt die Datei und löscht auf Wunsch alle. Er kostet
kaum Leistung und darf eine Nacht laufen; nichts davon verlässt den Server.
Die Zahlen: neben den Aufnahmen steht die Zahl ihrer Titel (Note). Werbung, Einschübe und kurze Stücke, die nur den Sender
nennen, zählen nicht als Titel; die Stücke bleiben in der Aufnahme.
Geräte (RAD-18, nur PRO): Jedes Fenster von RadioHub meldet sich beim Vermittler des Appkerns
(`WS /api/v1/geraete/ws`, angemeldet mit der ersten Nachricht) und sieht die anderen Fenster desselben Kontos. Der
Knopf Geräte oben rechts nennt ihre Zahl und blinkt ruhig, solange auf einem davon etwas spielt; am Telefon steht er im
großen Spieler und öffnet ein Blatt von unten. Holen übernimmt die Wiedergabe von dort (Folgen und Aufnahmen an
derselben Stelle, ein Sender live), Dorthin gibt die eigene ab, hier hält sie an; eine laufende Aufnahme läuft weiter.
Den eigenen Namen in der Liste antippen benennt das Gerät um (gilt für alle Fenster dieses Browsers). Was gemeldet und
übergeben wird, steht in `backend/app/geraete.py` und `frontend/src/spieler/geraete.svelte.ts`.
Ton des Zeitversatzes (RAD-92): Der Drehregler Bitrate (am Telefon die Auswahl im Kasten Zeitversatz) hat als erste
Stufe Original: der Ton des Senders geht unverändert in den Puffer, ohne Neukodieren und ohne Angleichen der Lautheit
(MP3 und AAC; andere Formate wandelt der Puffer um und zeigt UMGEWANDELT). Voll wandelt in der Bitrate des Senders um,
mit Angleichen der Lautheit, danach folgen feste Stufen. Spielt ein Gerät das Original nicht ab, stellt es selbst auf
Voll. Die Wahl gilt je Browser (radiohub_bitrate_override). Am Pi liegen die Stücke im Arbeitsspeicher (tmpfs /puffer,
Größe über RADIOHUB_PUFFER_RAM, Vorgabe 1200m; Ort als Einstellung hls_puffer_ordner). Die Länge des Puffers
stellt man in den Einstellungen unter Wiedergabe ein, von 15 Minuten bis 8 Stunden in Schritten von 15 Minuten.
Ruhig hören (RAD-84): Ein direkter Strom (Original in PRO, jeder Sender in Basic) läuft über einen eigenen Vorrat im
Browser (`lib/stromhalter.js`): gespielt wird nach etwa 6 Sekunden Vorlauf, läuft er leer, füllt er still auf, statt zu
stottern, und reißt die Verbindung ab, verbindet er neu und hängt an, während der Vorrat weiterspielt (nach sechs
Versuchen gibt er auf). Sender ohne CORS spielt das Tonelement wie bisher direkt, mit demselben Neuverbinden. Live im
Zeitversatz heißt 8 Sekunden hinter der Kante des Puffers (`LIVE_ABSTAND_S` in `lib/playerEngine.js`).
Puffer und Aufnahme hängen am selben Empfang des Senders (RAD-46): eine Verbindung, Titel, Werbestellen, Stille und
Pegel, dazu ein Mitschnitt des Stroms über die Länge des Puffers im Arbeitsordner (`{{wurzel}}/data/cache`, bei
192 kbit/s und 2 h etwa 190 MB; beim Start geräumt). Läuft der Zeitversatz, beginnt eine Aufnahme am Anfang des
laufenden Titels (läuft Werbung, nach ihr) und bekommt den Ton bis jetzt aus dem Mitschnitt; Radio aus oder ein
anderer Sender beenden sie nicht. `GET /api/hls/abschnitte` nennt Titel, Werbung und Einschübe des Puffers (Grenzen
nach der Regel des Feinschnitts), `POST /api/hls/aufnahme` mit `von_s` und `bis_s` (Sekunden des Puffers) nimmt ab
einer Stelle auf oder sichert einen Bereich als fertige Aufnahme. Stille und Pegel kosten auf dem Pi unter 1 % eines
Kerns (gemessen 22.11.2026).
Bedienung (lokaler Entwurf `puffer.html`): der Balken des Zeitversatzes zeigt Titelgrenzen als Striche,
Werbung violett und eine laufende Aufnahme rot; beim Überfahren steht der Titel darüber, Loslassen nahe einer Grenze
rastet ein. Darunter steht "Länge von höchstens · Titel". Den Titel zeigt die Matrixanzeige; Vor und Zurück der Steuerung
(und die Pfeiltasten) springen hinter live durch die Titel (Werbung wird übersprungen, nach dem letzten an live), lang
gedrückt wechseln sie den Sender (RAD-60). Neben der Segmentanzeige stehen links Puffer und rechts Live; die Anzeige der
Kanzel ist das einzige Element, das mitwächst, und mindestens so breit, dass sie bündig mit der linken Spalte der Seite
endet; rechts endet die Kanzel mit demselben Rand wie links. Puffer öffnet die Großansicht `/radio/puffer`: Zeitleiste mit Übersicht und Ausschnitt (Alles, 30 oder 10 Minuten; Rad oder
Ziehen verschiebt, Doppelklick springt hin; der Ausschnitt staucht nie: ein üblicher Titel, der Median der fertigen, bleibt
mindestens 140 px breit, zeigt der Zoom mehr, wird der Ausschnitt schmaler und verschiebbar, und ein Zoom ohne Wirkung ist
gesperrt, RAD-152), darunter die Titel, neuester oben, je Titel hier hören, Aufnahme ab hier und
in den Bereich nehmen; ein Bereich wird als fertige Aufnahme gesichert. Am Telefon im Spieler derselbe Balken mit den
Knöpfen und die Puffer-Liste (antippen klappt Hören, Aufnehmen und Bereich auf). Eine Aufnahme beendet die Taste
Aufnahme (sie leuchtet, solange sie läuft) oder Stopp, das zugleich das Hören beendet. Während der Aufnahme bleibt der
Sender: Zurück und Vor springen nur im Zeitversatz durch die Titel des Puffers (an der Live-Kante kein Vor), sonst sind
sie gesperrt (RAD-83).

Farbe der Aufnahme (RAD-151): Was zur Aufnahme gehört, ist Rotorange (Marke `--rh-aufnahme` in
`stil/radio-marken.css`, dunkel #ff5a00, hell #e04800): Rand des Senders, der aufnimmt, und der laufenden Aufnahme,
Bereich und Wahl im Puffer (Rechner und Telefon), "Aufnahme ab hier", Spur der Aufnahme in der Kanzel, Hinweis nach dem
Start, Punkt am Ordner und das Zählwerk der Aufnahmen (im hellen HiFi leuchtet es wie alle Anzeigen hell). Rot bleibt
für REC in der Anzeige, die Aufnahmetaste, die Zeitanzeige und "Aufnahme beenden", "Läuft" und "Live" sowie Fehler,
Löschen und Verworfenes. So wirkt eine Aufnahme nicht wie ein Fehler.

Titel abwählen (RAD-150): Läuft eine Aufnahme, trägt in der Puffer-Liste jeder Titel, der in ihr liegt (auch der
laufende), statt "Aufnahme ab hier" die Taste Abwählen (Verbotszeichen); am Telefon steht sie beim aufgeklappten Titel.
Ein abgewählter Titel ist durchgestrichen, die Taste zeigt dann Zurück und wählt ihn wieder an, beliebig oft, solange
die Aufnahme läuft. Die Aufnahme selbst läuft ungestört weiter; die Anzeige zählt abgewählte Titel nicht mit. Nach dem
Stopp und dem letzten Feinschnitt fehlen die abgewählten Titel ganz, als hätte es sie nie gegeben: Stück und Datei gehen
in den Papierkorb der Ablage, alles danach rückt nach vorn (Stücke, Werbemarken, Titelliste und die Messwerte des
Feinschnitts, `services/herausnehmen.py`), ein Schritt zum Rückgängigmachen entsteht nicht. Die Wahl liegt am Server
(`POST /api/hls/abwahl` mit der Sekunde im Puffer), gilt also auch für andere Geräte.

Podcasts am Telefon (RAD-14): oben Suche, Zählwerk und das Plus zum Abonnieren, darunter die Wahl Neu (Folgen aller
Abos, neueste zuerst), Ungehört, Gespeichert und Abos (Übersicht nach Ordnern mit ungehört und gespeichert). Ein Abo
zeigt seinen Kopf mit Aktualisieren, Neue speichern und Abbestellen (fragt vorher) und seine Folgen mit Sortierung. Der
Knopf rechts an einer Folge hört sofort, weiter ab der gemerkten Stelle; ein Tipp auf die Folge öffnet ihr Blatt mit
Weiter ab, Von vorn, Speichern (eine gespeicherte löschen fragt mit Datei und Größe), Herunterladen und Gehört.

Sleep-Timer (RAD-157), Rechner und Telefon, Basic und PRO: die Taste mit der Stoppuhr (der Mond steht schon für das
dunkle Thema und den Nachtmodus, das Bett fürs Schlummern). Am Rechner steht sie in der Steuerung neben Fokus, am
Telefon hochkant oben rechts im großen Spieler, quer in der Weckeransicht als vierte Taste neben Abspielen, Zeitansage
und Nachtmodus, in jeder Gestaltung so groß wie die anderen (Sterne zwei mal zwei unter dem Mond). Ein Tipp startet
den Timer mit der vorgewählten Zeit, läuft er, öffnet ein Tipp die Wahl: 15 Minuten länger, eine andere Zeit (15 bis 90
Minuten), am Ende der Folge oder Aufnahme, aus und am Rechner der Weg zu den Einstellungen; am Telefon und in der
Weckeransicht als Blatt von unten, dort in den Farben der Gestaltung (nachts rot auf schwarz). Der Rest steht am
Rechner rechts in der Statuszeile der Anzeige ("SLEEP 29:58"), am Telefon in der Taste, in der Weckeransicht als Minuten
statt der Stoppuhr. In der letzten Zeit wird der Ton langsam leiser, dann
endet das Hören wie mit Stopp, eine laufende Aufnahme läuft weiter. Das Ende des Timers und das Ende einer Folge gelten als gewollter Halt: Der Wächter der Weckeransicht verbindet dann nicht neu (RAD-160). Stopp oder ein Ende des Hörens beendet auch den
Timer. Einstellungen je Gerät unter Wecker und Zeitansage > Sleep-Timer, am Telefon als eigene Karte: vorgewählte Zeit,
Leiser werden (ohne bis 5 Minuten; nur auf Geräten, die die Lautstärke einer Seite stellen lassen: am iPhone stoppt der
Timer ohne Leiserwerden, die Einstellung fehlt dort, RAD-161), Nachts von selbst mit Zeitraum (ab Werk aus, 22:00 bis 05:00).

Zuletzt gehört (RAD-167), Rechner und Telefon, Basic und PRO: Jedes Gerät merkt sich im Browser den zuletzt gehörten
Sender (`lib/hoerstand.ts`, Schlüssel `radiohub_hoerstand`). Beim Öffnen steht er in der Leiste bereit, ein Tipp auf
Abspielen hört ihn. Lief er beim Schließen oder Neuladen noch (nicht gestoppt, angehalten oder vom Sleep-Timer beendet),
spielt PRO ihn sofort weiter, und zwar dort, wo man war: Hörte man im Zeitversatz und hat der Puffer des Servers die
Stelle noch (dieselbe Sitzung), geht es dort weiter, sonst live. Lässt der Browser keinen Ton ohne Tipp zu, steht der
Sender bereit wie in Basic. Folgen und Aufnahmen merken ihre Stelle wie bisher je Folge. Ein anderes Gerät beginnt
nicht von selbst, es zeigt nur seinen eigenen zuletzt gehörten Sender.

Teilen (RAD-171), Rechner und Telefon, Basic und PRO: die Taste mit dem Teilen-Symbol, am Rechner in der Steuerung neben
dem Sleep-Timer, am Telefon oben rechts im großen Spieler. Gesperrt ist sie, solange weder ein Sender noch eine Folge
läuft (Aufnahmen teilt sie nicht). Bei einem Sender teilt sie nur den Link, bei einer Folge eine Stelle: Ab steht auf
der laufenden Stelle, Bis wahlweise fünf Minuten später; Minus und Plus schieben um fünf Sekunden, das Fadenkreuz nimmt
die laufende Stelle. Geschnitten wird nichts, der Link merkt sich nur die Stelle. Am Telefon steht das Teilen des
Geräts vorn (Nachrichten, Messenger), am Rechner das Kopieren mit Meldung. Jeder Link zeigt auf Basic, gleich ob er in
PRO oder Basic entsteht: `https://hallowelt42.github.io/RadioHub/radio/<Kennung>?geteilt` für einen Sender,
`.../podcasts?geteilt&feed=<Feed>&folge=<guid>&ab=<Sekunden>&bis=<Sekunden>` für eine Stelle (`lib/teilen.ts`).
Der Empfänger sieht beim Öffnen die Karte "Mit dir geteilt" mit Bild, Lage der Stelle in der Folge und dem großen Knopf
"Ab 22:26 hören" (Browser spielen erst nach einem Tipp). Hat der Link ein Bis, hält die Wiedergabe dort einmal an
(RAD-173, `spieler/haltstelle.svelte.ts`, die Karte setzt den Halt und wacht über das Tonelement); Play hört von dort
weiter, ein Sprung hinter Bis oder eine andere Folge hebt den Halt auf, Von vorn spielt ohne Halt. Danach hört er die
ganze Folge weiter wie mit einem vorübergehenden Abo, nichts wird angelegt. Daneben Von vorn und Abonnieren, beim Sender Favorit und Ähnliche (Suche
nach dem ersten Genre). Unten die Brücke zu PRO. Schließen nimmt die Felder des Teilens aus der Adresse. Feeds, die der
Browser nicht lesen darf, gehen nur in PRO; die Karte sagt das wie die Podcastliste. Ob ein Link in der installierten
App aufgeht, entscheidet das Telefon: Android öffnet Links unter `/RadioHub/` in der installierten Basic, das iPhone
öffnet sie immer in Safari (dort läuft Basic ohne Installation und zeigt dieselbe Karte, hat aber einen eigenen
Speicher getrennt von der App auf dem Home-Bildschirm).

Ausschnitt als Audiodatei (RAD-172), Folgen in Basic und PRO: oben im Teilen-Fenster wählt Link oder Audiodatei. Die
Audiodatei ist der echte Ton von Ab bis Bis, höchstens zehn Minuten, und geht als Datei ohne die App an den Empfänger.
"Ausschnitt erstellen" schneidet; die Anzeige nennt die geschätzte Größe und beim Laden, wie viel schon da ist. Fertig
stehen Name, Größe und Probehören (eigener Ton, die Wiedergabe hält an), dazu "Datei laden" aufs Gerät und am Telefon
"Teilen ..." mit dem Teilen des Geräts; als Text gehen Titel, Zeitraum und der Link zur ganzen Folge mit. Jede Änderung
an Ab oder Bis verwirft die fertige Datei, Schließen ebenso; gespeichert wird nichts. Der Name ist
`Podcast - Thema - 2.11 bis 7.06.mp3`, bereinigt von Zeichen, die Dateisysteme nicht mögen (Uhrzeiten wie 20:00 werden
20.00), das Thema wird an einer Wortgrenze gekürzt. Basic schneidet im Browser: sie liest nur die gebrauchten Bytes
(Range-Abruf) und schneidet MP3 an Rahmengrenzen ohne Neukodierung (`lib/podcasts/ausschnitt/browser.ts`, `mp3.ts`).
Das geht nur, wenn der Server der Folge fremden Seiten das Lesen erlaubt und die Folge ein MP3 ist; beides prüft das
Fenster beim Öffnen, und sonst ist Audiodatei gesperrt mit dem Grund und dem Verweis auf PRO. Darunter bietet
"Bereich als Link" den Ersatz (RAD-174): er schaltet Ab und Bis im Link ein, und weil die Wiedergabe beim Empfänger
bei Bis anhält (RAD-173), hört er genau diesen Bereich. Die Sperre ist eine Regel jedes Browsers, nicht des Telefons:
abspielen darf er fremden Ton, die Bytes an die Seite geben nur mit Freigabe des Servers (CORS); auch Mitschneiden
beim Abspielen ergibt bei fremden Quellen nur Stille. Gemessen am 12.12.2026 an 50 bekannten Podcasts erlauben es
etwa die Hälfte, darunter die ARD-Sender (tagesschau, NDR, WDR, MDR, hr, rbb, SR, nicht SWR), Deutschlandfunk, ZDF,
Omny und Megaphone; nicht dagegen podigee, simplecast, anchor, n-tv und die meisten Ketten über podtrac. Lehnt das
Teilen des Geräts Datei und Text zusammen ab, geht die Datei allein; scheitert auch das, sagt es eine Meldung. PRO schneidet auf dem Pi
mit ffmpeg (`GET /api/podcasts/episodes/{id}/ausschnitt?ab&bis&fassung`, `services/ausschnitt.py`): aus der
gespeicherten Datei, sonst direkt vom Anbieter, MP3 und M4A ohne Neukodierung, andere Formate als MP3; die Datei liegt
nur bis zur Auslieferung im Arbeitsordner. Bei Folgen mit eingespielter Werbung kann die Stelle beim Anbieter
verrutschen, weil jeder Abruf andere Werbung bekommen kann.

Einstellungen (RAD-11): links die Bereiche Allgemein, Darstellung, Radio, Wiedergabe, Aufnahmen, Podcasts, Wecker und
Zeitansage, Ablage, Dienste (Basic: Allgemein, Darstellung, Radio, Wecker und Zeitansage), oben Pfad und Reiter. Jede
Zeile nennt ihre Geltung: "Alle Geräte" (liegt auf dem Server, wartet mit einem Punkt in der Leiste unten, bis
Speichern oder Verwerfen), "Dieses Gerät" (gilt sofort) oder "Fest gesetzt" (vom Ausrollen, gesperrt). Speichern prüft
zusammen, etwa dass die kleinste Bitrate nicht über der größten liegt, und nennt sonst den Grund. Löschen fragt immer
vorher mit den Folgen (Kategorie mit Zahl der Zuordnungen, Aufnahmeordner nur leer, eingebaute Titelmuster bleiben).
Die Ablage zeigt Datenordner und Belegung nur an; Pfade setzt das Ausrollen. Die Tastatur steht unter Allgemein,
abgeleitet aus der wirksamen Belegung.

Ereignisse (RAD-198): Silvester ist eingetragen, eigene Ereignisse (Name, Datum, Uhrzeit, Symbol, jedes Jahr, Vorlauf in
Tagen) kommen unter Allgemein > Ereignisse dazu. Im Vorlauf zeigt der Kopf eine Taste mit den verbleibenden Tagen, ein
Klick öffnet den Countdown groß; fünf Minuten vorher öffnet er sich von selbst, egal welcher
Modus läuft (Partymodus, Vollbild), in der Weckeransicht nur an Silvester. Wer ihn vorher schließt, sieht ihn in der letzten Minute
noch einmal. Dahinter
läuft die Silvestershow: bis dahin einzelne Raketen, in der letzten Minute immer mehr (zuerst einfache, viele heulen), die letzten zehn Sekunden als
Zahlen aus Funken, dann das Jahr (bei eigenen Ereignissen der Name bis 24 Zeichen) und Feuerwerk. Ab Werk ist die lange
Show an und dauert 10 Minuten; unter Darstellung > Silvester & Ereignisse stellt man neben der Vorschau 5 bis 90 Minuten
ein oder schaltet auf die kurze von einer Minute. Zwischen Auftakt und Finale wechseln sich Akte ab (Serienknaller,
Straßenraketen, Goldregen, Farbduett und weitere), derselbe frühestens nach fünf anderen; der Bildschirm bleibt so lange an. Die
Tasten oben rechts schalten Ton (je Gerät gemerkt) und Vollbild, wo der Browser es kann;
von selbst geöffnet knallt es nur, wenn gerade etwas läuft. Beides
lässt sich unter Darstellung > Silvester & Ereignisse je Gerät abschalten und ist ab Werk an. Vor dem ersten Start lädt die App Klänge
und Feuerwerk und zeigt den Fortschritt als Ring. Die Vorschau zeigt
für jedes Ereignis die letzten zehn Sekunden und die ganze Show: in der großen Ansicht, in der Liste, beim Anlegen noch
vor dem Speichern und für Silvester auch unter Darstellung. PRO speichert Ereignisse in der Datenbank (`/api/ereignisse`), Basic
im Browser. Die Show rechnet auf der Grafikkarte (`lib/ereignisse/show`, Drehbuch in `regie.ts`); ohne passende
Grafikkarte erscheint ein einfaches Feuerwerk, bei reduzierter Bewegung keines. Herkunft der Klänge:
`lib/ereignisse/show/klang/QUELLEN.md`.

Partymodus (RAD-182, nur am Rechner in PRO): Musik > Party legt eine Lichtshow zur laufenden Wiedergabe über die ganze App,
16 Effekte in den Modi Chill und Effekt. Die Leiste unten wechselt Titel, Modus, Effekt, Farben, Stärke, Blitz, den Modus
aus dem Takt und die Automatik; sie blendet nach acht Sekunden Ruhe aus, Esc beendet. Titel ohne Cover bekommen ein
Ersatzcover mit schrägem Farbverlauf, fest je Titel (`lib/party/ersatzcover.ts`). Gezeichnet wird auf der Grafikkarte
(`lib/party/licht`); ohne passende Grafikkarte oder mit der Wahl "Klassisch" unter Darstellung > Partymodus laufen die
früheren Effekte (`lib/party/flach`).

Was ist neu (RAD-199): nach einer neuen Version öffnet sich einmal ein kleines Fenster mit höchstens sechs kurzen Punkten,
dem Link zu GitHub und den Sternen. Bestätigt bleibt es weg bis zum nächsten Eintrag, in PRO für alle Geräte; nachlesen
lässt es sich unter Allgemein > Über (Telefon: Einstellungen, Karte Version). Es wartet, solange Countdown, Partymodus
oder Weckeransicht laufen. Einträge stehen in `lib/neues/eintraege.ts`, Texte in `lib/locales/neues`. Dieselbe Karte
aktualisiert die App auf Knopfdruck, wenn der Helfer eingerichtet ist (BETRIEB.md, "Aktualisieren auf einem anderen
Rechner").

Wecker am Telefon (Wecker-Taste oben): je Wecker Uhrzeit, Tage, Sender oder neueste Folge eines Abos, Weckton,
Lautstärke, wie langsam es lauter wird und wie lange Schlummern dauert. Den Weckton (neun zur Wahl, Vorgabe Doppelpiep, alle im Gerät erzeugt und
ohne Netz) hört man in der Bearbeitung über den Knopf daneben an. Er klingelt, wenn beim Wecken auf Ton geschaltet wird
oder das Radio nicht zu hören ist; das Radio versucht es dabei weiter. Beim Klingeln lässt sich jederzeit zwischen Radio
und Ton wechseln. Geweckt wird nur bei offener Weckeransicht (Telefon quer, Seite offen).

Wann die Weckeransicht kommt (RAD-168): Telefon quer heißt Querformat mit Fingerbedienung und kurzer Seite unter 600
Pixeln (die Grenze, ab der Android von einem Tablet spricht), so auch bei kleiner Anzeigegröße oder verkleinerter Seite;
ein Rechnerfenster quer erst ab 500 Pixeln Höhe und weniger (`lib/geraet.svelte.js`). Jede Gestaltung ist auf die Höhe
gebaut, die Breite folgt dem Schirm: Wird es schmal (geteilter Bildschirm), weicht die Uhr dem Platz und wird kleiner,
Tasten und Hinweise bleiben gleich groß und frei. Geprüft mit 13 Querformaten von 455 bis 1017 Pixeln Breite.

## Was sie braucht

- Den Pi ({{rechner}}) nach [[Grundlage Pi]] mit Docker und dem gemeinsamen Netz `haus`; RadioHub läuft dort mit
  `compose.pi.yml` in zwei Containern: die App (FastAPI auf dem Gerüst des Appkerns mit der gebauten Oberfläche,
  FFmpeg, Nutzer 1000) und der Vorschaltdienst (Caddy); veröffentlicht ist nur der Vorschaltdienst.
- Die [[Kellerwolke]] für Anmeldung und Ablage (App RadioHub mit eigenem App-Schlüssel im Konto admin, besorgt vom
  Ausrollen); ohne sie wartet RadioHub auf die erste Einrichtung.
- Ohne die es auch geht: OSMLocal für die Ortssuche der Sonnenzeiten (über das Netz `haus`, Name `osmlocal`) und die
  [[Vertonung]] für die Bausteine der Zeitansage, die [[Leitstelle]] fürs Mitlesen (Anwendung "RadioHub" mit den
  Fähigkeiten aus `deploy/ausrollen.toml`) und der Propaganda-Filter für die Werbung am Klang.
- Ein Zertifikat aus der Hausstelle für den Vorschaltdienst (stellt das Ausrollen aus, mit der Adresse des Pi, damit
  der Vorbau es prüfen kann).
- Am Mac für Entwicklung und Ausrollen: Python 3.12, Node.js, Docker, mkcert mit der Hausstelle, das
  Werkzeug `handbuch` und der [[Appkern]] mit seiner Umgebung (Prüfungen vor jedem Commit, Bausteine des Ausrollens).
  Die Oberfläche des Appkerns (Schale, Vorlagen, Instrumente) kommt wie das Backend über GitHub, beide am selben
  Commit.

## Neu einrichten

Wahl: aus der Sicherung (Datenbank mit Favoriten, Regeln, Abos und Weckern zurück, Schlüssel der Kellerwolke wie
vorher) oder frisch (leere Datenbank, der erste Start lädt das Senderverzeichnis als Auftrag, neuer App-Schlüssel).

### 1. Entwicklung am Mac

Im Ordner des Repos `./einrichten.sh` ausführen: Python-Umgebung des Backends mit den Testpaketen, Pakete der
Oberfläche und die Git-Haken (`tools/git-hooks`: Fassung zählen, Zeichen und Stil, harte Regeln aus
`architektur/regeln.toml`, Kennung RAD-n in jeder Commit-Nachricht).

Probe: `git config core.hooksPath` zeigt `tools/git-hooks`; `backend/.venv/bin/python -m pytest` (im Ordner
`backend`) und `npx vitest run` (im Ordner `frontend`) melden alle Tests grün.

### 2. Einmalig: Umzug in den Ordner des Betriebs

Lag RadioHub noch im alten Ordner (`umzug_von` in `deploy/ausrollen.toml`), bricht das Ausrollen ab, bis umgezogen ist.
Erst `tools/umzug-mnt-data.sh --probe` (zeigt Größe, Platz, Besitzer und Stand, ändert nichts), dann
`tools/umzug-mnt-data.sh`: zwei Abschriften mit rsync (die zweite nach dem Anhalten, die Datenbank ist danach
stimmig), Besitz 1000:1000, denn die Container laufen nicht mehr als root, `.env` mit Modus 0600, die frühere
`docker-compose.override.yml` heißt danach `.vor-umzug`. Der alte Ordner bleibt als Rückweg stehen (Kopfkommentar des
Skripts). Danach ist RadioHub aus, bis Schritt 3 läuft.

Probe: im Ordner `{{wurzel}}` liegt `.umzug-fertig`; ein zweiter Lauf meldet "schon umgezogen".

### 3. Betrieb auf dem Pi

`tools/ausrollen.sh` ausführen. Es prüft, dass Oberfläche und Backend den Appkern vom selben veröffentlichten Commit
nehmen (nicht aus `frontend/vendor`), dazu Stand, harte Regeln und Tests (Backend, Oberfläche, Typen, Bau) am Mac,
stellt das Zertifikat aus, holt den Stand nach `{{wurzel}}`, baut, wartet eine laufende Aufnahme ab, sichert beide
Datenbanken, besorgt die Zugänge (Abschnitt `[zugaenge]`: Adresse und App-Schlüssel der Kellerwolke, Adresse und
Schlüssel der Leitstelle als feste Einstellungen in die `.env`, solange sie dort fehlen), startet neu und prüft über HTTPS Fassung, Datenbank, HTTP/2 und
Symbole. Vorher läuft die Freigabe des Handbuchs (Seite, Einrichtungsskript, Probelauf). Beim ersten Ausrollen nach
RAD-6 gehen die Container von davor (Backend, Oberfläche mit nginx) als verwaiste mit; die Datenbank wird ohne Umbau als
Stufe 1 übernommen. Stufe 2 (RAD-7) legt nur dazu (Felder des Verzeichnisses, Aufbereitung, Regeln) und bereitet den
Senderbestand beim ersten Start einmal auf (am Pi rund eine Minute); bis zur Überführung (Schritt 6) gilt die frühere
Sperrliste unverändert als Regel "Sperren von früher".

Probe: die Ausgabe endet mit "Ausgerollt" und nennt den Besitzer; `/health` meldet Fassung {{fassung}} und die
Datenbank gesund; das Protokoll der App nennt "Stand Stufe 2" und "Senderbestand erstmals aufbereitet".

### 4. Einstellungen des Hauses

Alle Einstellungen stehen an einer Stelle, den Einstellungen des Appkerns: gespeichert in der App, sonst aus der `.env`
im Ordner `{{wurzel}}` (Modus 0600, Namen `RADIOHUB_<FELD>`), sonst die Vorgabe; fest (nicht änderbar) sind die Werte
`RADIOHUB_FEST_*`, die das Ausrollen setzt. Für die Vertonung `RADIOHUB_VERTONUNG_ADRESSE`, die Zeit-Stimme wählt man in den Einstellungen (Vorgabe Katalogstimme
sohee wie in Basic, austauschbar gegen jede für RadioHub freigegebene Stimme);
die Zertifikatsstelle (`RADIOHUB_CA_DATEI`) und die Ortssuche (OSMLocal im Netz `haus`) setzt `compose.pi.yml`, ebenso
`RADIOHUB_FEST_AUSGEROLLT`: neue Versionen kommen auf dem Pi nur über das Ausrollen, der Helfer `tools/aktualisieren.sh` lehnt dort ab. Die
Namen von vor RAD-6 gelten weiter (`RADIOHUB_KELLERWOLKE_CA`, `RADIOHUB_KELLERWOLKE_SCHLUESSEL` als Pfad einer Datei,
ohne Angabe `data/kellerwolke.schluessel`); Werte, die früher in der Tabelle `config` standen (Abruf der Podcasts,
Bitraten, Adressen der Verzeichnisse; seit RAD-11 auch Sprache, Klicktöne, Werbeerkennung und Ort), übernimmt
der erste Start einmal, je Übertrag. Der Abgleich mit dem Senderverzeichnis läuft
jede Nacht zur "Uhrzeit des Abgleichs" (Einstellungen > Radio > Senderverzeichnis, `abgleich_uhrzeit`, Vorgabe 04:30, leer: nur auf Anstoß)
als Auftrag mit Fortschritt; die Server stehen unter "Senderverzeichnis" (`service_radio_browser_servers`), der nächste
springt ein, wenn einer ausfällt. Sofort startet ihn auch "Sender neu erfassen" über der Senderliste; der Hinweis am Knopf nennt den
Stand. Bleibt der nächtliche Lauf mehr als 26 Stunden aus, färbt sich das Symbol, das Protokoll meldet es, und der Abgleich wird
nachgeholt. Aus der Sicherung: die alte `.env` zurücklegen.
Frisch: Werte aus den Seiten von [[Kellerwolke]] und [[Vertonung]], danach `tools/ausrollen.sh` erneut.

Probe: das Protokoll der App nennt "Verbunden als App RadioHub im Konto admin"; `GET /api/storage/ablage` meldet
verbunden, eine Aufnahme landet unter `Apps/RadioHub/Aufnahmen`.

### 5. Anmelden und Telefone koppeln

Am Rechner mit Name und Passwort des Kontos, dem der App-Schlüssel gehört (weitere Konten in der App unter
Einstellungen, Zugang). Jedes Telefon einmal koppeln: in der [[Kellerwolke]] unter Einstellungen, Geräte einen Code
erzeugen (gilt zehn Minuten), am iPhone RadioHub als Web-App vom Startbildschirm öffnen (sie hat einen eigenen Speicher,
also dort koppeln, nicht in Safari) und "Mit Code koppeln" wählen. Das Gerät bleibt angemeldet, bis man es in der
Kellerwolke trennt; der Lesezugang für Ton und Bilder erneuert sich von selbst, auch in der Weckeransicht, die tagelang
offen bleibt. Fällt die Kellerwolke aus, gelten bestätigte Anmeldungen 24 Stunden weiter (Einstellung "Anmeldung bei
Ausfall").

Probe: nach dem Koppeln zeigt die Weckeransicht ihre Wecker; ein Neustart von RadioHub verlangt keine neue Anmeldung.

### 6. Einmalig: heutige Sperren in Regeln überführen (RAD-7)

Nur nach Freigabe durch den Nutzer und erst, wenn Stufe 2 läuft. Vorschau (ändert nichts, rechnet alles in einer
Transaktion durch und nimmt sie zurück): `docker exec radiohub python -m app.werkzeuge.regeln_ueberfuehren`. Sie nennt
sichtbare Sender heute und danach, jede Änderung mit Grund und Beispielen, Favoriten und alle Regeln mit Zahlen. Aus
den Sprachen der Filter-Einstellungen werden Regeln auf genau diese Einträge (je Sprache eine), aus Tags und
Mindeststimmen (Einstellung und Gründe der Filtersperren) je eine Regel, aus Sperren von Hand Einzelsperren, aus
Werbesperren Werbeentscheidungen mit einer Werbe-Regel ab "eigene Entscheidung". Die Tabelle `blocklist` bleibt
unverändert stehen. Dann `... regeln_ueberfuehren --anwenden`; ein zweiter Lauf lehnt ab.

Probe: die Ausgabe nennt "Neu ausgeblendet: 0"; wieder sichtbar sind nur Favoriten, die heute gesperrt sind (sie
bleiben als Ausnahme sichtbar); `GET /api/radio/regeln` zeigt die Regeln und keine Regel "Sperren von früher" mehr.

## Sicherung und Rückspielen

Regelmäßig (Vorgabe alle 7 Tage, Einstellungen, Sicherung) und vor jedem Ausrollen entsteht nach der Regel des
Appkerns eine Kopie von `radiohub.db` in `{{wurzel}}/sicherungen` und eine der Datenbank des Gerüsts in
`{{wurzel}}/sicherungen/appkern` (je `radiohub-<Zeit>.sqlite`, höchstens drei). Aufnahmen, Folgen und die Bausteine der
Zeitansage sichert die [[Kellerwolke]]. Rückspielen: `docker compose -f compose.pi.yml stop radiohub`, die Kopie als
`{{wurzel}}/data/radiohub.db` (oder `data/appkern/radiohub.sqlite`) ablegen (alte `-wal` und `-shm` daneben entfernen,
Besitz 1000), `docker compose -f compose.pi.yml up -d`. Eine Kopie von vor RAD-6 übernimmt der Start ohne Umbau als
Stufe 1. Prüfen: Favoriten und Abos sind da, `/health` meldet die Datenbank gesund.

## Wenn etwas klemmt

- **Ausrollen bricht ab mit "liegt noch in ...":** Der Umzug fehlt; Schritt 2 ausführen.
- **RadioHub startet nicht, "Permission denied" unter /data oder /sicherungen:** Dateien gehören noch root (von den
  Containern vor dem Umzug); `sudo chown -R 1000:1000 {{wurzel}}/data {{wurzel}}/sicherungen` und neu starten.
- **Anmeldung schlägt fehl, "Diese App gehört dem Konto ...":** Nur das Konto des App-Schlüssels darf sich anmelden;
  weitere Konten unter Einstellungen, Zugang eintragen. Ein Koppelcode gilt nur in der Kellerwolke, an der RadioHub
  hängt (die Anmeldeseite nennt ihre Adresse).
- **Die App zeigt "einrichten":** Adresse oder App-Schlüssel der Kellerwolke fehlen; `tools/ausrollen.sh` erneut (es
  besorgt sie) oder auf der Seite eintragen, von anderswo als dem Pi mit dem Einrichtungscode aus
  `{{wurzel}}/data/appkern/einrichtungscode`.
- **Commit wird abgelehnt:** Der Haken nennt den Befund (Zeichen, Stil, harte Regel, Kennung RAD-n fehlt). Ursache
  beheben; eine Ausnahme von einer harten Regel gilt nur mit einem Kommentar des Nutzers am Ticket "Ausnahme
  freigegeben: <Regel>" und einem Eintrag in `architektur/ausnahmen.toml`.
- **Ein Sender spielt nicht, andere schon:** Der Durchleiter spielt nur bekannte Sender (Kennung, die Adresse kommt aus
  der Datenbank), prüft TLS und folgt Weiterleitungen nur auf http und https; ein Sender mit abgelaufenem Zertifikat
  bleibt stumm (502 im Log, `docker compose -f compose.pi.yml logs radiohub`). In den Senderdetails eine eigene Adresse eintragen, sie gilt vor der
  aus dem Senderverzeichnis.
- **Ein Sender fehlt in der Liste:** `GET /api/radio/sender/<Kennung>/sichtbarkeit` nennt die Regeln, die ihn
  ausblenden (oder dass er verschwunden ist); in den Einstellungen des Radios unter "Ausgeblendete Sender" freigeben oder
  die Regel ausschalten. Sender, die das Verzeichnis zuletzt nicht erreichte, zeigt die Liste nur, wenn der Taster
  "Erreichbare" in den Schnellfiltern aus ist (Chip "Auch nicht erreichbare").
- **Der Abgleich endet mit Fehler:** Die Liste der Aufträge nennt den Grund. "Kein Server erreichbar": Netz oder
  Einstellung "Senderverzeichnis" prüfen. "lieferte nur n von m Sendern": das Verzeichnis antwortete unvollständig; es
  wurde nichts als verschwunden markiert, der nächste Abgleich holt es nach (oder Einstellungen > Radio >
  Senderverzeichnis, "Jetzt abgleichen").
- **Die Datenbank soll ganz geprüft werden:** `/health` fragt nur, ob sie antwortet; die volle Prüfung über die ganze
  Datei ist `GET /api/datenbank/pruefung` (dauert bei der großen Datenbank eine Weile).
- **Ortssuche findet nichts:** OSMLocal läuft nicht oder hängt nicht im Netz `haus`; der Standort des Telefons geht
  trotzdem.
