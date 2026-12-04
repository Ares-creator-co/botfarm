' Monster launcher — no console window, no commands.
' Used by the desktop shortcut. On a first run it installs the local runtime
' and builds the app by itself, then starts it.
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
root = fso.GetParentFolderName(WScript.ScriptFullName)
exe = root & "\node_modules\electron\dist\electron.exe"

If Not fso.FileExists(exe) Or Not fso.FileExists(root & "\dist\index.html") Then
  answer = MsgBox("Monster needs its one-time setup on this PC." & vbCrLf & vbCrLf & _
    "It installs the local app runtime and builds the app. " & _
    "Takes a few minutes, happens once, and nothing leaves this machine." & vbCrLf & vbCrLf & _
    "Set it up now?", vbOKCancel + vbQuestion, "Monster")
  If answer <> vbOK Then WScript.Quit 0

  If Not fso.FileExists(root & "\node_modules\@types\node") Then
    ' A plain install, no window: npm install && npm run build.
    rc = sh.Run("cmd /c """ & root & "\Install.bat"" /auto", 0, True)
  Else
    rc = sh.Run("cmd /c cd /d """ & root & """ && npm run build", 0, True)
  End If

  If Not fso.FileExists(root & "\dist\index.html") Then
    MsgBox "Setup did not finish." & vbCrLf & vbCrLf & _
      "Run Install.bat in " & root & " to see what went wrong.", vbExclamation, "Monster"
    WScript.Quit 1
  End If
End If

' Window style 1, not 0: a hidden start makes Electron inherit hidden and its
' first window never appears (and Start-Minimized is handled by the app instead).
sh.CurrentDirectory = root
sh.Run """" & exe & """ .", 1, False
