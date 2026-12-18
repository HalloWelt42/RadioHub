# Musik in RadioHub: Plan

Geklärt am 17.12.2026 Frage für Frage (Karte RAD-182). Der Musikbereich ist ein eigener Menüpunkt "Musik" neben
Radio, Aufnahmen, Podcasts und Hörspielen. Er löst den Plan der eigenen App "Plattenschrank" ab
(Plattenschrank/docs/PLAN.md, RAD-153); dessen Grundsätze gelten weiter, soweit hier nichts anderes steht.

Wortlaut des Nutzers (Auszug): "ich würde gern vieles effizent verwalten können unter der Musik ... großansichten voll
genutzt werden als unteransicht dieser kategorie musik. z.b. links recht zuordnungen, normalisierung der
musiksammlung, diverse APIs ... die flac-dateien ahben die höchste prorität. alles andere nach bitrate ... die sammlung
auf dem tubevault muss da komplett raus ... ich möchte ab nix redundant haben. die höchste qualität gewinnt ...
möchte auch shcnell sachen löschen könen ... alles was aggregiert ist muss auch gleich raus aus der platte in den
papierkorb". Vollständig an RAD-182.

## Entscheidungen

| Nr. | Frage | Wahl | Bedeutung |
|---|---|---|---|
| 1 | Schrott erkennen | Beliebtheit und Albumart | Je Künstler bleiben die Top-Titel (Beliebtheit aus freien Musikdatenbanken), Best-of und Studioalben. Maxis, Remixe, Live-Doppel, Mini-Alben und EPs gelten als Schrott (Beispiel des Nutzers: die vielen Mini-Alben von Depeche Mode). Die Grenze (Vorgabe Top 30 je Künstler) steht in den Einstellungen |
| 2 | Aussortiertes | gleich in den Papierkorb | Schrott und schwächere Fassungen kommen ohne Sammelliste in den Papierkorb; der Papierkorb wird nie geleert, alles bleibt zurückholbar |
| 3 | Vorschau je Lauf | keine | Ein Übernahmelauf startet sofort; sein Ergebnis (übernommen, aussortiert mit Grund) steht danach im Protokoll des Laufs |
| 4 | MIDI und Karaoke | komplett getrennt | Die rund 96.000 MIDI-, MMF- und KAR-Dateien gehören nicht zur Musik (Nutzer 17.12.2026: "bitte midifiles nicht mit der musik mischen, das ist komplett separat"). Eigenes Datenmodell, eigene Ablage, eigener Ort in der App; kein Reiter, keine Suche und keine Liste der Musik zeigt sie. Früher: Untergruppe unter Musik (überholt) |
| 5 | Musikvideos aus TubeVault | Ton nur, wenn er fehlt | Gibt es den Titel schon besser (FLAC, MP3 320), bleibt nur der Verweis. Fehlt er, wird der Ton herausgelöst und übernommen. Das Video bleibt in TubeVault als Video, nicht mehr als Musik |
| 6 | Qualität | Regel, Messung bei Gleichstand | FLAC vor allem, darunter die höhere Bitrate (320 vor 128). Nur bei Gleichstand wird der Klang gemessen (echte Bandbreite im Spektrum) |
| 7 | Ablage | echt in der Kellerwolke | Alle Dateien werden in die Kellerwolke hochgeladen und dort verwaltet wie bei jeder App. Keine Einbindung, keine Brücke: die NAS-Einbindung der Musik von TubeVault fällt weg, die alten Dateien dort werden nach der Übernahme geräumt, damit keine Leichen bleiben |
| 8 | Künstlernamen | automatisch, Zweifel zur Wahl | Was die Musikdatenbank eindeutig zuordnet, führt die App selbst zusammen (Schreibweisen, Aliasse). Unsichere Fälle kommen in die Zuordnungsansicht (links Schreibweise, rechts Künstler). "feat." verknüpft beide Künstler |
| 9 | Dynamische Listen | Regeln plus Ähnlichkeit | Kombinierbare, gespeicherte Regeln (Künstler, Genre, Jahrzehnt, Qualität, oft gespielt, lange nicht gehört, neu, Favorit), die sich selbst nachfüllen; dazu "ähnlich wie dieser Titel" über Genre und Datenbankangaben |
| 10 | Schnell löschen | merken und abweisen | Ein Klick, kurze Vorschau, bestätigen, Papierkorb der Kellerwolke. Der Titel kommt auf eine Sperrliste: taucht er wieder auf (Aufnahme, TubeVault, Platte), nimmt die App ihn nicht auf und zeigt "abgelehnt". Zurücknehmen in der Sperrliste |
| 11 | Aufnahmen | per Knopf, mit Hinweis | Jeder aufgenommene Titel zeigt farbig: fehlt, schon da (mit Qualität beider Fassungen), besser als vorhanden, abgelehnt. Ein Knopf am Titel (auch für mehrere) schiebt ihn in die Sammlung, die schwächere Fassung geht in den Papierkorb |
| 12 | Telefon | hören und schnell aufräumen | Stöbern, abspielen, Listen, Favorit, schnell löschen und sperren. Zuordnen, Zusammenführen und Aufräumen der Doppel nur am Rechner in Großansichten |

