@echo off
rem MongoDB Community 8.0, the local stand-in for Azure DocumentDB (Track C step 2, 5 Dec 2026): one server on
rem 127.0.0.1:27017 run as a one-machine replica set "rs0" (so a later step can use transactions), its data in
rem backend\data\mongo (git-ignored). Unpacked in C:\Users\asus\tools\mongodb (outside the repo; only mongod.exe kept).
rem First time only, from backend\: .venv\Scripts\python -m app.services.mirror init
rem The app copies into it when backend\.env has DB_MIRROR=mongo (services/mirror.py).
set HERE=%~dp0
if not exist "%HERE%..\data\mongo" mkdir "%HERE%..\data\mongo"
"C:\Users\asus\tools\mongodb\bin\mongod.exe" --replSet rs0 --bind_ip 127.0.0.1 --port 27017 --dbpath "%HERE%..\data\mongo" --quiet %*
