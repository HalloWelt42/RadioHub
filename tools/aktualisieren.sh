#!/usr/bin/env bash
# RadioHub aktualisieren (RAD-199), auf dem Rechner, auf dem es mit docker-compose.yml läuft:
#
#   tools/aktualisieren.sh                jetzt aktualisieren
#   tools/aktualisieren.sh --einrichten   Helfer einrichten: danach aktualisiert die App auf Knopfdruck oder nachts selbst
#   tools/aktualisieren.sh --entfernen    Helfer wieder entfernen
#
# Ablauf: neuen Stand holen, bauen (die alte Version läuft weiter), Datenbank sichern, neu starten, prüfen. Antwortet die
# neue Version nicht, kommen die alte Version und ihre Datenbank zurück. Daten, Einstellungen, .env und Zertifikate
# liegen außerhalb des Repos und bleiben unberührt; eigene Änderungen am Quellcode werden nie überschrieben, dann bricht
# das Skript ab. Die App selbst bekommt keinen Zugriff auf Docker: sie legt nur data/aktualisierung/auftrag an, was
# geschieht, steht allein hier.
set -euo pipefail

ORDNER="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKRIPT="$ORDNER/tools/aktualisieren.sh"
QUELLE='github.com[:/]HalloWelt42/RadioHub(\.git)?$'
ZWEIG="main"
AUSTAUSCH="$ORDNER/data/aktualisierung"
AUFTRAG="$AUSTAUSCH/auftrag"
SICHERUNGEN="$ORDNER/sicherungen/vor-aktualisierung"
BEHALTEN=5
WARTEN_S="${RADIOHUB_WARTEN_S:-180}"
DIENST="radiohub-aktualisieren"
PLIST="$HOME/Library/LaunchAgents/de.radiohub.aktualisieren.plist"

cd "$ORDNER"

version() { sed -n 's/.*"version": *"\([0-9.]*\)".*/\1/p' version.json | head -1; }

# Lage für die App: bereit, laeuft oder fehler
melden() {
  mkdir -p "$AUSTAUSCH"
  local text; text="$(printf '%s' "$2" | tr -d '"\\\n')"
  printf '{"zustand": "%s", "meldung": "%s", "version": "%s", "zeit": %s}\n' "$1" "$text" "$(version)" "$(date +%s)" > "$AUSTAUSCH/helfer.json.neu"
  mv "$AUSTAUSCH/helfer.json.neu" "$AUSTAUSCH/helfer.json"
  echo "$2"
}
abbruch() { melden fehler "$1"; exit 1; }

datenbank() {  # sichern <Ziel im Container>: stimmiger Stand im laufenden Betrieb
  docker compose exec -T radiohub python -c "import sqlite3, sys
quelle, ziel = sqlite3.connect('/data/radiohub.db'), sqlite3.connect(sys.argv[1])
quelle.backup(ziel); ziel.close()" "$1"
}

# die Version aus version.json läuft und ihre Datenbank ist in Ordnung
antwortet() {
  local ende=$(( $(date +%s) + WARTEN_S ))
  while [ "$(date +%s)" -lt "$ende" ]; do
    docker compose exec -T radiohub python -c "import json, sys, urllib.request
lage = json.load(urllib.request.urlopen('http://localhost:8000/health', timeout=5))
sys.exit(not (lage['status'] == 'healthy' and lage['version'] == sys.argv[1]))" "$(version)" >/dev/null 2>&1 && return 0
    sleep 3
  done
  return 1
}

angabe() { docker inspect -f "$1" radiohub 2>/dev/null || true; }

# vorab, damit später nichts auf halbem Weg stehen bleibt
voraussetzungen() {
  local datei
  for datei in data sicherungen data/radiohub.db; do
    [ ! -e "$datei" ] || [ -w "$datei" ] || { echo "Keine Schreibrechte: $ORDNER/$datei" >&2; exit 1; }
  done
  case "$(angabe '{{index .Config.Labels "com.docker.compose.project.config_files"}}')" in
    "" | */docker-compose.yml) ;;
    *) echo "RadioHub läuft hier nicht mit docker-compose.yml, bitte auf dem gewohnten Weg ausrollen" >&2; exit 1 ;;
  esac
}

