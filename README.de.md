# claude-pick

[English](README.md) · [简体中文](README.zh-CN.md) · Deutsch

Ich nutze diesen Terminal-Picker, um eine lokale Claude-Code-Session über ihren Titel, ihr Arbeitsverzeichnis oder ihre Session-ID zu finden. Er zeigt die zuletzt geänderte Session zuerst an, mit Projektordner, Dateigröße und Änderungszeit neben jedem Titel.

## Aus einem Clone starten

Ich habe diese Befehle im Verzeichnis des Repositorys unter macOS mit Python 3.9.6 und 3.14.6 getestet. Der Picker nutzt das Python-Modul `curses`. Ich kann die Liste ausgeben, ohne mich anzumelden oder eine Session zu öffnen.

```sh
./claude-pick --list
```

Jede Zeile zeigt die ersten acht Zeichen der Session-ID und bis zu 60 Zeichen des Titels. Die letzte Zeile nennt die Anzahl der Sessions.

Um eine Session auszuwählen, öffne ich den Picker in einem Terminal.

```sh
./claude-pick
```

Ich tippe, um die Liste zu filtern, wähle mit den Pfeiltasten eine Zeile, drücke Enter zum Fortsetzen oder Esc zum Beenden. Zum Fortsetzen brauche ich eine funktionierende Claude-Code-Installation in meinem `PATH`. Der Picker übergibt `--resume` und die vollständige Session-ID an `claude`. Er verwendet das gespeicherte Arbeitsverzeichnis, wenn es absolut und erreichbar ist. Andernfalls bleibt er in dem Verzeichnis, in dem ich den Picker gestartet habe.

Der Picker fordert Remote Control nur an, wenn ich ihn mit diesem Flag starte. Meine Claude-Code-Installation muss `--remote-control` unterstützen, damit diese Option funktioniert.

```sh
./claude-pick --remote-control
```

## Eine Kopie installieren

Um eine Kopie in meinem lokalen bin-Verzeichnis zu haben, führe ich diese Befehle im Clone aus.

```sh
mkdir -p "$HOME/.local/bin"
install -m 755 ./claude-pick "$HOME/.local/bin/claude-pick"
"$HOME/.local/bin/claude-pick" --list
```

## Was der Picker liest

Meine Session-Logs liegen unter `~/.claude/projects`. Der Picker liest nicht leere `.jsonl`-Dateien direkt in jedem sichtbaren Projektverzeichnis. Er verwendet den letzten nicht leeren benutzerdefinierten Titel, dann die letzte nicht leere Zusammenfassung, dann den Text der ersten nicht leeren Benutzernachricht. Fehlen alle drei, zeigt er `(untitled)` an.

Der erste Scan liest jedes Log. Spätere Scans übernehmen Titel und Arbeitsverzeichnisse aus `~/.cache/claude-pick-v3.json` für Dateien, deren Metadaten noch übereinstimmen. Dieser Cache kann Text aus der ersten Benutzernachricht enthalten.

## Offline-Test

Ich führe die Testsuite im Clone aus.

```sh
python3 tests/smoke.py
```

Sie nutzt synthetische Logs, temporäre Home-Verzeichnisse, ein simuliertes Terminal und einen Platzhalter für `claude`.
