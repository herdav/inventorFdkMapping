Imports Inventor

' =====================================================================================
' ThisRule - Platzhalter fuer die Klasse, in die iLogic eine Regel einpackt
' -------------------------------------------------------------------------------------
' In Inventor sieht eine Regel ThisApplication und Logger als Mitglieder der Klasse,
' die iLogic um den Regeltext erzeugt.  check-rule.ps1 setzt den Regeltext in die
' andere Haelfte dieser Partial Class (generated\RuleWrapped.vb), so kompiliert die
' Regel hier genau so, wie sie geschrieben ist.  Shared, damit die verschachtelte
' Regelklasse sie ohne Instanz erreicht.
' =====================================================================================
Partial Public Class ThisRule
    Public Shared ThisApplication As Inventor.Application
    Public Shared Logger As New LoggerStub()
End Class

' Der iLogic-Logger, reduziert auf das, was die Regel braucht. Schreibt auf die Konsole.
Public Class LoggerStub
    Public Sub Info(ByVal message As String)
        Console.WriteLine("  [rule] " & message)
    End Sub
    Public Sub Warn(ByVal message As String)
        Console.WriteLine("  [rule] WARN " & message)
    End Sub
    Public Sub [Error](ByVal message As String)
        Console.WriteLine("  [rule] ERROR " & message)
    End Sub
    Public Sub Debug(ByVal message As String)
        Console.WriteLine("  [rule] " & message)
    End Sub
    Public Sub Trace(ByVal message As String)
        Console.WriteLine("  [rule] " & message)
    End Sub
End Class
