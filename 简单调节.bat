@echo off
chcp 65001 >nul
echo ========================================
echo   超简单节点位置调节工具
echo ========================================
echo.
echo 使用说明:
echo  Tab键 - 切换区域
echo  方向键 - 移动节点
echo  +/- - 调整步长
echo  S - 保存配置
echo  Q - 退出
echo.
echo ========================================
echo.

cd /d "%~dp0"
python tools\simple_adjuster.py
pause
