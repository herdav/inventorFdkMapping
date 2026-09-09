Imports Inventor

' =====================================================================================
' ThisRule - stand-in for the class iLogic wraps a rule in
' -------------------------------------------------------------------------------------
' Inside Inventor a rule sees ThisApplication and Logger as members of the class
' iLogic generates around the rule text.  check-rule.ps1 places the rule text into
' the other half of this partial class (generated\RuleWrapped.vb), so the rule
' compiles here exactly as written.  Shared, so that the nested rule class reaches
' them without an instance.
' =====================================================================================
Partial Public Class ThisRule
    Public Shared ThisApplication As Inventor.Application
    Public Shared Logger As New LoggerStub()
End Class

' The iLogic logger, reduced to what the rule uses. Writes to the console.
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