Ebenfalls vom Nutzer: Ist die Sammlung normalisiert, ist alles Weitere nur Verknüpfung. Jede Datei liegt genau einmal
vor; Alben, Künstlerseiten, Best-of und Wiedergabelisten verweisen nur auf sie.

## Vom Helfer festgelegt

- Freie Quellen ohne Schlüssel und ohne Konto: MusicBrainz (Kennung, Schreibweise, Aliasse, Albumart, Titelfolge),
  Cover Art Archive (Cover), Deezer ohne Anmeldung (Beliebtheit je Künstler, Künstlerbild), LRCLIB und die Liedtextsuche
  aus TubeVault (Liedtexte), Wikidata (Künstlerangaben). Gedrosselt, Ergebnis bleibt lokal und ist von Hand berichtigbar.
- Doppel: bereinigter Name (Groß/klein, Zusätze wie "Remastered", "Radio Edit") und Prüfsumme; bei Zweifel ein eigener
  Klangabdruck (Chromaprint) ohne fremden Dienst. Schwere Tonarbeit (Abdruck, Messen, Ton aus Videos lösen) rechnet der
  Mac über den Tondienst.
- Alben entstehen aus der Datenbank (Release-Gruppe), nicht aus Ordner oder Cover; Titel stehen in ihrer Reihenfolge
  (CD, Nummer). Ein Titel kann in mehreren Alben stehen, ohne Kopie. Einzeltitel mit eigenem Albumnamen werden ihrem
  echten Album zugeordnet; das beseitigt die Ein-Titel-Alben und Wiederholungen aus TubeVault.
- Aus TubeVault übernommen werden: Tags und Technik, Liedtexte (2.279 .lrc und Texte aus Tags, 302 an Videos),
  von Hand gesetzte Musikkennzeichen, Musikkanäle, Wiedergabelisten, Favoriten und Wiedergaben. Danach ist Musik in
  TubeVault aus; Musikvideos bleiben dort Videos.
- Gute Ideen aus TubeVault: Listen-Baukasten links Quelle, rechts Liste; jeder Künstler einer Angabe einzeln
  anklickbar; Titelmenü (als Nächstes, ähnlich, sperren); mitlaufender Liedtext mit Versatz.
- Übernahme, Nachschlagen und Messen laufen als sichtbare Aufträge mit Fortschritt; jede Grenze ist sichtbar.
- Für andere Nutzer der App ist nichts davon Pflicht: Übernahme, Sperrliste und Aussortieren laufen nur, wenn sie
  jemand anstößt; die Schwellen stehen in den Einstellungen.