aktualisieren() {
  voraussetzungen
  mkdir -p "$AUSTAUSCH" "$SICHERUNGEN"
  find "$AUSTAUSCH/sperre" -maxdepth 0 -mmin +120 -exec rmdir {} \; 2>/dev/null || true    # liegen geblieben, etwa nach einem Stromausfall
  mkdir "$AUSTAUSCH/sperre" 2>/dev/null || { echo "Es läuft schon eine Aktualisierung"; exit 0; }
  trap 'rmdir "$AUSTAUSCH/sperre" 2>/dev/null || true' EXIT
  git config --get remote.origin.url | grep -Eq "$QUELLE" || abbruch "Der Ordner stammt nicht aus dem Repo von RadioHub"
  [ -z "$(git status --porcelain --untracked-files=no)" ] || abbruch "Eigene Änderungen am Quellcode, nichts geändert"
  melden laeuft "Neue Version wird geholt"
  git fetch --quiet origin "$ZWEIG" || abbruch "GitHub ist nicht erreichbar"
  local alt neu; alt="$(git rev-parse HEAD)"; neu="$(git rev-parse FETCH_HEAD)"
  if [ "$alt" = "$neu" ]; then melden bereit "Aktuell: $(version)"; return; fi
  git merge-base --is-ancestor "$alt" "$neu" || abbruch "Eigene Commits im Ordner, nichts geändert"

  local vorher abbild; vorher="$(version)"; abbild="$(angabe '{{.Image}}')"
  git merge --quiet --ff-only "$neu"
  melden laeuft "Version $(version) wird gebaut"
  if ! docker compose build --quiet; then git reset --quiet --keep "$alt"; abbruch "Bauen fehlgeschlagen, Version $vorher läuft weiter"; fi

  local kopie; kopie="radiohub-$vorher-$(date +%Y%m%d-%H%M%S).db"
  if ! datenbank "/sicherungen/vor-aktualisierung/$kopie"; then git reset --quiet --keep "$alt"; abbruch "Datenbank nicht gesichert, Version $vorher läuft weiter"; fi
  melden laeuft "Version $(version) wird gestartet"
  if docker compose up -d && antwortet; then
    # shellcheck disable=SC2012  # eigene Dateinamen ohne Sonderzeichen
    ls -1t "$SICHERUNGEN"/radiohub-*.db | tail -n "+$((BEHALTEN + 1))" | while read -r alte; do rm -f "$alte"; done
    [ -z "$abbild" ] || [ "$abbild" = "$(angabe '{{.Image}}')" ] || docker image rm "$abbild" >/dev/null 2>&1 || true
    melden bereit "Aktualisiert auf $(version)"
    return
  fi
  melden laeuft "Version $(version) antwortet nicht, zurück zu $vorher"
  docker compose stop radiohub || true
  git reset --quiet --keep "$alt"
  rm -f data/radiohub.db-wal data/radiohub.db-shm
  cp "$SICHERUNGEN/$kopie" data/radiohub.db
  if docker compose build --quiet && docker compose up -d && antwortet; then abbruch "Neue Version lief nicht, $vorher läuft wieder"; fi
  abbruch "Neue Version lief nicht, $vorher startet auch nicht; Sicherung: sicherungen/vor-aktualisierung/$kopie"
}

einrichten() {
  voraussetzungen
  mkdir -p "$AUSTAUSCH"
  rm -f "$AUFTRAG"
  if [ "$(uname)" = "Darwin" ]; then
    mkdir -p "$(dirname "$PLIST")"
    cat > "$PLIST" <<PLISTENDE
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>de.radiohub.aktualisieren</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$SKRIPT</string><string>--auftrag</string></array>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>$PATH</string></dict>
  <key>WatchPaths</key><array><string>$AUFTRAG</string></array>
</dict></plist>
PLISTENDE
    launchctl unload "$PLIST" 2>/dev/null || true
    launchctl load "$PLIST"
  else
    local einheiten="$HOME/.config/systemd/user"
    mkdir -p "$einheiten"
    printf '[Unit]\nDescription=RadioHub aktualisieren\n\n[Service]\nType=oneshot\nExecStart=/bin/bash "%s" --auftrag\n' "$SKRIPT" > "$einheiten/$DIENST.service"
    printf '[Unit]\nDescription=Auftrag von RadioHub\n\n[Path]\nPathExists=%s\n\n[Install]\nWantedBy=default.target\n' "$AUFTRAG" > "$einheiten/$DIENST.path"
    systemctl --user daemon-reload
    systemctl --user enable --now "$DIENST.path"
    loginctl enable-linger "$(id -un)" 2>/dev/null || echo "Damit der Helfer auch ohne Anmeldung läuft: sudo loginctl enable-linger $(id -un)"
  fi
  melden bereit "Helfer eingerichtet"
}

entfernen() {
  if [ "$(uname)" = "Darwin" ]; then
    launchctl unload "$PLIST" 2>/dev/null || true
    rm -f "$PLIST"
  else
    systemctl --user disable --now "$DIENST.path" 2>/dev/null || true
    rm -f "$HOME/.config/systemd/user/$DIENST.service" "$HOME/.config/systemd/user/$DIENST.path"
    systemctl --user daemon-reload
  fi
  rm -f "$AUSTAUSCH/helfer.json" "$AUFTRAG"
  echo "Helfer entfernt"
}

case "${1:-}" in
  "") aktualisieren ;;
  --auftrag) [ -e "$AUFTRAG" ] || exit 0; rm -f "$AUFTRAG"; aktualisieren ;;
  --einrichten) einrichten ;;
  --entfernen) entfernen ;;
  *) echo "Aufruf: tools/aktualisieren.sh [--einrichten | --entfernen]" >&2; exit 2 ;;
esac
