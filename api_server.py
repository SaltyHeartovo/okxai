"""
FastAPI服务器 - 为前端提供OKX账户数据API
"""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import yaml
import os
import sys
import time
import threading
from collections import deque
from datetime import datetime, timedelta
from typing import Dict, Any, List

# 添加src目录到路径
sys.path.insert(0, os.path.dirname(__file__))

from src.okx_client import OKXClient, INSTRUMENTS, contracts_to_coin_amount
from src.data_collector import DataCollector
from src.utils import setup_logger

app = FastAPI(title="OKX Trading API", version="1.0.0")

# 配置CORS，允许前端访问
# 允许的来源列表（根据部署环境自动配置）
allowed_origins = [
    "http://localhost:5173",  # 开发环境Vite
    "http://localhost:3000",  # 备用端口
    "http://127.0.0.1:5173",
    "http://127.0.0.1:3000",
    "http://119.28.17.103",  # 公网IP（无端口）
    "http://119.28.17.103:5173",  # 公网IP + Vite端口
    "http://119.28.17.103:3000",  # 公网IP + 备用端口
    "http://119.28.17.103:80",  # 公网IP + HTTP默认端口
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 全局变量存储客户端
okx_client = None
data_collector = None
logger = None

# 存储最近7天的余额历史数据（每小时一条）
balance_history = deque(maxlen=7*24)  # 最多168条记录
history_lock = threading.Lock()

# 存储AI决策历史记录（最近50条）
ai_decisions_history = deque(maxlen=50)
decisions_lock = threading.Lock()


class AccountBalance(BaseModel):
    """账户余额响应模型"""
    total_equity: float
    available_balance: float
    margin_used: float
    margin_ratio: float
    unrealized_pnl: float
    timestamp: str


class PositionInfo(BaseModel):
    """持仓信息模型"""
    symbol: str
    side: str
    quantity: float       # 真实币数量
    contracts: float      # 合约张数
    entry_price: float
    current_price: float
    unrealized_pnl: float
    unrealized_pnl_ratio: float
    leverage: float


class MarketData(BaseModel):
    """市场数据模型"""
    symbol: str
    price: float
    change_24h: float
    high_24h: float
    low_24h: float
    volume_24h: float


class HistoricalPositionInfo(BaseModel):
    """历史持仓信息模型"""
    symbol: str
    side: str
    quantity: float
    contracts: float
    entry_price: float
    close_price: float
    pnl: float
    pnl_ratio: float
    leverage: float
    open_time: str
    close_time: str
    close_type: str


class AIDecisionRecord(BaseModel):
    """AI决策记录模型"""
    timestamp: str
    analysis: str
    actions_count: int
    actions_summary: str
    actions: List[Dict[str, Any]]  # 完整的操作列表


def load_config():
    """加载配置文件"""
    config_path = 'config/config.yaml'
    if not os.path.exists(config_path):
        raise Exception(f"配置文件不存在: {config_path}")
    
    with open(config_path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def collect_balance_history():
    """后台任务：每小时采集一次余额数据"""
    global data_collector, logger, balance_history
    
    # 等待data_collector初始化
    while data_collector is None:
        time.sleep(1)
    
    if logger:
        logger.info("余额历史数据采集线程已启动")
    
    while True:
        try:
            if data_collector:
                account_info = data_collector.collect_account_info()
                with history_lock:
                    balance_history.append({
                        'timestamp': datetime.now().isoformat(),
                        'total_equity': account_info.get('total_equity', 0)
                    })
                    if logger:
                        logger.info(f"已采集余额数据: {account_info.get('total_equity', 0):.2f} USDT (共 {len(balance_history)} 条)")
            
            # 每小时执行一次
            time.sleep(3600)
            
        except Exception as e:
            if logger:
                logger.error(f"采集历史数据失败: {e}")
            time.sleep(60)  # 出错后1分钟重试


@app.on_event("startup")
async def startup_event():
    """启动时初始化OKX客户端"""
    global okx_client, data_collector, logger
    
    try:
        # 加载配置
        config = load_config()
        
        # 设置日志
        logger = setup_logger('logs/api_server.log', 'INFO', True)
        logger.info("正在启动API服务器...")
        
        # 初始化OKX客户端
        okx_config = config['okx']
        okx_client = OKXClient(
            api_key=okx_config['api_key'],
            secret_key=okx_config['secret_key'],
            passphrase=okx_config['passphrase'],
            base_url=okx_config.get('base_url', 'https://www.okx.com'),
            simulated=okx_config.get('simulated', True),
            logger=logger
        )
        
        # 初始化数据收集器
        trading_config = config.get('trading', {})
        symbols = trading_config.get('symbols', ['BTC', 'ETH'])
        
        data_collector = DataCollector(
            okx_client=okx_client,
            symbols=symbols,
            logger=logger
        )
        
        # 启动余额历史数据采集线程
        history_thread = threading.Thread(target=collect_balance_history, daemon=True)
        history_thread.start()
        logger.info("✓ 余额历史数据采集线程已启动")
        
        logger.info("✓ API服务器启动成功")
        
    except Exception as e:
        print(f"启动失败: {e}")
        raise


@app.get("/")
async def root():
    """根路径"""
    return {
        "message": "OKX Trading API Server",
        "version": "1.0.0",
        "status": "running"
    }


@app.get("/api/account/balance", response_model=AccountBalance)
async def get_account_balance():
    """获取账户余额"""
    try:
        if not data_collector:
            raise HTTPException(status_code=500, detail="数据收集器未初始化")
        
        account_info = data_collector.collect_account_info()
        
        from datetime import datetime
        return AccountBalance(
            total_equity=account_info.get('total_equity', 0),
            available_balance=account_info.get('available_balance', 0),
            margin_used=account_info.get('margin_used', 0),
            margin_ratio=account_info.get('margin_ratio', 0),
            unrealized_pnl=account_info.get('unrealized_pnl', 0),
            timestamp=datetime.now().isoformat()
        )
    
    except Exception as e:
        logger.error(f"获取账户余额失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/positions", response_model=List[PositionInfo])
async def get_positions():
    """获取持仓信息"""
    try:
        if not data_collector:
            raise HTTPException(status_code=500, detail="数据收集器未初始化")
        
        positions = data_collector.collect_positions()
        
        return [
            PositionInfo(
                symbol=pos['symbol'],
                side=pos['side'],
                quantity=pos['quantity'],      # 真实币数量
                contracts=pos['contracts'],    # 合约张数
                entry_price=pos['entry_price'],
                current_price=pos['current_price'],
                unrealized_pnl=pos['unrealized_pnl'],
                unrealized_pnl_ratio=pos['unrealized_pnl_ratio'],
                leverage=pos['leverage']
            )
            for pos in positions
        ]
    
    except Exception as e:
        logger.error(f"获取持仓信息失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/positions/history", response_model=List[HistoricalPositionInfo])
async def get_positions_history():
    """获取历史持仓信息（最近3个月）"""
    try:
        if not okx_client:
            raise HTTPException(status_code=500, detail="OKX客户端未初始化")
        
        history_data = okx_client.get_positions_history(inst_type='SWAP', limit=100)
        
        result = []
        for pos in history_data:
            inst_id = pos.get('instId', '')
            
            # 找到对应的币种符号
            symbol = None
            for sym, iid in INSTRUMENTS.items():
                if iid == inst_id:
                    symbol = sym
                    break
            
            if not symbol:
                continue
            
            # 解析持仓方向
            pos_side = pos.get('posSide', 'net')
            direction = pos.get('direction', '')
            
            # 确定做多/做空
            if pos_side == 'long' or direction == 'long':
                side = 'long'
            elif pos_side == 'short' or direction == 'short':
                side = 'short'
            else:
                # 从pos数值判断（已废弃的单向持仓模式）
                pos_val = float(pos.get('pos', 0))
                side = 'long' if pos_val > 0 else 'short'
            
            # 计算真实币数量
            close_avg_px = float(pos.get('closeAvgPx', 0))
            realized_pnl = float(pos.get('realizedPnl', 0))
            
            # 历史持仓API返回的字段：
            # closeTotalPos: 平仓数量（合约张数）
            # pos: 可能为0（已平仓）
            # 优先使用closeTotalPos，如果没有则用pos
            pos_qty = abs(float(pos.get('closeTotalPos', 0)))
            if pos_qty == 0:
                pos_qty = abs(float(pos.get('pos', 0)))
            
            # 转换为币数量（使用CONTRACT_SIZE）
            quantity = contracts_to_coin_amount(symbol, pos_qty)
            
            result.append(HistoricalPositionInfo(
                symbol=symbol,
                side=side,
                quantity=quantity,
                contracts=pos_qty,
                entry_price=float(pos.get('openAvgPx', 0)),
                close_price=close_avg_px,
                pnl=realized_pnl,
                pnl_ratio=float(pos.get('pnlRatio', 0)),
                leverage=float(pos.get('lever', 0)),
                open_time=pos.get('cTime', ''),
                close_time=pos.get('uTime', ''),
                close_type=pos.get('type', 'unknown')
            ))
        
        if logger:
            logger.debug(f"成功获取{len(result)}条历史持仓记录")
        
        return result
    
    except Exception as e:
        if logger:
            logger.error(f"获取历史持仓失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/market/data", response_model=List[MarketData])
async def get_market_data():
    """获取市场数据（代理OKX API，避免前端CORS问题）"""
    try:
        if not okx_client:
            raise HTTPException(status_code=500, detail="OKX客户端未初始化")
        
        # 直接从后端获取OKX市场数据，避免前端跨域问题
        symbols = ['BTC', 'ETH', 'BNB', 'DOGE', 'XRP', 'SOL', 'BCH', 'LTC', 'TRUMP']
        tickers = okx_client.get_tickers('SWAP')
        
        result = []
        for symbol in symbols:
            inst_id = f"{symbol}-USDT-SWAP"
            ticker = next((t for t in tickers if t.get('instId') == inst_id), None)
            
            if ticker:
                result.append(MarketData(
                    symbol=symbol,
                    price=float(ticker.get('last', 0)),
                    change_24h=float(ticker.get('changeUtc', 0)),
                    high_24h=float(ticker.get('high24h', 0)),
                    low_24h=float(ticker.get('low24h', 0)),
                    volume_24h=float(ticker.get('vol24h', 0))
                ))
        
        if logger:
            logger.debug(f"成功获取{len(result)}个币种的市场数据")
        
        return result
    
    except Exception as e:
        if logger:
            logger.error(f"获取市场数据失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/account/balance/history")
async def get_balance_history():
    """获取账户余额历史数据（最近7天）"""
    try:
        with history_lock:
            return list(balance_history)
    except Exception as e:
        if logger:
            logger.error(f"获取历史数据失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/ai/decisions/history")
async def get_ai_decisions_history():
    """获取AI决策历史记录"""
    try:
        with decisions_lock:
            return list(ai_decisions_history)
    except Exception as e:
        if logger:
            logger.error(f"获取AI决策历史失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


class AIDecisionInput(BaseModel):
    """AI决策输入模型"""
    analysis: str
    actions: List[Dict[str, Any]]
    confidence: float = 0.0  # 决策置信度


@app.post("/api/ai/decisions/record")
async def record_ai_decision(decision_input: AIDecisionInput):
    """记录AI决策（由交易机器人调用）"""
    try:
        analysis = decision_input.analysis
        actions = decision_input.actions
        confidence = decision_input.confidence
        
        # 生成操作摘要
        actions_summary = []
        for action in actions[:3]:  # 只显示前3个操作
            action_type = action.get('action', '')
            symbol = action.get('symbol', '')
            if action_type == 'open_long':
                actions_summary.append(f"开多 {symbol}")
            elif action_type == 'open_short':
                actions_summary.append(f"开空 {symbol}")
            elif action_type == 'close_position':
                actions_summary.append(f"平仓 {symbol}")
            elif action_type == 'adjust_leverage':
                actions_summary.append(f"调整杠杆 {symbol}")
        
        if len(actions) > 3:
            actions_summary.append(f"等{len(actions)}项操作")
        
        summary_text = "、".join(actions_summary) if actions_summary else "观望"
        
        # 保存到历史记录
        with decisions_lock:
            ai_decisions_history.append({
                'timestamp': datetime.now().isoformat(),
                'analysis': analysis,  # 保存完整分析（思考模式下包含思考过程）
                'actions_count': len(actions),
                'actions_summary': summary_text,
                'actions': actions,  # 保存完整操作列表
                'confidence': confidence  # 保存置信度
            })
        
        if logger:
            logger.info(f"已记录AI决策: {summary_text}")
        
        return {"status": "success"}
    
    except Exception as e:
        if logger:
            logger.error(f"记录AI决策失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/health")
async def health_check():
    """健康检查"""
    return {
        "status": "healthy",
        "okx_client_initialized": okx_client is not None,
        "data_collector_initialized": data_collector is not None,
        "balance_history_count": len(balance_history),
        "ai_decisions_count": len(ai_decisions_history)
    }


if __name__ == "__main__":
    import uvicorn
    print("=" * 80)
    print("OKX Trading API Server")
    print("=" * 80)
    print("API文档: http://localhost:8000/docs")
    print("API地址: http://localhost:8000/api/")
    print("=" * 80)
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")

