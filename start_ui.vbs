Option Explicit

Dim fso, sh, base, url
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
base = fso.GetParentFolderName(WScript.ScriptFullName)
url = "http://127.0.0.1:8765/"

Function IsUp(target)
  Dim http
  IsUp = False
  On Error Resume Next
  Set http = CreateObject("MSXML2.XMLHTTP")
  http.Open "GET", target, False
  http.Send
  If Err.Number = 0 Then
    If http.Status = 200 Then IsUp = True
  End If
  Err.Clear
  On Error GoTo 0
End Function

If Not IsUp(url) Then
  sh.CurrentDirectory = base
  sh.Run "cmd /c python web\server.py --port 8765", 0, False
  Dim i, ok
  ok = False
  For i = 1 To 40
    WScript.Sleep 500
    If IsUp(url) Then
      ok = True
      Exit For
    End If
  Next
  If Not ok Then
    MsgBox "Frontend failed to start. Check Python and port 8765.", vbExclamation, "Baseline UI"
    WScript.Quit 1
  End If
End If

sh.Run url, 1, False
