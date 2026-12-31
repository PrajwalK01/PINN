# FlightLab PINN M.Tech Presentation Demo Launcher
# Starts all services needed for presentation

Write-Host "======================================" -ForegroundColor Cyan
Write-Host "FlightLab PINN M.Tech Presentation" -ForegroundColor Cyan
Write-Host "Student: Prajwal K" -ForegroundColor Cyan
Write-Host "======================================" -ForegroundColor Cyan
Write-Host ""

$projectPath = "C:\Users\Prajwal K\OneDrive\Desktop\PINN"

# Check if already running
$dashboardRunning = Get-Process python -ErrorAction SilentlyContinue | Where-Object {$_.CommandLine -like "*app.py*"}
if ($dashboardRunning) {
    Write-Host "Dashboard already running. Stopping..." -ForegroundColor Yellow
    Stop-Process -Name python -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
}

Write-Host "1. Starting Flask Dashboard..." -ForegroundColor Yellow
Write-Host "   URL: http://127.0.0.1:5000" -ForegroundColor Gray
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$projectPath'; Write-Host 'FlightLab Dashboard' -ForegroundColor Cyan; python app.py"

Start-Sleep -Seconds 4

Write-Host ""
Write-Host "2. Starting Wind Injection Script..." -ForegroundColor Yellow
Write-Host "   Wind: N=3.0 m/s, E=1.5 m/s" -ForegroundColor Gray
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$projectPath'; Write-Host 'Wind Injection (Position Mode)' -ForegroundColor Cyan; python scripts\inject_wind.py --wind-n 3.0 --wind-e 1.5 --host 172.30.0.1"

Start-Sleep -Seconds 3

Write-Host ""
Write-Host "3. Opening Dashboard Pages..." -ForegroundColor Yellow

# Open browser tabs
Start-Process "http://127.0.0.1:5000"
Start-Sleep -Seconds 1

Start-Process "http://127.0.0.1:5000/px4"
Start-Sleep -Seconds 1

Start-Process "http://127.0.0.1:5000/wind"
Start-Sleep -Seconds 1

Write-Host ""
Write-Host "======================================" -ForegroundColor Green
Write-Host "Presentation Demo Ready!" -ForegroundColor Green
Write-Host "======================================" -ForegroundColor Green
Write-Host ""
Write-Host "Dashboard URLs:" -ForegroundColor Cyan
Write-Host "  Home:          http://127.0.0.1:5000" -ForegroundColor White
Write-Host "  PX4 Telemetry: http://127.0.0.1:5000/px4" -ForegroundColor White
Write-Host "  Wind Dynamics: http://127.0.0.1:5000/wind" -ForegroundColor White
Write-Host "  Live Sim:      http://127.0.0.1:5000/live" -ForegroundColor White
Write-Host "  Flight Replay: http://127.0.0.1:5000/replay" -ForegroundColor White
Write-Host ""
Write-Host "Current Status:" -ForegroundColor Cyan
Write-Host "  Phase 1: Complete (96-97/100)" -ForegroundColor Green
Write-Host "  Phase 2: LOO Validation Running" -ForegroundColor Yellow
Write-Host "  Phase 3: GNN Data Ready (7350 samples)" -ForegroundColor Yellow
Write-Host ""
Write-Host "Press Ctrl+C in each terminal to stop services" -ForegroundColor Gray
Write-Host ""
