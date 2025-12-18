"""
OKX API客户端
实现OKX交易所API的封装，包括签名认证、市场数据获取、账户查询、交易操作
"""
import hmac
import hashlib
import base64
import json
import time
from datetime import datetime
import requests


# 支持的合约产品ID映射
INSTRUMENTS = {
    'BTC': 'BTC-USDT-SWAP',
    'ETH': 'ETH-USDT-SWAP',
    'DOGE': 'DOGE-USDT-SWAP',
    'TRUMP': 'TRUMP-USDT-SWAP',
    'XRP': 'XRP-USDT-SWAP',
    'SOL': 'SOL-USDT-SWAP',
    'BCH': 'BCH-USDT-SWAP',
    'BNB': 'BNB-USDT-SWAP',
    'LTC': 'LTC-USDT-SWAP'
}

# 合约面值（每张合约代表的币数量）
# 用于将币数量转换为合约张数
# 数据来源: OKX官方文档 https://www.okx.com/trade-market/info/swap
CONTRACT_SIZE = {
    'BTC': 0.01,   # 1张 = 0.01 BTC
    'ETH': 0.1,    # 1张 = 0.1 ETH
    'BNB': 0.1,    # 1张 = 0.1 BNB
    'SOL': 1,      # 1张 = 1 SOL
    'DOGE': 100,   # 1张 = 100 DOGE
    'XRP': 10,     # 1张 = 10 XRP
    'BCH': 0.1,    # 1张 = 0.1 BCH
    'LTC': 0.1,    # 1张 = 0.1 LTC
    'TRUMP': 1,    # 1张 = 1 TRUMP (请在OKX交易所确认)
}

# 用于记录已警告过的未定义币种（避免重复警告）
_warned_symbols = set()


def coin_amount_to_contracts(symbol: str, coin_amount: float) -> int:
    """
    将币数量转换为合约张数（取整）
    
    Args:
        symbol: 币种符号（如'BTC'）
        coin_amount: 币的数量（如0.5）
    
    Returns:
        合约张数（整数，如50）
    """
    global _warned_symbols
    contract_size = CONTRACT_SIZE.get(symbol)
    
    if contract_size is None:
        # 合约面值未定义，记录警告（每个币种只警告一次）
        if symbol not in _warned_symbols:
            import sys
            print(f"⚠️  警告: 币种 {symbol} 的合约面值未定义，使用默认值1.0", file=sys.stderr)
            print(f"   请在 okx_client.py 的 CONTRACT_SIZE 字典中添加正确的合约面值", file=sys.stderr)
            _warned_symbols.add(symbol)
        contract_size = 1  # 默认值
    
    contracts = coin_amount / contract_size
    # 四舍五入为整数（OKX要求合约张数必须是整数）
    return round(contracts)


def contracts_to_coin_amount(symbol: str, contracts: float) -> float:
    """
    将合约张数转换为币数量
    
    Args:
        symbol: 币种符号
        contracts: 合约张数
    
    Returns:
        币的数量
    """
    contract_size = CONTRACT_SIZE.get(symbol, 1)
    return contracts * contract_size


