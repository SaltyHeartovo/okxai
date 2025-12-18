"""
数据收集器
负责收集和整理市场数据、账户信息、持仓信息，为AI决策提供数据支持
"""
from typing import Dict, List, Any, Tuple
from src.okx_client import OKXClient, INSTRUMENTS
from src.utils import safe_float
from src.indicators import (
    calculate_ema, calculate_rsi, calculate_rsi_series, 
    calculate_macd, calculate_macd_series, calculate_macd_full_series,
    calculate_atr, calculate_volume_avg,
    calculate_bollinger_bands, calculate_sar, calculate_stochastic
)


def parse_okx_candles(candles: List) -> Tuple[List[float], List[float], List[float], List[float], List[float]]:
    """
    解析OKX K线数据（自动反转为时间正序）
    
    OKX API返回的K线格式（倒序，从新到旧）：
    [timestamp, open, high, low, close, volume, volCcy, volCcyQuote, confirm]
    
    Args:
        candles: OKX返回的K线数据列表
    
    Returns:
        (opens, highs, lows, closes, volumes) - 时间正序的价格和成交量列表
    """
    if not candles:
        return [], [], [], [], []
    
    # OKX返回倒序（从新到旧），需要反转为正序（从旧到新）
    candles = list(reversed(candles))
    
    opens = [safe_float(c[1]) for c in candles]
    highs = [safe_float(c[2]) for c in candles]
    lows = [safe_float(c[3]) for c in candles]
    closes = [safe_float(c[4]) for c in candles]
    volumes = [safe_float(c[5]) for c in candles]
    
    return opens, highs, lows, closes, volumes


