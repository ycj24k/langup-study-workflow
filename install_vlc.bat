@echo off
echo 正在下载并安装 VLC 播放器...
echo.

REM 创建临时目录
if not exist "temp" mkdir temp
cd temp

REM 下载 VLC 安装包
echo 下载 VLC 安装包...
powershell -Command "Invoke-WebRequest -Uri 'https://download.videolan.org/pub/videolan/vlc/last/win64/vlc-3.0.20-win64.exe' -OutFile 'vlc-installer.exe'"

if exist "vlc-installer.exe" (
    echo VLC 下载成功，开始安装...
    echo 请在弹出的安装窗口中完成 VLC 的安装
    vlc-installer.exe /S
    echo VLC 安装完成
) else (
    echo VLC 下载失败，请手动下载安装
    echo 下载地址: https://www.videolan.org/vlc/download-windows.html
)

cd ..
echo 安装完成，请重启程序以使用 VLC 播放功能
pause