class OKXClient:
    """OKX API客户端"""
    
    def __init__(self, api_key, secret_key, passphrase, base_url='https://www.okx.com', simulated=True, logger=None):
        """
        初始化OKX客户端
        
        Args:
            api_key: API Key
            secret_key: Secret Key
            passphrase: API密码短语
            base_url: API基础URL
            simulated: 是否使用模拟盘
            logger: 日志对象
        """
        self.api_key = api_key
        self.secret_key = secret_key
        self.passphrase = passphrase
        self.base_url = base_url
        self.simulated = simulated
        self.logger = logger
        
        # 设置请求头
        self.headers = {
            'Content-Type': 'application/json',
            'OK-ACCESS-KEY': self.api_key,
        }
        
        if self.simulated:
            self.headers['x-simulated-trading'] = '1'
    
    def _generate_signature(self, timestamp, method, request_path, body=''):
        """
        生成API请求签名
        
        Args:
            timestamp: 时间戳
            method: HTTP方法（GET/POST）
            request_path: 请求路径
            body: 请求体
        
        Returns:
            签名字符串
        """
        if body:
            body = json.dumps(body) if isinstance(body, dict) else body
        else:
            body = ''
        
        message = timestamp + method + request_path + body
        mac = hmac.new(
            self.secret_key.encode('utf-8'),
            message.encode('utf-8'),
            hashlib.sha256
        )
        return base64.b64encode(mac.digest()).decode('utf-8')
    
    def _request(self, method, endpoint, params=None, data=None, max_retries=3):
        """
        发送HTTP请求
        
        Args:
            method: HTTP方法
            endpoint: API端点
            params: URL参数
            data: 请求体数据
            max_retries: 最大重试次数
        
        Returns:
            响应JSON数据
        """
        url = self.base_url + endpoint
        
        for attempt in range(max_retries):
            try:
                # 生成时间戳
                timestamp = datetime.utcnow().isoformat(timespec='milliseconds') + 'Z'
                
                # 构建请求路径（包含查询参数）
                request_path = endpoint
                if params:
                    query_string = '&'.join([f"{k}={v}" for k, v in params.items()])
                    request_path = f"{endpoint}?{query_string}"
                
                # 生成签名
                body = data if data else ''
                sign = self._generate_signature(timestamp, method.upper(), request_path, body)
                
                # 设置请求头
                headers = self.headers.copy()
                headers['OK-ACCESS-SIGN'] = sign
                headers['OK-ACCESS-TIMESTAMP'] = timestamp
                headers['OK-ACCESS-PASSPHRASE'] = self.passphrase
                
                # 发送请求
                if method.upper() == 'GET':
                    response = requests.get(url, headers=headers, params=params, timeout=10)
                elif method.upper() == 'POST':
                    response = requests.post(url, headers=headers, json=data, timeout=10)
                else:
                    raise ValueError(f"不支持的HTTP方法: {method}")
                
                # 检查响应
                response.raise_for_status()
                result = response.json()
                
                # 检查OKX API返回码
                if result.get('code') != '0':
                    error_msg = result.get('msg', '未知错误')
                    if self.logger:
                        self.logger.error(f"OKX API错误: {error_msg}, 完整响应: {result}")
                    raise Exception(f"OKX API错误: {error_msg}")
                
                return result
                
            except requests.exceptions.RequestException as e:
                if self.logger:
                    self.logger.warning(f"请求失败 (尝试 {attempt + 1}/{max_retries}): {e}")
                if attempt == max_retries - 1:
                    raise
                time.sleep(2 ** attempt)  # 指数退避
            except Exception as e:
                if self.logger:
                    self.logger.error(f"请求异常: {e}")
                raise
    
    def get_tickers(self, inst_type='SWAP'):
        """
        获取所有产品行情信息
        
        Args:
            inst_type: 产品类型，SWAP为永续合约
        
        Returns:
            行情数据列表
        """
        endpoint = '/api/v5/market/tickers'
        params = {'instType': inst_type}
        result = self._request('GET', endpoint, params=params)
        return result.get('data', [])
    
    def get_ticker(self, inst_id):
        """
        获取单个产品行情
        
        Args:
            inst_id: 产品ID，如BTC-USDT-SWAP
        
        Returns:
            行情数据
        """
        endpoint = '/api/v5/market/ticker'
        params = {'instId': inst_id}
        result = self._request('GET', endpoint, params=params)
        data = result.get('data', [])
        return data[0] if data else None
    
    def get_candles(self, inst_id, bar='15m', limit=100):
        """
        获取K线数据
        
        Args:
            inst_id: 产品ID
            bar: K线周期，如1m, 5m, 15m, 1H, 4H, 1D
            limit: 数据条数
        
        Returns:
            K线数据列表
        """
        endpoint = '/api/v5/market/candles'
        params = {
            'instId': inst_id,
            'bar': bar,
            'limit': str(limit)
        }
        result = self._request('GET', endpoint, params=params)
        return result.get('data', [])
    
    def get_account_balance(self):
        """
        获取账户余额
        
        Returns:
            账户余额数据
        """
        endpoint = '/api/v5/account/balance'
        result = self._request('GET', endpoint)
        return result.get('data', [])
    
    def get_positions(self, inst_type='SWAP'):
        """
        获取持仓信息
        
        Args:
            inst_type: 产品类型
        
        Returns:
            持仓数据列表
        """
        endpoint = '/api/v5/account/positions'
        params = {'instType': inst_type}
        result = self._request('GET', endpoint, params=params)
        return result.get('data', [])
    
    def get_position(self, inst_id):
        """
        获取特定产品的持仓
        
        Args:
            inst_id: 产品ID
        
        Returns:
            持仓数据或None
        """
        positions = self.get_positions()
        for pos in positions:
            if pos.get('instId') == inst_id:
                return pos
        return None
    
    def place_order(self, inst_id, side, order_type, size, price=None, reduce_only=False, pos_side=None):
        """
        下单
        
        Args:
            inst_id: 产品ID
            side: 方向，buy或sell
            order_type: 订单类型，market(市价)或limit(限价)
            size: 数量
            price: 价格（限价单必填）
            reduce_only: 是否只减仓
            pos_side: 持仓方向，long/short（双向持仓模式需要）
        
        Returns:
            订单数据
        """
        endpoint = '/api/v5/trade/order'
        
        data = {
            'instId': inst_id,
            'tdMode': 'cross',  # 全仓模式
            'side': side,
            'ordType': order_type,
            'sz': str(size),
        }
        
        # 对于合约交易，如果是双向持仓模式需要指定posSide
        # 如果不指定，默认使用单向持仓模式（net）
        if pos_side:
            data['posSide'] = pos_side
        
        if price:
            data['px'] = str(price)
        
        if reduce_only:
            data['reduceOnly'] = 'true'
        
        result = self._request('POST', endpoint, data=data)
        return result.get('data', [])
    
    def _is_net_mode(self, inst_id=None):
        """
        检测是否为单向持仓模式（账户级别的设置）
        
        Args:
            inst_id: 产品ID（可选）
        
        Returns:
            True表示单向持仓模式，False表示双向持仓模式
        """
        # 持仓模式是账户级别的，不是币种级别的
        # 优先检查指定币种的持仓
        if inst_id:
            position = self.get_position(inst_id)
            if position:
                pos_side = position.get('posSide', 'net')
                return pos_side == 'net'
        
        # 如果指定币种没有持仓，查询所有持仓来判断账户模式
        try:
            all_positions = self.get_positions()
            if all_positions and len(all_positions) > 0:
                # 从任何一个持仓判断账户的持仓模式
                pos_side = all_positions[0].get('posSide', 'net')
                is_net = pos_side == 'net'
                if self.logger:
                    mode_name = "单向持仓" if is_net else "双向持仓"
                    self.logger.debug(f"检测到账户持仓模式: {mode_name}")
                return is_net
        except Exception as e:
            if self.logger:
                self.logger.warning(f"检测持仓模式失败: {e}")
        
        # 如果完全没有持仓，通过账户配置API判断
        # 由于OKX的账户模式API可能需要额外权限，这里默认使用双向持仓模式
        # 因为根据用户的错误，他们使用的是双向持仓模式
        if self.logger:
            self.logger.warning("无法确定持仓模式，默认使用双向持仓模式（long/short）")
        return False  # 默认双向持仓模式
    
    def open_long(self, inst_id, size, price=None):
        """
        开多仓（兼容单向和双向持仓模式）
        
        Args:
            inst_id: 产品ID
            size: 数量
            price: 价格（None为市价单）
        
        Returns:
            订单数据
        """
        order_type = 'limit' if price else 'market'
        # 检测持仓模式
        is_net_mode = self._is_net_mode(inst_id)
        # 单向持仓模式不传posSide，双向持仓需要传
        return self.place_order(inst_id, 'buy', order_type, size, price, 
                              pos_side=None if is_net_mode else 'long')
    
    def open_short(self, inst_id, size, price=None):
        """
        开空仓（兼容单向和双向持仓模式）
        
        Args:
            inst_id: 产品ID
            size: 数量
            price: 价格（None为市价单）
        
        Returns:
            订单数据
        """
        order_type = 'limit' if price else 'market'
        # 检测持仓模式
        is_net_mode = self._is_net_mode(inst_id)
        # 单向持仓模式不传posSide，双向持仓需要传
        return self.place_order(inst_id, 'sell', order_type, size, price, 
                              pos_side=None if is_net_mode else 'short')
    
    def close_long(self, inst_id, size, price=None):
        """
        平多仓
        
        Args:
            inst_id: 产品ID
            size: 数量
            price: 价格（None为市价单）
        
        Returns:
            订单数据
        """
        order_type = 'limit' if price else 'market'
        # 双向持仓模式：平多仓时 side=sell, posSide=long
        return self.place_order(inst_id, 'sell', order_type, size, price, reduce_only=True, pos_side='long')
    
    def close_short(self, inst_id, size, price=None):
        """
        平空仓
        
        Args:
            inst_id: 产品ID
            size: 数量
            price: 价格（None为市价单）
        
        Returns:
            订单数据
        """
        order_type = 'limit' if price else 'market'
        # 双向持仓模式：平空仓时 side=buy, posSide=short
        return self.place_order(inst_id, 'buy', order_type, size, price, reduce_only=True, pos_side='short')
    
    def close_position(self, inst_id):
        """
        完全平仓（兼容单向和双向持仓模式）
        
        Args:
            inst_id: 产品ID
        
        Returns:
            订单数据或None
        """
        position = self.get_position(inst_id)
        if not position:
            if self.logger:
                self.logger.info(f"{inst_id} 没有持仓")
            return None
        
        pos_side = position.get('posSide', 'net')
        pos_qty = abs(float(position.get('pos', 0)))
        
        if self.logger:
            self.logger.info(f"持仓详情: instId={inst_id}, posSide={pos_side}, pos={position.get('pos')}, qty={pos_qty}")
        
        if pos_qty == 0:
            if self.logger:
                self.logger.info(f"{inst_id} 持仓数量为0")
            return None
        
        # 判断是单向持仓还是双向持仓
        is_net_mode = (pos_side == 'net')
        
        endpoint = '/api/v5/trade/order'
        
        # 根据持仓模式判断平仓方向
        if is_net_mode:
            # 单向持仓模式：通过pos的正负判断方向
            pos_value = float(position.get('pos', 0))
            if pos_value > 0:
                # 多头持仓，卖出平仓
                data = {
                    'instId': inst_id,
                    'tdMode': 'cross',
                    'side': 'sell',
                    'ordType': 'market',
                    'sz': str(pos_qty),
                }
            else:
                # 空头持仓，买入平仓
                data = {
                    'instId': inst_id,
                    'tdMode': 'cross',
                    'side': 'buy',
                    'ordType': 'market',
                    'sz': str(pos_qty),
                }
        else:
            # 双向持仓模式：根据posSide判断方向（关键修复！）
            if pos_side == 'long':
                # 多头持仓，卖出平仓
                data = {
                    'instId': inst_id,
                    'tdMode': 'cross',
                    'side': 'sell',
                    'ordType': 'market',
                    'sz': str(pos_qty),
                    'posSide': 'long'
                }
            elif pos_side == 'short':
                # 空头持仓，买入平仓
                data = {
                    'instId': inst_id,
                    'tdMode': 'cross',
                    'side': 'buy',
                    'ordType': 'market',
                    'sz': str(pos_qty),
                    'posSide': 'short'
                }
            else:
                if self.logger:
                    self.logger.error(f"未知的posSide: {pos_side}")
                return None
        
        if self.logger:
            self.logger.info(f"平仓参数: {data}")
        
        result = self._request('POST', endpoint, data=data)
        return result.get('data', [])
    
    def cancel_order(self, inst_id, order_id):
        """
        撤销订单
        
        Args:
            inst_id: 产品ID
            order_id: 订单ID
        
        Returns:
            撤单结果
        """
        endpoint = '/api/v5/trade/cancel-order'
        data = {
            'instId': inst_id,
            'ordId': order_id
        }
        result = self._request('POST', endpoint, data=data)
        return result.get('data', [])
    
    def get_funding_rate(self, inst_id):
        """
        获取资金费率
        
        Args:
            inst_id: 产品ID
        
        Returns:
            资金费率数据
        """
        endpoint = '/api/v5/public/funding-rate'
        params = {'instId': inst_id}
        result = self._request('GET', endpoint, params=params)
        data = result.get('data', [])
        return data[0] if data else None
    
    def set_leverage(self, inst_id, leverage, margin_mode='cross'):
        """
        设置杠杆倍数
        
        Args:
            inst_id: 产品ID
            leverage: 杠杆倍数
            margin_mode: 保证金模式，cross(全仓)或isolated(逐仓)
        
        Returns:
            设置结果
        """
        endpoint = '/api/v5/account/set-leverage'
        data = {
            'instId': inst_id,
            'lever': str(leverage),
            'mgnMode': margin_mode
        }
        result = self._request('POST', endpoint, data=data)
        return result.get('data', [])
    
    def get_leverage(self, inst_id, margin_mode='cross'):
        """
        获取当前杠杆倍数
        
        Args:
            inst_id: 产品ID
            margin_mode: 保证金模式
        
        Returns:
            杠杆信息
        """
        endpoint = '/api/v5/account/leverage-info'
        params = {
            'instId': inst_id,
            'mgnMode': margin_mode
        }
        result = self._request('GET', endpoint, params=params)
        data = result.get('data', [])
        return data[0] if data else None
    
    def get_positions_history(self, inst_type='SWAP', limit=100):
        """
        获取历史持仓信息（最近3个月）
        
        Args:
            inst_type: 产品类型
            limit: 返回数量，最大100
        
        Returns:
            历史持仓数据列表
        """
        endpoint = '/api/v5/account/positions-history'
        params = {'instType': inst_type, 'limit': str(limit)}
        result = self._request('GET', endpoint, params=params)
        return result.get('data', [])
    
    def get_max_available_size(self, inst_id, trade_mode='cross', side='buy', price=None):
        """
        获取最大可开仓数量（OKX官方API）
        
        注意：OKX返回的是可用USDT金额，不是合约张数
        
        Args:
            inst_id: 产品ID
            trade_mode: 交易模式，cross(全仓)或isolated(逐仓)
            side: 交易方向，buy或sell（实际上OKX返回的buy/sell都一样，都是可用余额）
            price: 预估价格（用于限价单），None使用市价
        
        Returns:
            包含availBuy/availSell的字典（单位：USDT）
            例如: {'availBuy': '631.22', 'availSell': '631.22', 'instId': 'XRP-USDT-SWAP'}
        """
        endpoint = '/api/v5/account/max-avail-size'
        params = {
            'instId': inst_id,
            'tdMode': trade_mode,
        }
        
        # 如果有价格，传入价格参数（限价单）
        if price:
            params['px'] = str(price)
        
        result = self._request('GET', endpoint, params=params)
        data = result.get('data', [])
        return data[0] if data else None
    
    def calculate_required_margin(self, inst_id, size, leverage, price=None):
        """
        计算开仓所需保证金（本地计算）
        
        Args:
            inst_id: 产品ID
            size: 开仓数量（币数量，非合约张数）
            leverage: 杠杆倍数
            price: 价格（如果不提供则获取当前价）
        
        Returns:
            所需保证金（USDT）
        """
        try:
            # 如果没有提供价格，获取当前价格
            if not price:
                ticker = self.get_ticker(inst_id)
                if ticker:
                    price = float(ticker.get('last', 0))
                else:
                    return None
            
            # 计算名义价值
            notional_value = size * price
            
            # 计算所需保证金
            required_margin = notional_value / leverage
            
            return required_margin
            
        except Exception as e:
            if self.logger:
                self.logger.error(f"计算保证金失败: {e}")
            return None