class DataCollector:
    """数据收集器"""
    
    def __init__(self, okx_client: OKXClient, symbols: List[str], logger=None):
        """
        初始化数据收集器
        
        Args:
            okx_client: OKX客户端实例
            symbols: 要监控的币种列表
            logger: 日志对象
        """
        self.okx_client = okx_client
        self.symbols = symbols
        self.logger = logger
    
    def collect_market_data(self) -> Dict[str, Any]:
        """
        收集市场数据
        
        Returns:
            市场数据字典，按币种组织
        """
        market_data = {}
        
        try:
            # 获取所有行情
            tickers = self.okx_client.get_tickers()
            
            for symbol in self.symbols:
                inst_id = INSTRUMENTS.get(symbol)
                if not inst_id:
                    if self.logger:
                        self.logger.warning(f"未找到币种 {symbol} 的产品ID")
                    continue
                
                # 从行情列表中找到对应产品
                ticker = None
                for t in tickers:
                    if t.get('instId') == inst_id:
                        ticker = t
                        break
                
                if ticker:
                    # 提取关键数据
                    last_price = safe_float(ticker.get('last', 0))
                    open_24h = safe_float(ticker.get('open24h', 0))
                    
                    # 计算24小时涨跌幅（%）
                    if open_24h > 0:
                        change_24h = (last_price - open_24h) / open_24h * 100
                    else:
                        change_24h = 0
                    
                    market_data[symbol] = {
                        'price': last_price,
                        'change_24h': change_24h,  # 24小时涨跌幅（百分比）
                        'high_24h': safe_float(ticker.get('high24h', 0)),
                        'low_24h': safe_float(ticker.get('low24h', 0)),
                        'volume_24h': safe_float(ticker.get('vol24h', 0)),
                        'volume_currency_24h': safe_float(ticker.get('volCcy24h', 0)),
                        'bid_price': safe_float(ticker.get('bidPx', 0)),
                        'ask_price': safe_float(ticker.get('askPx', 0)),
                        'open_interest': safe_float(ticker.get('oi', 0)),
                    }
                    
                    # 获取资金费率
                    try:
                        funding_rate_data = self.okx_client.get_funding_rate(inst_id)
                        if funding_rate_data:
                            market_data[symbol]['funding_rate'] = safe_float(funding_rate_data.get('fundingRate', 0))
                            market_data[symbol]['next_funding_time'] = funding_rate_data.get('fundingTime', '')
                        else:
                            market_data[symbol]['funding_rate'] = None  # 使用None表示数据缺失
                            market_data[symbol]['next_funding_time'] = ''
                    except Exception as e:
                        if self.logger:
                            self.logger.warning(f"获取 {symbol} 资金费率失败: {e}")
                        market_data[symbol]['funding_rate'] = None  # 使用None而非0，避免误导AI
                        market_data[symbol]['next_funding_time'] = ''
                    
                    # 获取最大可开仓量（供AI参考）
                    # 注意：OKX返回的是可用USDT金额，需要转换为币数量
                    try:
                        max_size_info = self.okx_client.get_max_available_size(inst_id, 'cross', 'buy')
                        if max_size_info:
                            # OKX返回的是可用USDT金额（不是合约张数）
                            avail_buy_usdt = safe_float(max_size_info.get('availBuy', 0))
                            avail_sell_usdt = safe_float(max_size_info.get('availSell', 0))
                            
                            # 转换为币数量：可用USDT / 当前价格 = 可买币数量（1倍杠杆）
                            # 注意：这里假设1倍杠杆，实际开仓时会根据杠杆倍数调整
                            if last_price > 0:
                                max_buy_coins_1x = avail_buy_usdt / last_price  # 1倍杠杆可买数量
                                max_sell_coins_1x = avail_sell_usdt / last_price  # 1倍杠杆可卖数量
                                
                                # 保存为字典，包含USDT金额和币数量
                                market_data[symbol]['max_buy_size'] = {
                                    'usdt': avail_buy_usdt,
                                    'coins_1x': max_buy_coins_1x,  # 1倍杠杆
                                }
                                market_data[symbol]['max_sell_size'] = {
                                    'usdt': avail_sell_usdt,
                                    'coins_1x': max_sell_coins_1x,  # 1倍杠杆
                                }
                                
                                if self.logger:
                                    self.logger.debug(f"{symbol} 可用: {avail_buy_usdt:.2f} USDT, "
                                                    f"1x杠杆可买: {max_buy_coins_1x:.4f}个")
                            else:
                                market_data[symbol]['max_buy_size'] = None
                                market_data[symbol]['max_sell_size'] = None
                        else:
                            market_data[symbol]['max_buy_size'] = None
                            market_data[symbol]['max_sell_size'] = None
                    except Exception as e:
                        if self.logger:
                            self.logger.debug(f"获取 {symbol} 最大可开仓量失败: {e}")
                        market_data[symbol]['max_buy_size'] = None
                        market_data[symbol]['max_sell_size'] = None
                    
                    # 获取K线数据并计算技术指标
                    try:
                        # 获取3分钟K线（用于短期分析）
                        candles_3m = self.okx_client.get_candles(inst_id, bar='3m', limit=100)
                        # 获取4小时K线（用于中期趋势）
                        candles_4h = self.okx_client.get_candles(inst_id, bar='4H', limit=100)
                        # 获取日线K线（用于长期趋势）
                        candles_1d = self.okx_client.get_candles(inst_id, bar='1D', limit=100)
                        # 获取周线K线（用于超长期趋势）
                        candles_1w = self.okx_client.get_candles(inst_id, bar='1W', limit=100)
                        
                        # 验证K线数据量是否足够
                        min_required_candles = 50
                        if not candles_3m or len(candles_3m) < min_required_candles:
                            if self.logger:
                                self.logger.warning(
                                    f"{symbol} 3分钟K线数据不足（{len(candles_3m) if candles_3m else 0}/{min_required_candles}），"
                                    f"跳过技术指标计算"
                                )
                            market_data[symbol]['technical_data_error'] = True
                            market_data[symbol]['error_message'] = f'K线数据不足（仅{len(candles_3m) if candles_3m else 0}根）'
                            continue
                        
                        # 处理3分钟K线数据
                        if candles_3m:
                            # 使用辅助函数解析K线（自动处理反转）
                            _, highs_3m, lows_3m, closes_3m, volumes_3m = parse_okx_candles(candles_3m)
                            
                            # 计算短期指标
                            ema_20_3m = calculate_ema(closes_3m, 20)
                            rsi_7_3m = calculate_rsi_series(closes_3m, 7)
                            rsi_14_3m = calculate_rsi_series(closes_3m, 14)
                            
                            # MACD完整信息（3分钟）
                            macd_line_3m, signal_line_3m, histogram_3m = calculate_macd_full_series(closes_3m, 12, 26, 9)
                            macd_3m = macd_line_3m[-10:] if len(macd_line_3m) > 10 else macd_line_3m
                            
                            # 布林带（3分钟）
                            bb_upper, bb_middle, bb_lower = calculate_bollinger_bands(closes_3m, 20, 2.0)
                            
                            # SAR指标（3分钟）
                            sar_3m = calculate_sar(highs_3m, lows_3m)
                            current_sar = sar_3m[-1] if sar_3m else closes_3m[-1]
                            
                            # KDJ随机指标（3分钟）
                            k_value, d_value = calculate_stochastic(highs_3m, lows_3m, closes_3m, 14)
                            
                            market_data[symbol]['intraday'] = {
                                'prices': closes_3m[-10:],
                                'ema_20': ema_20_3m[-10:] if len(ema_20_3m) >= 10 else ema_20_3m,
                                'current_ema20': ema_20_3m[-1] if ema_20_3m else closes_3m[-1],
                                # MACD完整信息
                                'macd': macd_3m,
                                'macd_signal': signal_line_3m[-10:] if len(signal_line_3m) > 10 else signal_line_3m,
                                'macd_histogram': histogram_3m[-10:] if len(histogram_3m) > 10 else histogram_3m,
                                'current_macd': macd_3m[-1] if macd_3m else 0,
                                'current_macd_signal': signal_line_3m[-1] if signal_line_3m else 0,
                                'current_macd_histogram': histogram_3m[-1] if histogram_3m else 0,
                                # RSI
                                'rsi_7': rsi_7_3m[-10:] if len(rsi_7_3m) >= 10 else rsi_7_3m,
                                'rsi_14': rsi_14_3m[-10:] if len(rsi_14_3m) >= 10 else rsi_14_3m,
                                'current_rsi_7': rsi_7_3m[-1] if rsi_7_3m else 50,
                                'current_rsi_14': rsi_14_3m[-1] if rsi_14_3m else 50,
                                # 成交量
                                'current_volume': volumes_3m[-1] if volumes_3m else 0,
                                'avg_volume': calculate_volume_avg(volumes_3m, 20),
                                # 布林带
                                'bollinger_upper': bb_upper,
                                'bollinger_middle': bb_middle,
                                'bollinger_lower': bb_lower,
                                # SAR
                                'current_sar': current_sar,
                                # KDJ
                                'kdj_k': k_value,
                                'kdj_d': d_value,
                            }
                        
                        # 处理4小时K线数据
                        if candles_4h:
                            # 使用辅助函数解析K线（自动处理反转）
                            _, highs_4h, lows_4h, closes_4h, volumes_4h = parse_okx_candles(candles_4h)
                            
                            # 计算长期指标
                            ema_20_4h = calculate_ema(closes_4h, 20)
                            ema_50_4h = calculate_ema(closes_4h, 50)
                            rsi_14_4h = calculate_rsi_series(closes_4h, 14)
                            
                            # MACD完整信息（4小时）
                            macd_line_4h, signal_line_4h, histogram_4h = calculate_macd_full_series(closes_4h, 12, 26, 9)
                            macd_4h = macd_line_4h[-10:] if len(macd_line_4h) > 10 else macd_line_4h
                            
                            atr_3 = calculate_atr(highs_4h, lows_4h, closes_4h, 3)
                            atr_14 = calculate_atr(highs_4h, lows_4h, closes_4h, 14)
                            
                            # 布林带（4小时）
                            bb_upper_4h, bb_middle_4h, bb_lower_4h = calculate_bollinger_bands(closes_4h, 20, 2.0)
                            
                            # SAR指标（4小时）
                            sar_4h = calculate_sar(highs_4h, lows_4h)
                            current_sar_4h = sar_4h[-1] if sar_4h else closes_4h[-1]
                            
                            # KDJ随机指标（4小时）
                            k_value_4h, d_value_4h = calculate_stochastic(highs_4h, lows_4h, closes_4h, 14)
                            
                            market_data[symbol]['longer_term'] = {
                                # EMA
                                'ema_20': ema_20_4h[-1] if ema_20_4h else closes_4h[-1],
                                'ema_50': ema_50_4h[-1] if ema_50_4h else closes_4h[-1],
                                # ATR
                                'atr_3': atr_3,
                                'atr_14': atr_14,
                                # 成交量
                                'current_volume': volumes_4h[-1] if volumes_4h else 0,
                                'avg_volume': calculate_volume_avg(volumes_4h, 20),
                                # MACD完整信息
                                'macd': macd_4h,
                                'macd_signal': signal_line_4h[-10:] if len(signal_line_4h) > 10 else signal_line_4h,
                                'macd_histogram': histogram_4h[-10:] if len(histogram_4h) > 10 else histogram_4h,
                                'current_macd': macd_4h[-1] if macd_4h else 0,
                                'current_macd_signal': signal_line_4h[-1] if signal_line_4h else 0,
                                'current_macd_histogram': histogram_4h[-1] if histogram_4h else 0,
                                # RSI
                                'rsi_14': rsi_14_4h[-10:] if len(rsi_14_4h) >= 10 else rsi_14_4h,
                                # 布林带
                                'bollinger_upper': bb_upper_4h,
                                'bollinger_middle': bb_middle_4h,
                                'bollinger_lower': bb_lower_4h,
                                # SAR
                                'current_sar': current_sar_4h,
                                # KDJ
                                'kdj_k': k_value_4h,
                                'kdj_d': d_value_4h,
                            }
                        
                        # 处理日线K线数据（用于长期趋势）
                        if candles_1d:
                            # 使用辅助函数解析K线（自动处理反转）
                            _, highs_1d, lows_1d, closes_1d, volumes_1d = parse_okx_candles(candles_1d)
                            
                            # 计算长期趋势指标
                            ema_20_1d = calculate_ema(closes_1d, 20)
                            ema_50_1d = calculate_ema(closes_1d, 50)
                            ema_200_1d = calculate_ema(closes_1d, 200)  # 200日均线（牛熊分界线）
                            rsi_14_1d = calculate_rsi_series(closes_1d, 14)
                            
                            # MACD（日线）
                            macd_line_1d, signal_line_1d, histogram_1d = calculate_macd_full_series(closes_1d, 12, 26, 9)
                            
                            # 布林带（日线）
                            bb_upper_1d, bb_middle_1d, bb_lower_1d = calculate_bollinger_bands(closes_1d, 20, 2.0)
                            
                            # SAR（日线）
                            sar_1d = calculate_sar(highs_1d, lows_1d)
                            current_sar_1d = sar_1d[-1] if sar_1d else closes_1d[-1]
                            
                            # ATR（日线）
                            atr_14_1d = calculate_atr(highs_1d, lows_1d, closes_1d, 14)
                            
                            market_data[symbol]['daily_trend'] = {
                                # 长期EMA
                                'ema_20': ema_20_1d[-1] if ema_20_1d else closes_1d[-1],
                                'ema_50': ema_50_1d[-1] if ema_50_1d else closes_1d[-1],
                                'ema_200': ema_200_1d[-1] if ema_200_1d else closes_1d[-1],
                                # MACD
                                'current_macd': macd_line_1d[-1] if macd_line_1d else 0,
                                'current_macd_signal': signal_line_1d[-1] if signal_line_1d else 0,
                                'current_macd_histogram': histogram_1d[-1] if histogram_1d else 0,
                                # RSI
                                'current_rsi_14': rsi_14_1d[-1] if rsi_14_1d else 50,
                                'rsi_14': rsi_14_1d[-10:] if len(rsi_14_1d) >= 10 else rsi_14_1d,
                                # 布林带
                                'bollinger_upper': bb_upper_1d,
                                'bollinger_middle': bb_middle_1d,
                                'bollinger_lower': bb_lower_1d,
                                # SAR
                                'current_sar': current_sar_1d,
                                # ATR
                                'atr_14': atr_14_1d,
                                # 成交量
                                'current_volume': volumes_1d[-1] if volumes_1d else 0,
                                'avg_volume': calculate_volume_avg(volumes_1d, 20),
                            }
                        
                        # 处理周线K线数据（用于超长期趋势）
                        if candles_1w:
                            # 使用辅助函数解析K线（自动处理反转）
                            _, highs_1w, lows_1w, closes_1w, _ = parse_okx_candles(candles_1w)
                            
                            # 计算超长期趋势指标（周线只需要关键指标）
                            ema_20_1w = calculate_ema(closes_1w, 20)
                            ema_50_1w = calculate_ema(closes_1w, 50)
                            rsi_14_1w = calculate_rsi_series(closes_1w, 14)
                            
                            # MACD（周线）
                            macd_line_1w, signal_line_1w, histogram_1w = calculate_macd_full_series(closes_1w, 12, 26, 9)
                            
                            # SAR（周线）
                            sar_1w = calculate_sar(highs_1w, lows_1w)
                            current_sar_1w = sar_1w[-1] if sar_1w else closes_1w[-1]
                            
                            market_data[symbol]['weekly_trend'] = {
                                # 超长期EMA
                                'ema_20': ema_20_1w[-1] if ema_20_1w else closes_1w[-1],
                                'ema_50': ema_50_1w[-1] if ema_50_1w else closes_1w[-1],
                                # MACD
                                'current_macd': macd_line_1w[-1] if macd_line_1w else 0,
                                'current_macd_signal': signal_line_1w[-1] if signal_line_1w else 0,
                                # RSI
                                'current_rsi_14': rsi_14_1w[-1] if rsi_14_1w else 50,
                                # SAR
                                'current_sar': current_sar_1w,
                            }
                    
                    except Exception as e:
                        if self.logger:
                            self.logger.warning(f"获取 {symbol} K线数据失败: {e}")
                        # 添加错误标记，让AI知道这个币种的技术数据不可用
                        market_data[symbol]['technical_data_error'] = True
                        market_data[symbol]['error_message'] = str(e)
                
                else:
                    if self.logger:
                        self.logger.warning(f"未找到 {symbol} 的行情数据")
            
            if self.logger:
                self.logger.info(f"成功收集 {len(market_data)} 个币种的市场数据")
            
        except Exception as e:
            if self.logger:
                self.logger.error(f"收集市场数据失败: {e}")
        
        return market_data
    
    def collect_account_info(self) -> Dict[str, Any]:
        """
        收集账户信息
        
        Returns:
            账户信息字典
        """
        account_info = {
            'total_equity': 0,
            'available_balance': 0,
            'margin_used': 0,
            'margin_ratio': 0,
            'unrealized_pnl': 0,
        }
        
        try:
            balance_data = self.okx_client.get_account_balance()
            
            if balance_data and len(balance_data) > 0:
                account = balance_data[0]
                details = account.get('details', [])
                
                # 通常USDT是主要的计价货币
                for detail in details:
                    if detail.get('ccy') == 'USDT':
                        account_info['total_equity'] = safe_float(detail.get('eq', 0))
                        account_info['available_balance'] = safe_float(detail.get('availBal', 0))
                        account_info['margin_used'] = safe_float(detail.get('frozenBal', 0))
                        account_info['unrealized_pnl'] = safe_float(detail.get('upl', 0))
                        break
                
                # 获取保证金率
                # mgnRatio: 保证金率（可能为空字符串，表示无持仓或非全仓模式）
                margin_ratio_str = account.get('mgnRatio', '')
                if margin_ratio_str and margin_ratio_str != '':
                    # 如果OKX返回了保证金率，使用它（风险度指标）
                    margin_ratio = safe_float(margin_ratio_str)
                    margin_ratio_type = 'okx_risk_ratio'  # OKX官方风险度
                else:
                    # 否则计算保证金使用率：已用保证金 / 账户总权益
                    total_equity = account_info['total_equity']
                    margin_used = account_info['margin_used']
                    if total_equity > 0:
                        margin_ratio = margin_used / total_equity
                        margin_ratio_type = 'usage_ratio'  # 自定义使用率
                    else:
                        margin_ratio = 0
                        margin_ratio_type = 'unknown'
                
                account_info['margin_ratio'] = margin_ratio
                account_info['margin_ratio_type'] = margin_ratio_type
                
                if self.logger:
                    self.logger.info(f"账户余额: {account_info['total_equity']:.2f} USDT, "
                                   f"可用: {account_info['available_balance']:.2f} USDT, "
                                   f"保证金率: {margin_ratio:.4f}")
        
        except Exception as e:
            if self.logger:
                self.logger.error(f"收集账户信息失败: {e}")
        
        return account_info
    
    def collect_positions(self) -> List[Dict[str, Any]]:
        """
        收集持仓信息
        
        Returns:
            持仓列表
        """
        positions = []
        
        try:
            positions_data = self.okx_client.get_positions()
            
            for pos in positions_data:
                inst_id = pos.get('instId', '')
                
                # 找到对应的币种符号
                symbol = None
                for sym, iid in INSTRUMENTS.items():
                    if iid == inst_id:
                        symbol = sym
                        break
                
                if not symbol:
                    continue
                
                pos_qty = safe_float(pos.get('pos', 0))
                if pos_qty == 0:
                    continue
                
                # 判断持仓方向（关键：双向持仓必须用posSide，不能用pos正负）
                pos_side = pos.get('posSide', 'net')
                if pos_side == 'long':
                    side = 'long'
                elif pos_side == 'short':
                    side = 'short'
                else:
                    # 单向持仓模式（net），通过pos正负判断
                    side = 'long' if pos_qty > 0 else 'short'
                
                # 获取价格和名义价值
                current_price = safe_float(pos.get('markPx', 0))
                notional_usd = safe_float(pos.get('notionalUsd', 0))
                
                # 计算真实币数量
                # 方法1（优先）：使用合约张数 × 合约面值
                from src.okx_client import contracts_to_coin_amount, CONTRACT_SIZE
                if symbol in CONTRACT_SIZE:
                    actual_quantity = contracts_to_coin_amount(symbol, abs(pos_qty))
                elif current_price > 0 and notional_usd > 0:
                    # 方法2（备用）：USDT名义价值 / 当前价格
                    actual_quantity = abs(notional_usd / current_price)
                else:
                    # 方法3（最后备用）：直接使用合约张数（可能不准）
                    actual_quantity = abs(pos_qty)
                    if self.logger:
                        self.logger.warning(f"{symbol} 合约面值未定义且无法计算，使用合约张数作为数量")
                
                position_info = {
                    'symbol': symbol,
                    'inst_id': inst_id,
                    'side': side,
                    'quantity': actual_quantity,  # 真实币数量
                    'size': actual_quantity,  # 保留兼容
                    'contracts': abs(pos_qty),  # 合约张数（原始pos值）
                    'entry_price': safe_float(pos.get('avgPx', 0)),
                    'current_price': current_price,
                    'mark_price': current_price,  # 保留兼容
                    'liquidation_price': safe_float(pos.get('liqPx', 0)),
                    'unrealized_pnl': safe_float(pos.get('upl', 0)),
                    'unrealized_pnl_ratio': safe_float(pos.get('uplRatio', 0)),
                    'margin': safe_float(pos.get('margin', 0)),
                    'leverage': safe_float(pos.get('lever', 0)),
                    'margin_mode': pos.get('mgnMode', 'cross'),
                    'position_side': pos.get('posSide', 'net'),
                    'notional_usd': notional_usd,
                }
                
                positions.append(position_info)
            
            if self.logger:
                self.logger.info(f"当前持仓数量: {len(positions)}")
                for pos in positions:
                    self.logger.info(f"  {pos['symbol']}: {pos['side']} {pos['quantity']:.4f}个 "
                                   f"(合约{pos['contracts']:.2f}张), "
                                   f"入场价: {pos['entry_price']:.4f}, "
                                   f"当前价: {pos['current_price']:.4f}, "
                                   f"杠杆: {pos['leverage']}x, "
                                   f"盈亏: {pos['unrealized_pnl']:.2f} USDT")
        
        except Exception as e:
            if self.logger:
                self.logger.error(f"收集持仓信息失败: {e}")
        
        return positions
    
    def collect_all_data(self) -> Dict[str, Any]:
        """
        收集所有数据（市场、账户、持仓）
        
        Returns:
            包含所有数据的字典
        """
        if self.logger:
            self.logger.info("开始收集数据...")
        
        market_data = self.collect_market_data()
        account_info = self.collect_account_info()
        positions = self.collect_positions()
        
        if self.logger:
            self.logger.info("数据收集完成")
        
        return {
            'market_data': market_data,
            'account_info': account_info,
            'positions': positions
        }

