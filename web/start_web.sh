#!/bin/bash
echo "========================================"
echo "启动 OKX Trading Web 前端"
echo "========================================"
echo ""

cd "$(dirname "$0")"

# 检查是否安装了 node_modules
if [ ! -d "node_modules" ]; then
    echo "正在安装依赖..."
    npm install
fi

# 启动开发服务器
echo ""
echo "正在启动前端开发服务器..."
echo "前端地址: http://localhost:5173"
echo ""
npm run dev

