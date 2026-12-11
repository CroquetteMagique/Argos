@echo off
cd /d "%~dp0.."
powershell -NoProfile -Command "$g=@{}; (Get-Counter '\GPU Process Memory(*)\Dedicated Usage').CounterSamples | ForEach-Object { $p=[int](($_.InstanceName -split '_')[1]); $g[$p]=[math]::Round($_.CookedValue/1MB) }; Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' } | ForEach-Object { 'PID {0} | VRAM {1} Mo | demarre {2} | {3}' -f $_.ProcessId,$g[[int]$_.ProcessId],$_.CreationDate,$_.CommandLine }" > tests\python_gpu.txt 2>&1