## Bestand (gezählt 17.12.2026)

| Quelle | Inhalt |
|---|---|
| Backup-Platte Musik/hires | 6.248 FLAC, 1.890 .lrc (183 GB) |
| Backup-Platte Audios/MP3s_und_andere_Musik | 9.947 MP3, 2.795 FLAC, 227 M4A, 2.006 .lrc (160 GB) |
| Backup-Platte Audios/Bibo_MP3 (My Music) | 1.871 MP3, 47 M4A, 23 WMA (16 GB) |
| Backup-Platte Audios/mugge_von_morf | 446 MP3 (4,9 GB) |
| Backup-Platte Audios/90.000midiFiles | 72.864 MID, 13.348 MMF, 9.681 KAR (3,3 GB) |
| TubeVault (NAS, musik) | 6.176 Dateien, fast alle FLAC; 3.944 Musikvideos (meist AAC 128) |

## Entwürfe (Stufe 1)

Entwurf 01 (Nummern 1 bis 8) am 17.12.2026 abgenommen: "Passt so". Bilder und Skript in
00_Private/Entwürfe/RadioHub/RAD-182 Musik/01, an RAD-182. Entwurf 02 (Ordner 02) ersetzt Nummer 4, die Zuordnung: links offene Namen als Karten, rechts Künstler als
Ablagefächer, Ziehen und Ablegen oder Vorschlag mit Haken. Farbmarken sind überall seitliche Schlitz-LEDs wie in den
Tasten. Abgenommen am 17.12.2026. Nummer 9 (Telefon) ebenfalls in Ordner 02, abgenommen am 17.12.2026: Musik als
fünfter Reiter, Künstlerseite, Titelmenü mit "lange drücken: löschen und sperren". Stufe 1 ist damit abgeschlossen.

1. Musik, Übersicht: Künstler, Alben, Titel, Listen; Suche; Stand der Sammlung. Der Reiter MIDI aus Entwurf 01 entfällt.
2. Künstlerseite: Bild und Angaben, Top-Titel, Best-of, Studioalben in richtiger Reihenfolge, Schreibweisen.
3. Album: Titel nach CD und Nummer, Qualität je Titel, Cover.
4. Zuordnung links/rechts (Großansicht): Schreibweisen zu Künstlern, Titel zu Alben, Zweifelsfälle.
5. Übernahme und Aufräumen (Großansicht): Läufe je Quelle mit Fortschritt, Protokoll (übernommen, aussortiert, Grund),
   Doppel mit Gewinner, Sperrliste.
6. Wiedergabelisten: Baukasten links Quelle, rechts Liste; Regel-Editor für dynamische Listen.
7. MIDI und Karaoke: nicht Teil der Musik, eigener Bereich (Ort in der App noch offen).
8. Aufnahmen: Farbmarke am Titel (fehlt, schon da, besser, abgelehnt) und Knopf "in die Sammlung".
9. Telefon: stöbern, abspielen, schnell löschen und sperren.

## Stufen

1. Entwürfe zur Abnahme (oben).
2. Gerüst: Datenmodell (Titel, Fassung, Künstler mit Aliassen, Album, Zuordnung, Sperrliste, Liste mit Regeln),
   Ablage in der Kellerwolke, Abspielen. Gebaut am 17.12.2026: Rechner mit Sammlung, Künstlerseite, Album, Listen, Zuordnung per
   Ziehen, Aufräumen und Sperrliste; Telefon als fünfter Reiter mit Künstlern, Alben, Listen und Titelblatt. Im Titelblatt
   fehlen "Ähnliche" und "Liedtext" aus dem Entwurf, weil es dafür noch keine Funktion gibt (Stufe 7); das Herz am
   Künstler ebenso, an seiner Stelle steht Favorit im Titelblatt.
