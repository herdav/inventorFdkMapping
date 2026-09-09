@echo off
rem Startet build.ps1 unabhaengig von der Ausfuehrungsrichtlinie des Systems.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0build.ps1" %*
