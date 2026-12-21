@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Minecraft 26.3 - 一键同步服务器最新模组与配置 (三通道高可用签名版)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0updater\sync_client_updates.ps1"
echo.
pause
