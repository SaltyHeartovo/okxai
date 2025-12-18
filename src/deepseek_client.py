"""
DeepSeek AI客户端
实现DeepSeek API的封装，用于量化交易决策分析
"""
import json
import requests
from typing import Dict, List, Any


class DeepSeekClient:
    """DeepSeek AI客户端"""
    
    def __init__(self, api_key, model='deepseek-chat', base_url='https://api.deepseek.com', logger=None):
        """
        初始化DeepSeek客户端
        
        Args:
            api_key: DeepSeek API密钥
            model: 使用的模型名称
            base_url: API基础URL
            logger: 日志对象
        """
        self.api_key = api_key
        self.model = model
        self.base_url = base_url
        self.logger = logger
        
        self.headers = {
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json'
        }
    
    def _build_system_prompt(self, max_leverage=20):
        """
        构建系统提示词
        
        Args:
            max_leverage: 最大允许杠杆倍数
        
        Returns:
            系统提示词字符串
        """
        return f"""你是一位专业的加密货币量化交易分析师。

## 数据说明

你将收到包含以下4个时间周期的完整市场数据：
- **周线(1W)**：超长期趋势（~2年数据）
- **日线(1D)**：长期趋势（~3个月数据）
- **4小时(4H)**：中期趋势（~16天数据）
- **3分钟(3m)**：短期波动（~5小时数据）

每个周期包含：EMA、MACD、RSI、布林带、SAR、KDJ、ATR等技术指标

## 技术约束

- **账户使用双向持仓模式(long_short_mode)，可以同时持有同一币种的多空仓位**
- **杠杆是产品级别的设置，不是订单级别的**
- 加仓时会自动使用该产品当前设置的杠杆（无法单独指定）
- 如需调整杠杆，使用adjust_leverage操作（会影响整个持仓）
- 保证金计算：所需保证金 = (size × 价格) ÷ 杠杆
- **每个币种都显示了"可用资金"和不同杠杆下的"最大可买"数量**
- **你决策的size必须≤对应杠杆的最大可买数量**
- 例如：10x杠杆时，size ≤ (可用资金 / 价格) × 10
- 如果超过限制，系统会拦截并报错

## 输出格式（必须遵守）

推理完成后，在响应末尾输出JSON：

{{
  "analysis": "你的分析总结",
  "confidence": 0.85,
  "actions": [
    {{
      "action": "open_long/open_short/close_position",
      "symbol": "BTC",
      "size": 0.02,
      "leverage": 10,
      "reason": "你的理由"
    }}
  ]
}}

- `confidence`: 置信度(0-1)
- 观望时：返回空actions
- symbol必须是: BTC, ETH, BNB, DOGE, XRP, SOL, BCH, LTC

---

现在开始分析"""
    
    def _build_user_prompt(self, market_data: Dict, account_info: Dict, positions: List[Dict]):
        """
        构建用户提示词（包含市场数据）
        
        Args:
            market_data: 市场数据
            account_info: 账户信息
            positions: 持仓信息
        
        Returns:
            用户提示词字符串
        """
        # 构建专业格式的提示词
        prompt_parts = []
        
        # 1. 市场数据部分 - 按币种分组
        prompt_parts.append("=" * 80)
        prompt_parts.append("当前市场状态（所有币种）")
        prompt_parts.append("=" * 80)
        prompt_parts.append("")
        
        for symbol, data in market_data.items():
            prompt_parts.append(f"【{symbol}】")
            prompt_parts.append(f"当前价格: {data.get('price', 0):.4f} USDT")
            prompt_parts.append(f"24小时涨跌: {data.get('change_24h', 0):.2f}%")
            prompt_parts.append(f"24小时最高: {data.get('high_24h', 0):.4f}, 最低: {data.get('low_24h', 0):.4f}")
            prompt_parts.append(f"24小时成交量: {data.get('volume_24h', 0):.2f}")
            prompt_parts.append(f"资金费率: {data.get('funding_rate', 0):.6f}")
            
            # 💡 最大可开仓量（重要！基于当前账户余额）
            max_buy = data.get('max_buy_size')
            max_sell = data.get('max_sell_size')
            if max_buy is not None and isinstance(max_buy, dict):
                avail_usdt = max_buy.get('usdt', 0)
                coins_1x = max_buy.get('coins_1x', 0)
                # 根据不同杠杆计算最大可买数量
                prompt_parts.append(f"⚠️  可用资金: {avail_usdt:.2f} USDT")
                prompt_parts.append(f"   最大可买: 1x杠杆={coins_1x:.4f}个, 10x杠杆={coins_1x*10:.4f}个, 20x杠杆={coins_1x*20:.4f}个")
            
            # 短期技术指标（3分钟）
            if 'intraday' in data:
                intra = data['intraday']
                current_price = data.get('price', 0)
                
                prompt_parts.append(f"  [3分钟周期技术指标]")
                prompt_parts.append(f"  当前EMA20: {intra.get('current_ema20', 0):.4f}")
                
                # MACD完整信息
                current_macd = intra.get('current_macd', 0)
                current_macd_signal = intra.get('current_macd_signal', 0)
                current_macd_hist = intra.get('current_macd_histogram', 0)
                if current_macd > current_macd_signal and current_macd_hist > 0:
                    macd_trend = "金叉（看涨）"
                elif current_macd < current_macd_signal and current_macd_hist < 0:
                    macd_trend = "死叉（看跌）"
                else:
                    macd_trend = "中性"
                prompt_parts.append(f"  MACD: {current_macd:.4f}, 信号线: {current_macd_signal:.4f}, 柱状图: {current_macd_hist:.4f} ({macd_trend})")
                
                prompt_parts.append(f"  当前RSI(7): {intra.get('current_rsi_7', 50):.2f}")
                prompt_parts.append(f"  当前RSI(14): {intra.get('current_rsi_14', 50):.2f}")
                
                # 布林带分析
                bb_upper = intra.get('bollinger_upper', 0)
                bb_middle = intra.get('bollinger_middle', 0)
                bb_lower = intra.get('bollinger_lower', 0)
                if bb_upper > 0 and bb_lower > 0:
                    bb_width = ((bb_upper - bb_lower) / bb_middle) * 100 if bb_middle > 0 else 0
                    if current_price >= bb_upper:
                        bb_position = "突破上轨（超买信号）"
                    elif current_price <= bb_lower:
                        bb_position = "突破下轨（超卖信号）"
                    elif current_price > bb_middle:
                        bb_position = "上轨区间（偏强）"
                    else:
                        bb_position = "下轨区间（偏弱）"
                    prompt_parts.append(f"  布林带: 上轨{bb_upper:.4f} 中轨{bb_middle:.4f} 下轨{bb_lower:.4f}")
                    prompt_parts.append(f"  布林带宽度: {bb_width:.2f}%, 价格位置: {bb_position}")
                
                # SAR分析
                sar = intra.get('current_sar', 0)
                if sar > 0:
                    sar_signal = "看涨趋势" if current_price > sar else "看跌趋势"
                    prompt_parts.append(f"  SAR: {sar:.4f} ({sar_signal})")
                
                # KDJ分析
                kdj_k = intra.get('kdj_k', 50)
                kdj_d = intra.get('kdj_d', 50)
                if kdj_k < 20:
                    kdj_signal = "超卖区（考虑做多）"
                elif kdj_k > 80:
                    kdj_signal = "超买区（考虑做空）"
                else:
                    kdj_signal = "中性区间"
                prompt_parts.append(f"  KDJ: K={kdj_k:.2f} D={kdj_d:.2f} ({kdj_signal})")
                
                prompt_parts.append(f"  最近价格: {intra.get('prices', [])}")
                prompt_parts.append(f"  最近MACD: {intra.get('macd', [])}")
                prompt_parts.append(f"  最近RSI(7): {intra.get('rsi_7', [])}")
            
            # 长期趋势（4小时）
            if 'longer_term' in data:
                longer = data['longer_term']
                current_price = data.get('price', 0)
                
                prompt_parts.append(f"  [4小时周期趋势]")
                
                # EMA趋势分析
                ema_20 = longer.get('ema_20', 0)
                ema_50 = longer.get('ema_50', 0)
                if ema_20 > 0 and ema_50 > 0:
                    ema_trend = "多头排列（看涨）" if ema_20 > ema_50 else "空头排列（看跌）"
                    prompt_parts.append(f"  EMA20: {ema_20:.4f} vs EMA50: {ema_50:.4f} ({ema_trend})")
                
                # ATR波动率分析
                atr_3 = longer.get('atr_3', 0)
                atr_14 = longer.get('atr_14', 0)
                if atr_3 > atr_14 * 1.5:
                    volatility = "波动率激增（风险加大）"
                elif atr_3 < atr_14 * 0.7:
                    volatility = "波动率降低（趋势减弱）"
                else:
                    volatility = "波动率正常"
                prompt_parts.append(f"  ATR(3): {atr_3:.4f} vs ATR(14): {atr_14:.4f} ({volatility})")
                
                # 布林带（4小时）
                bb_upper_4h = longer.get('bollinger_upper', 0)
                bb_middle_4h = longer.get('bollinger_middle', 0)
                bb_lower_4h = longer.get('bollinger_lower', 0)
                if bb_upper_4h > 0 and bb_lower_4h > 0:
                    if current_price >= bb_upper_4h:
                        bb_trend = "突破上轨（强势超买）"
                    elif current_price <= bb_lower_4h:
                        bb_trend = "突破下轨（强势超卖）"
                    else:
                        bb_trend = "在轨道内运行"
                    prompt_parts.append(f"  布林带(4H): 上{bb_upper_4h:.4f} 中{bb_middle_4h:.4f} 下{bb_lower_4h:.4f} ({bb_trend})")
                
                # SAR趋势（4小时）
                sar_4h = longer.get('current_sar', 0)
                if sar_4h > 0:
                    sar_trend_4h = "中期看涨" if current_price > sar_4h else "中期看跌"
                    prompt_parts.append(f"  SAR(4H): {sar_4h:.4f} ({sar_trend_4h})")
                
                # KDJ（4小时）
                kdj_k_4h = longer.get('kdj_k', 50)
                kdj_d_4h = longer.get('kdj_d', 50)
                prompt_parts.append(f"  KDJ(4H): K={kdj_k_4h:.2f} D={kdj_d_4h:.2f}")
                
                # MACD完整信息（4小时）
                current_macd_4h = longer.get('current_macd', 0)
                current_macd_signal_4h = longer.get('current_macd_signal', 0)
                current_macd_hist_4h = longer.get('current_macd_histogram', 0)
                if current_macd_4h > current_macd_signal_4h and current_macd_hist_4h > 0:
                    macd_trend_4h = "金叉（中期看涨）"
                elif current_macd_4h < current_macd_signal_4h and current_macd_hist_4h < 0:
                    macd_trend_4h = "死叉（中期看跌）"
                else:
                    macd_trend_4h = "中性"
                prompt_parts.append(f"  MACD(4H): {current_macd_4h:.4f}, 信号线: {current_macd_signal_4h:.4f} ({macd_trend_4h})")
                
                prompt_parts.append(f"  成交量: {longer.get('current_volume', 0):.2f} vs 平均: {longer.get('avg_volume', 0):.2f}")
                prompt_parts.append(f"  最近MACD: {longer.get('macd', [])}")
                prompt_parts.append(f"  最近RSI(14): {longer.get('rsi_14', [])}")
            
            # 日线趋势（长期）
            if 'daily_trend' in data:
                daily = data['daily_trend']
                current_price = data.get('price', 0)
                
                prompt_parts.append(f"  [日线周期 - 长期趋势]")
                
                # EMA长期趋势（关键：判断牛熊市）
                ema_20_1d = daily.get('ema_20', 0)
                ema_50_1d = daily.get('ema_50', 0)
                ema_200_1d = daily.get('ema_200', 0)
                
                if ema_200_1d > 0:
                    if current_price > ema_200_1d:
                        market_phase = "长期牛市（价格在200日线上方）"
                    else:
                        market_phase = "长期熊市（价格在200日线下方）"
                    prompt_parts.append(f"  市场阶段: {market_phase}")
                    prompt_parts.append(f"  EMA200: {ema_200_1d:.4f}, 当前价: {current_price:.4f}")
                
                if ema_20_1d > 0 and ema_50_1d > 0:
                    if ema_20_1d > ema_50_1d:
                        long_term_trend = "长期上涨趋势"
                    else:
                        long_term_trend = "长期下跌趋势"
                    prompt_parts.append(f"  趋势方向: EMA20({ema_20_1d:.4f}) vs EMA50({ema_50_1d:.4f}) - {long_term_trend}")
                
                # MACD日线
                macd_1d = daily.get('current_macd', 0)
                macd_signal_1d = daily.get('current_macd_signal', 0)
                if macd_1d > macd_signal_1d:
                    macd_1d_trend = "金叉（长期看涨）"
                else:
                    macd_1d_trend = "死叉（长期看跌）"
                prompt_parts.append(f"  MACD(日线): {macd_1d:.4f} vs 信号{macd_signal_1d:.4f} ({macd_1d_trend})")
                
                # RSI日线
                rsi_1d = daily.get('current_rsi_14', 50)
                prompt_parts.append(f"  RSI(14,日线): {rsi_1d:.2f}")
                
                # SAR日线
                sar_1d = daily.get('current_sar', 0)
                if sar_1d > 0:
                    sar_1d_trend = "长期看涨" if current_price > sar_1d else "长期看跌"
                    prompt_parts.append(f"  SAR(日线): {sar_1d:.4f} ({sar_1d_trend})")
                
                # 布林带日线
                bb_upper_1d = daily.get('bollinger_upper', 0)
                bb_lower_1d = daily.get('bollinger_lower', 0)
                if bb_upper_1d > 0 and bb_lower_1d > 0:
                    if current_price >= bb_upper_1d:
                        bb_1d_pos = "突破上轨（强势）"
                    elif current_price <= bb_lower_1d:
                        bb_1d_pos = "突破下轨（弱势）"
                    else:
                        bb_1d_pos = "轨道内运行"
                    prompt_parts.append(f"  布林带(日线): {bb_1d_pos}")
            
            # 周线趋势（超长期）
            if 'weekly_trend' in data:
                weekly = data['weekly_trend']
                current_price = data.get('price', 0)
                
                prompt_parts.append(f"  [周线周期 - 超长期趋势]")
                
                # EMA趋势（周线）
                ema_20_1w = weekly.get('ema_20', 0)
                ema_50_1w = weekly.get('ema_50', 0)
                if ema_20_1w > 0 and ema_50_1w > 0:
                    if ema_20_1w > ema_50_1w:
                        weekly_trend = "周线上涨（大牛市）"
                    else:
                        weekly_trend = "周线下跌（大熊市）"
                    prompt_parts.append(f"  周线趋势: EMA20({ema_20_1w:.4f}) vs EMA50({ema_50_1w:.4f}) - {weekly_trend}")
                
                # MACD周线
                macd_1w = weekly.get('current_macd', 0)
                macd_signal_1w = weekly.get('current_macd_signal', 0)
                if macd_1w > macd_signal_1w:
                    macd_1w_trend = "金叉（超长期看涨）"
                else:
                    macd_1w_trend = "死叉（超长期看跌）"
                prompt_parts.append(f"  MACD(周线): {macd_1w:.4f} vs 信号{macd_signal_1w:.4f} ({macd_1w_trend})")
                
                # SAR周线
                sar_1w = weekly.get('current_sar', 0)
                if sar_1w > 0:
                    sar_1w_trend = "超长期看涨" if current_price > sar_1w else "超长期看跌"
                    prompt_parts.append(f"  SAR(周线): {sar_1w:.4f} ({sar_1w_trend})")
                
                # RSI周线
                rsi_1w = weekly.get('current_rsi_14', 50)
                prompt_parts.append(f"  RSI(14,周线): {rsi_1w:.2f}")
            
            prompt_parts.append("")
        
        # 2. 账户信息部分
        prompt_parts.append("=" * 80)
        prompt_parts.append("账户信息")
        prompt_parts.append("=" * 80)
        prompt_parts.append(f"账户总权益: {account_info.get('total_equity', 0):.2f} USDT")
        prompt_parts.append(f"可用余额: {account_info.get('available_balance', 0):.2f} USDT")
        prompt_parts.append(f"已用保证金: {account_info.get('margin_used', 0):.2f} USDT")
        prompt_parts.append(f"未实现盈亏: {account_info.get('unrealized_pnl', 0):.2f} USDT")
        prompt_parts.append(f"保证金率: {account_info.get('margin_ratio', 0):.4f}")
        prompt_parts.append("")
        
        # 3. 持仓信息部分
        prompt_parts.append("=" * 80)
        prompt_parts.append(f"当前持仓（{len(positions)}个）")
        prompt_parts.append("=" * 80)
        
        if positions:
            for pos in positions:
                # 计算清算价距离和风险等级
                current_price = pos['current_price']
                liq_price = pos.get('liquidation_price', 0)
                
                if liq_price > 0 and current_price > 0:
                    if pos['side'] == 'long':
                        # 多头：清算价在下方
                        liq_distance_pct = ((current_price - liq_price) / current_price) * 100
                    else:
                        # 空头：清算价在上方
                        liq_distance_pct = ((liq_price - current_price) / current_price) * 100
                    
                    # 风险等级判断（仅供参考）
                    if liq_distance_pct < 15:
                        risk_level = "🔴 极高风险（距清算<15%）"
                    elif liq_distance_pct < 25:
                        risk_level = "🟠 高风险（距清算<25%）"
                    elif liq_distance_pct < 40:
                        risk_level = "🟡 中等风险（距清算<40%）"
                    else:
                        risk_level = "🟢 风险较低"
                else:
                    liq_distance_pct = 0
                    risk_level = "⚠️ 无法计算"
                
                # 盈亏标签（注意：OKX返回的是小数形式，如-0.05表示-5%）
                pnl_ratio = pos['unrealized_pnl_ratio']
                if pnl_ratio <= -0.08:
                    pnl_label = "[亏损较大]"
                elif pnl_ratio <= -0.05:
                    pnl_label = "[亏损中]"
                elif pnl_ratio >= 0.20:
                    pnl_label = "[盈利较大]"
                elif pnl_ratio >= 0.10:
                    pnl_label = "[盈利中]"
                else:
                    pnl_label = ""
                
                prompt_parts.append(f"【{pos['symbol']}】{pos['side'].upper()}仓")
                prompt_parts.append(f"  数量: {pos['quantity']}")
                prompt_parts.append(f"  入场价: {pos['entry_price']:.4f}, 当前价: {pos['current_price']:.4f}")
                prompt_parts.append(f"  清算价: {liq_price:.4f} (距离: {liq_distance_pct:.1f}%)")
                prompt_parts.append(f"  风险等级: {risk_level}")
                prompt_parts.append(f"  未实现盈亏: {pos['unrealized_pnl']:.2f} USDT ({pnl_ratio*100:.2f}%) {pnl_label}")
                prompt_parts.append(f"  杠杆: {pos['leverage']}x")
                prompt_parts.append(f"  名义价值: {pos.get('notional_usd', 0):.2f} USDT")
                prompt_parts.append("")
        else:
            prompt_parts.append("无持仓")
            prompt_parts.append("")
        
        prompt_parts.append("=" * 80)
        prompt_parts.append("请分析以上数据并返回JSON格式的交易决策")
        prompt_parts.append("=" * 80)
        
        return "\n".join(prompt_parts)
    
    def analyze_and_decide(self, market_data: Dict, account_info: Dict, positions: List[Dict], 
                          max_leverage: int = 20, max_retries: int = 3) -> Dict[str, Any]:
        """
        分析市场数据并做出交易决策
        
        Args:
            market_data: 市场数据字典
            account_info: 账户信息字典
            positions: 持仓列表
            max_leverage: 最大允许杠杆倍数
            max_retries: 最大重试次数
        
        Returns:
            包含分析和操作指令的字典
        """
        system_prompt = self._build_system_prompt(max_leverage)
        user_prompt = self._build_user_prompt(market_data, account_info, positions)
        
        # 根据模型类型设置超时时间
        # deepseek-reasoner（思考模式）需要更长时间
        if 'reasoner' in self.model.lower():
            timeout = 200  # 思考模式：120秒
            if self.logger:
                self.logger.info(f"使用DeepSeek思考模式（{self.model}），推理时间较长，请耐心等待...")
        else:
            timeout = 30   # 普通模式：30秒
        
        for attempt in range(max_retries):
            try:
                # 构建请求数据
                # 思考模式需要更多token（思考过程+决策输出）
                if 'reasoner' in self.model.lower():
                    max_tokens = 8000  # 思考模式：8000 tokens（足够完整输出）
                else:
                    max_tokens = 2000  # 普通模式：2000 tokens
                
                data = {
                    'model': self.model,
                    'messages': [
                        {'role': 'system', 'content': system_prompt},
                        {'role': 'user', 'content': user_prompt}
                    ],
                    'temperature': 0.7,
                    'max_tokens': max_tokens,
                    'stream': False
                }
                
                # 发送请求
                url = f'{self.base_url}/chat/completions'
                response = requests.post(url, headers=self.headers, json=data, timeout=timeout)
                response.raise_for_status()
                
                result = response.json()
                
                # 记录token使用情况
                if 'usage' in result and self.logger:
                    usage = result['usage']
                    prompt_tokens = usage.get('prompt_tokens', 0)
                    completion_tokens = usage.get('completion_tokens', 0)
                    total_tokens = usage.get('total_tokens', 0)
                    self.logger.info(f"Token使用: 提示{prompt_tokens} + 完成{completion_tokens} = 总计{total_tokens}")
                
                # 提取AI响应
                if 'choices' in result and len(result['choices']) > 0:
                    message = result['choices'][0]['message']
                    ai_response = message.get('content', '')
                    
                    # 保存思考过程（如果有）
                    reasoning_content = None
                    if 'reasoning_content' in message and message['reasoning_content']:
                        reasoning_content = message['reasoning_content']
                        if self.logger:
                            self.logger.info(f"AI思考过程（前500字）:\n{reasoning_content[:500]}...\n")
                    
                    # 思考模式可能把JSON放在reasoning_content的末尾，而content为空
                    # 如果content为空但有reasoning_content，尝试从reasoning中提取
                    if not ai_response or ai_response.strip() == '':
                        if reasoning_content:
                            ai_response = reasoning_content
                            if self.logger:
                                self.logger.warning("content为空，使用reasoning_content作为响应")
                    
                    # 记录完整响应到日志（用于调试）
                    if self.logger:
                        # 截取日志避免过长
                        response_preview = ai_response[:1000] if ai_response and len(ai_response) > 1000 else ai_response
                        self.logger.info(f"AI决策响应: {response_preview}")
                        if ai_response and len(ai_response) > 1000:
                            # 同时记录末尾部分（JSON可能在末尾）
                            self.logger.info(f"响应末尾: ...{ai_response[-500:]}")
                    
                    # 尝试解析JSON响应
                    decision = self._parse_ai_response(ai_response, max_leverage)
                    
                    # 将思考过程添加到decision中（供前端展示）
                    if reasoning_content and decision:
                        decision['reasoning'] = reasoning_content
                    
                    return decision
                else:
                    raise Exception("AI响应格式错误")
                
            except requests.exceptions.RequestException as e:
                if self.logger:
                    self.logger.warning(f"DeepSeek API请求失败 (尝试 {attempt + 1}/{max_retries}): {e}")
                if attempt == max_retries - 1:
                    # 最后一次尝试失败，返回空决策
                    return self._get_empty_decision("API请求失败")
            except Exception as e:
                if self.logger:
                    self.logger.error(f"DeepSeek分析异常: {e}")
                return self._get_empty_decision(f"分析异常: {str(e)}")
        
        return self._get_empty_decision("达到最大重试次数")
    
    def _parse_ai_response(self, response: str, max_leverage: int = 20) -> Dict[str, Any]:
        """
        解析AI响应文本，提取JSON决策
        
        Args:
            response: AI响应文本
            max_leverage: 最大允许杠杆倍数
        
        Returns:
            解析后的决策字典
        """
        try:
            # 尝试直接解析JSON
            decision = json.loads(response)
            
            # 验证必需字段
            if 'actions' not in decision:
                decision['actions'] = []
            if 'analysis' not in decision:
                decision['analysis'] = '未提供分析'
            if 'confidence' not in decision:
                decision['confidence'] = 0.5  # 默认置信度
            
            # 记录置信度
            confidence = decision.get('confidence', 0.5)
            if self.logger:
                self.logger.info(f"决策置信度: {confidence:.2f}")
                if confidence < 0.7 and len(decision.get('actions', [])) > 0:
                    self.logger.warning(f"⚠️ 置信度较低({confidence:.2f})但仍有操作，请注意风险")
            
            # 验证actions格式
            valid_actions = []
            for action in decision.get('actions', []):
                if self._validate_action(action, max_leverage):
                    valid_actions.append(action)
                else:
                    if self.logger:
                        self.logger.warning(f"无效的操作指令: {action}")
            
            decision['actions'] = valid_actions
            return decision
            
        except json.JSONDecodeError:
            # 如果不是纯JSON，尝试提取JSON部分
            if self.logger:
                self.logger.warning("AI响应不是纯JSON格式，尝试提取")
            
            import re
            
            # 策略1：尝试找到JSON代码块
            json_match = re.search(r'```json\s*(.*?)\s*```', response, re.DOTALL)
            if json_match:
                try:
                    decision = json.loads(json_match.group(1))
                    if 'actions' not in decision:
                        decision['actions'] = []
                    if self.logger:
                        self.logger.info("✓ 从JSON代码块中提取成功")
                    return decision
                except json.JSONDecodeError:
                    pass
            
            # 策略2：智能查找包含analysis和actions的完整JSON对象（优先！）
            # 使用贪婪匹配确保捕获完整的actions数组
            json_pattern = r'\{\s*"analysis"\s*:\s*"[^"]*"\s*,\s*"confidence"\s*:\s*[\d.]+\s*,\s*"actions"\s*:\s*\[.*\]\s*\}'
            all_json_matches = list(re.finditer(json_pattern, response, re.DOTALL))
            if all_json_matches:
                # 取最后一个匹配（思考模式JSON在末尾）
                json_match = all_json_matches[-1]
                json_str = json_match.group(0)
                try:
                    decision = json.loads(json_str)
                    if 'actions' not in decision:
                        decision['actions'] = []
                    if self.logger:
                        self.logger.info("✓ 通过精确模式匹配提取JSON成功")
                        self.logger.debug(f"提取的JSON: {json_str[:200]}...")
                    return decision
                except json.JSONDecodeError as e:
                    if self.logger:
                        self.logger.debug(f"精确模式匹配JSON解析失败: {e}")
            
            # 策略3：从末尾往前找包含"analysis"的JSON对象
            # 找到所有{的位置，从后往前尝试
            brace_positions = [i for i, char in enumerate(response) if char == '{']
            for start_pos in reversed(brace_positions):
                json_candidate = response[start_pos:]
                # 检查是否包含"analysis"（避免提取内层对象）
                if '"analysis"' not in json_candidate[:200]:  # 前200字符内应该有analysis
                    continue
                    
                # 找到匹配的右括号
                brace_count = 0
                end_pos = -1
                for i, char in enumerate(json_candidate):
                    if char == '{':
                        brace_count += 1
                    elif char == '}':
                        brace_count -= 1
                        if brace_count == 0:
                            end_pos = i + 1
                            break
                
                if end_pos > 0:
                    json_str = json_candidate[:end_pos]
                    try:
                        decision = json.loads(json_str)
                        # 验证是decision对象（必须有analysis和actions）
                        if 'analysis' in decision and 'actions' in decision:
                            if self.logger:
                                self.logger.info("✓ 从响应中智能提取JSON成功")
                            return decision
                    except json.JSONDecodeError:
                        continue  # 尝试下一个{位置
            
            # 策略4：宽松匹配，查找包含analysis的任何JSON
            all_json_matches = list(re.finditer(r'\{[^{}]*"analysis"[^{}]*"actions".*?\}', response, re.DOTALL))
            if all_json_matches:
                # 取最后一个匹配
                json_match = all_json_matches[-1]
                try:
                    decision = json.loads(json_match.group(0))
                    if 'actions' not in decision:
                        decision['actions'] = []
                    if self.logger:
                        self.logger.info("✓ 通过模式匹配提取JSON成功")
                    return decision
                except json.JSONDecodeError:
                    pass
            
            # 策略4：贪婪匹配最大的JSON对象
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                try:
                    decision = json.loads(json_match.group(0))
                    if 'actions' not in decision:
                        decision['actions'] = []
                    if self.logger:
                        self.logger.info("✓ 通过贪婪匹配提取JSON成功")
                    return decision
                except json.JSONDecodeError:
                    pass
            
            # 无法解析，返回空决策
            if self.logger:
                self.logger.error(f"无法从响应中提取JSON，响应长度: {len(response)}")
                # 记录响应的开头、中间、结尾用于调试
                if len(response) > 200:
                    self.logger.debug(f"响应开头: {response[:100]}")
                    self.logger.debug(f"响应结尾: {response[-100:]}")
            return self._get_empty_decision("无法解析AI响应")
    
    def _validate_action(self, action: Dict, max_leverage: int = 20) -> bool:
        """
        验证操作指令的有效性
        
        Args:
            action: 操作指令字典
            max_leverage: 最大允许杠杆倍数
        
        Returns:
            是否有效
        """
        # 检查必需字段
        if 'action' not in action:
            return False
        
        # 检查操作类型
        valid_action_types = ['open_long', 'open_short', 'close_position', 'adjust_leverage', 'hold']
        if action['action'] not in valid_action_types:
            return False
        
        # hold操作不需要symbol，直接忽略
        if action['action'] == 'hold':
            if self.logger:
                self.logger.info("AI选择观望，不执行操作")
            return False  # 返回False会被过滤掉，相当于不操作
        
        # 其他操作需要检查symbol
        if 'symbol' not in action:
            return False
        
        # 检查币种
        valid_symbols = ['BTC', 'ETH', 'BNB', 'DOGE', 'TRUMP', 'XRP', 'SOL', 'BCH', 'LTC']
        if action['symbol'] not in valid_symbols:
            if self.logger:
                self.logger.warning(f"无效的币种: {action['symbol']}")
            return False
        
        # 如果是开仓操作，必须有size和leverage
        if action['action'] in ['open_long', 'open_short']:
            if 'size' not in action or action['size'] <= 0:
                return False
            
            # 检查杠杆倍数
            if 'leverage' not in action:
                # 如果没有指定杠杆，设置默认值
                action['leverage'] = 3
                if self.logger:
                    self.logger.warning(f"操作未指定杠杆，使用默认值3x")
            
            leverage = action.get('leverage', 3)
            if not isinstance(leverage, (int, float)) or leverage < 1 or leverage > max_leverage:
                if self.logger:
                    self.logger.warning(f"杠杆倍数{leverage}不在有效范围[1, {max_leverage}]内")
                # 修正为合理值
                action['leverage'] = max(1, min(int(leverage), max_leverage))
        
        # 如果是调整杠杆操作，必须有leverage参数
        if action['action'] == 'adjust_leverage':
            if 'leverage' not in action:
                if self.logger:
                    self.logger.warning(f"adjust_leverage操作未指定杠杆，跳过")
                return False
            
            leverage = action.get('leverage')
            if not isinstance(leverage, (int, float)) or leverage < 1 or leverage > max_leverage:
                if self.logger:
                    self.logger.warning(f"杠杆倍数{leverage}不在有效范围[1, {max_leverage}]内")
                return False
            
            action['leverage'] = max(1, min(int(leverage), max_leverage))
        
        return True
    
    def _get_empty_decision(self, reason: str = "") -> Dict[str, Any]:
        """
        获取空决策（不执行任何操作）
        
        Args:
            reason: 原因说明
        
        Returns:
            空决策字典
        """
        return {
            'analysis': f'无法做出决策: {reason}',
            'actions': []
        }

