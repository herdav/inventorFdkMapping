@echo off
rem Startet check-rule.ps1 unabhaengig von der Ausfuehrungsrichtlinie des Systems.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0check-rule.ps1" %*
