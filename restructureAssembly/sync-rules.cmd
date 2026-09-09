@echo off
rem Startet sync-rules.ps1 unabhaengig von der Ausfuehrungsrichtlinie des Systems.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0sync-rules.ps1" %*
