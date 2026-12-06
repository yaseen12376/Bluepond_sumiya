@echo off
rem Azurite, the local Azure Blob stand-in (Track C, 5 Dec 2026): Blob only, on 127.0.0.1:10000, its data in
rem backend\data\azurite (git-ignored). Installed with npm in C:\Users\asus\tools\azurite (outside the repo).
rem The app uses it when backend\.env has STORAGE_BACKEND=blob (services/blob.py: UseDevelopmentStorage=true).
set HERE=%~dp0
if not exist "%HERE%..\data\azurite" mkdir "%HERE%..\data\azurite"
"C:\Users\asus\tools\azurite\node_modules\.bin\azurite-blob.cmd" --blobHost 127.0.0.1 --blobPort 10000 --location "%HERE%..\data\azurite" --silent %*
