@echo off
rem Startet install.ps1 unabhaengig von der Ausfuehrungsrichtlinie des Systems.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
