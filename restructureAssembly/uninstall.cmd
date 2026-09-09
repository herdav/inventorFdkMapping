@echo off
rem Startet uninstall.ps1 unabhaengig von der Ausfuehrungsrichtlinie des Systems.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0uninstall.ps1" %*
