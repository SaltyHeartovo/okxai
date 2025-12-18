@echo off
echo ========================================
echo 启动 OKX Trading API Server
echo ========================================
echo.

cd /d %~dp0

:: 激活虚拟环境
if exist venv\Scripts\activate.bat (
    call venv\Scripts\activate.bat
) else (
    echo 错误: 虚拟环境不存在，请先运行 pip install -r requirements.txt
    pause
    exit /b 1
)

:: 检查是否安装了 FastAPI 和 Uvicorn
python -c "import fastapi" 2>nul
if errorlevel 1 (
    echo 正在安装 FastAPI 和 Uvicorn...
    pip install fastapi uvicorn
)

:: 启动 API 服务器
echo.
echo 正在启动 API 服务器...
echo API 文档地址: http://localhost:8000/docs
echo API 基础地址: http://localhost:8000/api/
echo.
python api_server.py

pause

