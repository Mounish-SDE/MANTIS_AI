Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\mouni\Documents\MANTIS_AI"
WshShell.Run "C:\Users\mouni\Documents\MANTIS_AI\venv\Scripts\pythonw.exe C:\Users\mouni\Documents\MANTIS_AI\main.py", 0, False