3. Nachschlagen in den freien Quellen, Künstler zusammenführen, Alben aus der Datenbank.
4. Backup-Platte zuerst selbst aufräumen (Nutzer 17.12.2026: "bevor alles aus der backupplatte reinkommt erstmal die
   backupplatte selebr neu organisieren udn aufäumen viel everteilete musik teil vieles bitgenau doppelt, erst danach
   import"): verstreute Musik auf der ganzen Platte finden und an einem Ort zusammenführen, bitgenaue Doppel (gleiche
   Größe und Prüfsumme) in den Papierkorb, eine Fassung bleibt. Danach Übernahme in die App, Quelle für Quelle, FLAC
   zuerst; Originale nach jeder Übernahme in den Papierkorb.
5. TubeVault: Dateien und Daten übernehmen, fehlenden Ton aus Videos lösen, Musik in TubeVault abschalten, NAS-Einbindung
   und alte Dateien räumen.
6. Aufnahmen anbinden: Farbmarke und Knopf.
7. Dynamische Listen und Ähnlichkeit.
8. MIDI: eigener Bereich außerhalb der Musik, eigene Karte.

## Später

- Hörbücher, die TubeVault in der Musik führt (32), gehören zu Hörspielen und Hörbüchern (RAD-181), nicht hierher.

## Ähnliches nach Klang (RAD-182, geklärt am 18.12.2026)

Wunsch des Nutzers: "falls machbar musikähnlichkeit mit vektoren ki erfassen ... fest als metadaten pro titel und album
hinterlegen für die ähnlichkeitssuche nach musik. dann ermöglichen alles nach einem charakter, ähnlichkeit zu spielen";
"kann ja immer mal laufen langsam im background ohne prio".

Entscheidungen im Dialog:

| Frage | Wahl |
| --- | --- |
| Modell | "Nur CLAP" (Studien 2026: CLAP und MuQ-MuLan treffen menschliches Ähnlichkeitsempfinden am besten, MERT dahinter) |
| Ausschnitte | "Drei Stellen": je 10 s bei einem Viertel, der Mitte und drei Vierteln, gemittelt; Intro und Ausklang zählen nicht |
| Suche nach Beschreibung | "Später": erst Ähnliches nach Klang, die Textsuche ("ruhig, düster, Synthesizer") nutzt dieselben Daten danach |

Aufbau (nach den festen Regeln: KI nur über die Leitstelle, der Mac rechnet, der Pi liefert Daten):

1. **Leitstelle:** neue Fähigkeit "Klang einbetten" (Ton rein, Vektor raus), mit Priorität Hintergrund; sie läuft nur,
   wenn keine andere Arbeit ansteht. Das Modell heißt in Oberfläche und Steckbrief CLAP mit seinem echten Namen.
2. **Dienst auf dem Mac:** hört Ausschnitte mit CLAP und liefert je Ausschnitt einen normierten Vektor (512 Werte).
   Vorher kurz messen: Rechenzeit je Ausschnitt, Speicher, Laden nach Leerlauf.
3. **RadioHub (Pi):** schneidet mit ffmpeg die drei Ausschnitte aus der besten Fassung, schickt sie an die Leitstelle,
   mittelt und speichert den Vektor je Titel als eigener Raum "klang" neben Merkmale und Liedtext. Der Lernlauf folgt dem
   vorhandenen Muster: Stapel, einer zugleich, Lernstand sichtbar, Fehler als Meldung. Ein Album ist der Mittelwert seiner
   Titel.
4. **Oberfläche:** "Klang" als weitere Taste in der zweiten Tastenzeile von Ähnliches. Solange ein Titel noch nicht
   gehört ist, springen die Merkmale ein und die Zeile sagt warum, mit Lernstand.
5. **Prüfung:** zu einigen Titeln verschiedener Richtung (Gothic, Elektro, Pop, Klassik) die Trefferliste ansehen und
   dem Nutzer zeigen, bevor der Lauf über den ganzen Bestand geht.
