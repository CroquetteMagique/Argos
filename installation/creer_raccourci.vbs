' Cree le raccourci Argos (avec son icone) sur le bureau et dans le menu Demarrer.
Set fso = CreateObject("Scripting.FileSystemObject")
dir = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
Set sh = CreateObject("WScript.Shell")
target = sh.ExpandEnvironmentStrings("%SystemRoot%") & "\System32\wscript.exe"

For Each place In Array(sh.SpecialFolders("Desktop"), sh.SpecialFolders("Programs"))
  Set lnk = sh.CreateShortcut(place & "\Argos.lnk")
  lnk.TargetPath = target
  lnk.Arguments = """" & dir & "\Argos.vbs"""
  lnk.WorkingDirectory = dir
  lnk.IconLocation = dir & "\argos.ico,0"
  lnk.Description = "Demarrer Argos"
  lnk.Save
Next

MsgBox "Raccourci Argos cree sur le bureau et dans le menu Demarrer.", 64, "Argos"
