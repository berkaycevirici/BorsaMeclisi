@echo off
setlocal
echo Starting BorsaMeclisi Setup...

start "BorsaMeclisi Backend" /D "%~dp0backend" cmd /k ".\venv\Scripts\activate && uvicorn app.main:app --reload --port 8000"
start "BorsaMeclisi Frontend" /D "%~dp0frontend" cmd /k "npm run dev"

echo.
echo Backend  : http://localhost:8000
echo Frontend : http://localhost:5174
echo.
echo Both backend and frontend are starting...
echo (Vite port is fixed to 5174; CORS allowlist matches it.)

timeout /t 3 >nul
start "" http://localhost:5174

endlocal
