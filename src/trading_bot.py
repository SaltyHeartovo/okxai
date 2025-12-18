"""
交易机器人主逻辑
整合OKX API、DeepSeek AI、数据收集器，实现自动化交易循环
"""
import time
import requests
from typing import Dict, Any
from src.okx_client import OKXClient, INSTRUMENTS, coin_amount_to_contracts
from src.deepseek_client import DeepSeekClient
from src.data_collector import DataCollector


class TradingBot:
    """交易机器人"""
    
    def __init__(self, okx_client: OKXClient, deepseek_client: DeepSeekClient, 
                 data_collector: DataCollector, config: Dict, logger=None):
        """
        初始化交易机器人
        
        Args:
            okx_client: OKX客户端
            deepseek_client: DeepSeek客户端
            data_collector: 数据收集器
            config: 配置字典
            logger: 日志对象
        """
        self.okx_client = okx_client
        self.deepseek_client = deepseek_client
        self.data_collector = data_collector
        self.config = config
        self.logger = logger
        
        self.running = False
        self.cycle_count = 0
    
    def start(self):
        """启动交易机器人"""
        self.running = True
        interval = self.config.get('trading', {}).get('interval', 180)
        
        if self.logger:
            self.logger.info("=" * 80)
            self.logger.info("交易机器人启动")
            self.logger.info(f"监控币种: {', '.join(self.config.get('trading', {}).get('symbols', []))}")
            self.logger.info(f"运行间隔: {interval}秒 ({interval // 60}分钟)")
            self.logger.info(f"模拟盘模式: {self.config.get('okx', {}).get('simulated', True)}")
            self.logger.info("=" * 80)
        
        try:
            while self.running:
                self.cycle_count += 1
                
                if self.logger:
                    self.logger.info(f"\n{'=' * 80}")
                    self.logger.info(f"第 {self.cycle_count} 轮交易周期开始")
                    self.logger.info(f"{'=' * 80}")
                
                # 执行一轮交易循环
                self.run_cycle()
                
                if self.logger:
                    self.logger.info(f"第 {self.cycle_count} 轮交易周期结束")
                    self.logger.info(f"等待 {interval} 秒...")
                
                # 等待指定时间
                time.sleep(interval)
                
        except KeyboardInterrupt:
            if self.logger:
                self.logger.info("\n收到停止信号，正在安全退出...")
        except Exception as e:
            if self.logger:
                self.logger.error(f"交易机器人运行异常: {e}", exc_info=True)
        finally:
            self.stop()
    
    def stop(self):
        """停止交易机器人"""
        self.running = False
        if self.logger:
            self.logger.info("交易机器人已停止")
    
    def run_cycle(self):
        """运行一轮完整的交易循环"""
        try:
            # 1. 收集数据
            if self.logger:
                self.logger.info("\n[步骤 1/4] 收集市场数据...")
            
            all_data = self.data_collector.collect_all_data()
            market_data = all_data['market_data']
            account_info = all_data['account_info']
            positions = all_data['positions']
            
            if not market_data:
                if self.logger:
                    self.logger.warning("未能获取市场数据，跳过本轮")
                return
            
            # 2. AI分析和决策
            if self.logger:
                self.logger.info("\n[步骤 2/4] 调用AI分析...")
            
            max_leverage = self.config.get('trading', {}).get('max_leverage', 20)
            decision = self.deepseek_client.analyze_and_decide(
                market_data=market_data,
                account_info=account_info,
                positions=positions,
                max_leverage=max_leverage
            )
            
            if self.logger:
                self.logger.info(f"AI分析: {decision.get('analysis', '无')}")
                self.logger.info(f"AI决策操作数: {len(decision.get('actions', []))}")
            
            # 记录AI决策到API服务器（供前端展示）
            try:
                # 优先使用思考过程，如果没有则用analysis
                reasoning = decision.get('reasoning', '')
                analysis = decision.get('analysis', '')
                
                # 如果有思考过程，将其作为主要展示内容
                display_content = reasoning if reasoning else analysis
                
                requests.post(
                    'http://localhost:8000/api/ai/decisions/record',
                    json={
                        'analysis': display_content,
                        'actions': decision.get('actions', []),
                        'confidence': decision.get('confidence', 0)
                    },
                    timeout=2
                )
            except Exception as e:
                if self.logger:
                    self.logger.debug(f"记录AI决策失败（不影响交易）: {e}")
                pass  # 记录失败不影响交易
            
            # 3. 执行交易操作
            if self.logger:
                self.logger.info("\n[步骤 3/4] 执行交易操作...")
            
            actions = decision.get('actions', [])
            if not actions:
                if self.logger:
                    self.logger.info("AI决定不执行任何操作（持仓不变）")
            else:
                self.execute_actions(actions, account_info)
            
            # 4. 记录总结
            if self.logger:
                self.logger.info("\n[步骤 4/4] 周期总结")
                self.logger.info(f"账户权益: {account_info.get('total_equity', 0):.2f} USDT")
                self.logger.info(f"可用余额: {account_info.get('available_balance', 0):.2f} USDT")
                self.logger.info(f"未实现盈亏: {account_info.get('unrealized_pnl', 0):.2f} USDT")
                self.logger.info(f"持仓数量: {len(positions)}")
        
        except Exception as e:
            if self.logger:
                self.logger.error(f"交易周期执行异常: {e}", exc_info=True)
    
    def execute_actions(self, actions: list, account_info: Dict):
        """
        执行AI决策的交易操作
        
        Args:
            actions: 操作列表
            account_info: 账户信息
        """
        for i, action in enumerate(actions, 1):
            try:
                action_type = action.get('action')
                symbol = action.get('symbol')
                size = action.get('size', 0)
                reason = action.get('reason', '无')
                
                if self.logger:
                    self.logger.info(f"\n操作 {i}/{len(actions)}: {action_type} {symbol}")
                    self.logger.info(f"  原因: {reason}")
                
                # 获取产品ID
                inst_id = INSTRUMENTS.get(symbol)
                if not inst_id:
                    if self.logger:
                        self.logger.error(f"  未找到币种 {symbol} 的产品ID")
                    continue
                
                # 执行不同类型的操作
                if action_type == 'open_long':
                    leverage = action.get('leverage', 3)
                    self._execute_open_long(inst_id, symbol, size, leverage, reason, account_info)
                
                elif action_type == 'open_short':
                    leverage = action.get('leverage', 3)
                    self._execute_open_short(inst_id, symbol, size, leverage, reason, account_info)
                
                elif action_type == 'close_position':
                    self._execute_close_position(inst_id, symbol, reason)
                    
                    # 平仓后刷新账户余额（等待结算）
                    if i < len(actions):  # 如果还有后续操作
                        if self.logger:
                            self.logger.info("  等待平仓结算...")
                        time.sleep(2)  # 等待2秒让平仓结算
                        
                        # 重新获取账户余额
                        try:
                            balance_data = self.okx_client.get_account_balance()
                            if balance_data and len(balance_data) > 0:
                                account = balance_data[0]
                                details = account.get('details', [])
                                for detail in details:
                                    if detail.get('ccy') == 'USDT':
                                        account_info['available_balance'] = float(detail.get('availBal', 0))
                                        account_info['total_equity'] = float(detail.get('eq', 0))
                                        if self.logger:
                                            self.logger.info(f"  ✓ 已更新账户余额: 可用 {account_info['available_balance']:.2f} USDT")
                                        break
                        except Exception as e:
                            if self.logger:
                                self.logger.warning(f"  刷新账户余额失败: {e}")
                
                elif action_type == 'adjust_leverage':
                    leverage = action.get('leverage', 3)
                    self._execute_adjust_leverage(inst_id, symbol, leverage, reason)
                
                else:
                    if self.logger:
                        self.logger.warning(f"  未知操作类型: {action_type}")
                
                # 操作之间稍作延迟
                time.sleep(1)
            
            except Exception as e:
                if self.logger:
                    self.logger.error(f"执行操作异常: {e}", exc_info=True)
    
    def _execute_open_long(self, inst_id: str, symbol: str, size: float, leverage: int, reason: str, account_info: Dict):
        """
        执行开多仓操作（支持加仓）
        
        Args:
            inst_id: 产品ID
            symbol: 币种符号
            size: 币的数量（由AI决定，如0.5个BTC）
            leverage: 杠杆倍数（由AI决定）
            reason: 原因
            account_info: 账户信息（用于保证金验证）
        """
        try:
            # 将AI指定的币数量转换为合约张数
            contracts = coin_amount_to_contracts(symbol, size)
            
            # 检查是否已有持仓
            position = self.okx_client.get_position(inst_id)
            existing_pos = 0
            existing_side = None
            if position:
                existing_pos = float(position.get('pos', 0))
                # 关键修复：使用posSide判断方向，而非pos正负
                pos_side = position.get('posSide', 'net')
                if pos_side == 'long':
                    existing_side = 'long'
                elif pos_side == 'short':
                    existing_side = 'short'
                else:
                    # 单向持仓模式，用pos正负判断
                    existing_side = 'long' if existing_pos > 0 else 'short'
            
            if existing_side == 'long' and existing_pos != 0:
                # 已有多头持仓，这是加仓操作
                if self.logger:
                    self.logger.info(f"  加仓多单: {symbol}, 现有: {abs(existing_pos)}张, 增加: {size}个 ({contracts}张), 杠杆: {leverage}x")
            elif existing_side == 'short' and existing_pos != 0:
                # 已有空头持仓，不能直接开多仓
                if self.logger:
                    self.logger.warning(f"  {symbol} 已有空头持仓（{abs(existing_pos)}张），请先平仓或使用对冲模式")
                return
            else:
                # 无持仓，正常开仓
                if self.logger:
                    self.logger.info(f"  开多仓: {symbol}, 数量: {size}个 ({contracts}张), 杠杆: {leverage}x")
            
            # ✅ 开仓前验证保证金是否足够
            required_margin = self.okx_client.calculate_required_margin(inst_id, size, leverage)
            if required_margin:
                available_balance = account_info.get('available_balance', 0)
                if required_margin > available_balance * 0.7:  # 保留30%缓冲
                    if self.logger:
                        self.logger.warning(f"  ⚠️  保证金不足，需要: {required_margin:.2f} USDT, 可用: {available_balance:.2f} USDT")
                        self.logger.warning(f"  建议保留30%缓冲，实际可用: {available_balance * 0.7:.2f} USDT")
                    
                    # 尝试获取OKX建议的最大可开仓量
                    try:
                        max_size_info = self.okx_client.get_max_available_size(inst_id, 'cross', 'buy')
                        if max_size_info:
                            max_buy = float(max_size_info.get('maxBuy', 0))
                            if self.logger:
                                self.logger.info(f"  OKX最大可买: {max_buy} 张合约")
                                # 将合约张数转换为币数量
                                from src.okx_client import contracts_to_coin_amount
                                max_coin = contracts_to_coin_amount(symbol, max_buy)
                                self.logger.info(f"  建议开仓数量: {max_coin:.4f} 个 {symbol}")
                    except Exception as e:
                        if self.logger:
                            self.logger.debug(f"  获取最大可开仓量失败: {e}")
                    
                    return
                else:
                    if self.logger:
                        self.logger.info(f"  ✓ 保证金验证通过: 需要{required_margin:.2f} USDT, 可用{available_balance:.2f} USDT")
            
            # 设置杠杆倍数（使用AI决定的杠杆）
            try:
                self.okx_client.set_leverage(inst_id, leverage)
                if self.logger:
                    self.logger.info(f"  ✓ 设置杠杆: {leverage}x")
            except Exception as e:
                if self.logger:
                    self.logger.warning(f"  设置杠杆失败（可能已设置）: {e}")
            
            # 执行开多仓（或加仓），使用合约张数
            result = self.okx_client.open_long(inst_id, contracts)
            
            if result and len(result) > 0:
                order_id = result[0].get('ordId')
                if self.logger:
                    if existing_pos > 0:
                        self.logger.info(f"  ✓ 加仓成功，订单ID: {order_id}")
                    else:
                        self.logger.info(f"  ✓ 开多仓成功，订单ID: {order_id}")
            else:
                if self.logger:
                    self.logger.warning(f"  操作未返回订单信息")
        
        except Exception as e:
            if self.logger:
                self.logger.error(f"  开多仓/加仓失败: {e}")
    
    def _execute_open_short(self, inst_id: str, symbol: str, size: float, leverage: int, reason: str, account_info: Dict):
        """
        执行开空仓操作（支持加仓）
        
        Args:
            inst_id: 产品ID
            symbol: 币种符号
            size: 币的数量（由AI决定，如0.5个BTC）
            leverage: 杠杆倍数（由AI决定）
            reason: 原因
            account_info: 账户信息（用于保证金验证）
        """
        try:
            # 将AI指定的币数量转换为合约张数
            contracts = coin_amount_to_contracts(symbol, size)
            
            # 检查是否已有持仓
            position = self.okx_client.get_position(inst_id)
            existing_pos = 0
            existing_side = None
            if position:
                existing_pos = float(position.get('pos', 0))
                # 关键修复：使用posSide判断方向，而非pos正负
                pos_side = position.get('posSide', 'net')
                if pos_side == 'long':
                    existing_side = 'long'
                elif pos_side == 'short':
                    existing_side = 'short'
                else:
                    # 单向持仓模式，用pos正负判断
                    existing_side = 'long' if existing_pos > 0 else 'short'
            
            if existing_side == 'short' and existing_pos != 0:
                # 已有空头持仓，这是加仓操作
                if self.logger:
                    self.logger.info(f"  加仓空单: {symbol}, 现有: {abs(existing_pos)}张, 增加: {size}个 ({contracts}张), 杠杆: {leverage}x")
            elif existing_side == 'long' and existing_pos != 0:
                # 已有多头持仓，不能直接开空仓
                if self.logger:
                    self.logger.warning(f"  {symbol} 已有多头持仓（{abs(existing_pos)}张），请先平仓或使用对冲模式")
                return
            else:
                # 无持仓，正常开仓
                if self.logger:
                    self.logger.info(f"  开空仓: {symbol}, 数量: {size}个 ({contracts}张), 杠杆: {leverage}x")
            
            # ✅ 开仓前验证保证金是否足够
            required_margin = self.okx_client.calculate_required_margin(inst_id, size, leverage)
            if required_margin:
                available_balance = account_info.get('available_balance', 0)
                if required_margin > available_balance * 0.7:  # 保留30%缓冲
                    if self.logger:
                        self.logger.warning(f"  ⚠️  保证金不足，需要: {required_margin:.2f} USDT, 可用: {available_balance:.2f} USDT")
                        self.logger.warning(f"  建议保留30%缓冲，实际可用: {available_balance * 0.7:.2f} USDT")
                    
                    # 尝试获取OKX建议的最大可开仓量
                    try:
                        max_size_info = self.okx_client.get_max_available_size(inst_id, 'cross', 'sell')
                        if max_size_info:
                            max_sell = float(max_size_info.get('maxSell', 0))
                            if self.logger:
                                self.logger.info(f"  OKX最大可卖: {max_sell} 张合约")
                                # 将合约张数转换为币数量
                                from src.okx_client import contracts_to_coin_amount
                                max_coin = contracts_to_coin_amount(symbol, max_sell)
                                self.logger.info(f"  建议开仓数量: {max_coin:.4f} 个 {symbol}")
                    except Exception as e:
                        if self.logger:
                            self.logger.debug(f"  获取最大可开仓量失败: {e}")
                    
                    return
                else:
                    if self.logger:
                        self.logger.info(f"  ✓ 保证金验证通过: 需要{required_margin:.2f} USDT, 可用{available_balance:.2f} USDT")
            
            # 设置杠杆倍数（使用AI决定的杠杆）
            try:
                self.okx_client.set_leverage(inst_id, leverage)
                if self.logger:
                    self.logger.info(f"  ✓ 设置杠杆: {leverage}x")
            except Exception as e:
                if self.logger:
                    self.logger.warning(f"  设置杠杆失败（可能已设置）: {e}")
            
            # 执行开空仓（或加仓），使用合约张数
            result = self.okx_client.open_short(inst_id, contracts)
            
            if result and len(result) > 0:
                order_id = result[0].get('ordId')
                if self.logger:
                    if existing_pos < 0:
                        self.logger.info(f"  ✓ 加仓成功，订单ID: {order_id}")
                    else:
                        self.logger.info(f"  ✓ 开空仓成功，订单ID: {order_id}")
            else:
                if self.logger:
                    self.logger.warning(f"  操作未返回订单信息")
        
        except Exception as e:
            if self.logger:
                self.logger.error(f"  开空仓/加仓失败: {e}")
    
    def _execute_close_position(self, inst_id: str, symbol: str, reason: str):
        """
        执行平仓操作
        
        Args:
            inst_id: 产品ID
            symbol: 币种符号
            reason: 原因
        """
        try:
            if self.logger:
                self.logger.info(f"  平仓: {symbol}")
            
            # 获取持仓
            position = self.okx_client.get_position(inst_id)
            if not position:
                if self.logger:
                    self.logger.info(f"  {symbol} 无持仓，无需平仓")
                return
            
            pos_qty = float(position.get('pos', 0))
            if pos_qty == 0:
                if self.logger:
                    self.logger.info(f"  {symbol} 持仓为0，无需平仓")
                return
            
            # 执行平仓
            result = self.okx_client.close_position(inst_id)
            
            if result and len(result) > 0:
                order_id = result[0].get('ordId')
                if self.logger:
                    self.logger.info(f"  ✓ 平仓成功，订单ID: {order_id}")
            else:
                if self.logger:
                    self.logger.warning(f"  平仓未返回订单信息")
        
        except Exception as e:
            if self.logger:
                self.logger.error(f"  平仓失败: {e}")
    
    def _execute_adjust_leverage(self, inst_id: str, symbol: str, leverage: int, reason: str):
        """
        执行调整杠杆操作
        
        Args:
            inst_id: 产品ID
            symbol: 币种符号
            leverage: 目标杠杆倍数
            reason: 原因
        """
        try:
            if self.logger:
                self.logger.info(f"  调整杠杆: {symbol} → {leverage}x")
                self.logger.info(f"  原因: {reason}")
            
            # 检查是否有持仓
            position = self.okx_client.get_position(inst_id)
            if position and float(position.get('pos', 0)) != 0:
                current_leverage = position.get('lever', 'unknown')
                if self.logger:
                    self.logger.info(f"  当前杠杆: {current_leverage}x")
            
            # 调整杠杆倍数
            result = self.okx_client.set_leverage(inst_id, leverage)
            
            if result and len(result) > 0:
                new_leverage = result[0].get('lever', leverage)
                if self.logger:
                    self.logger.info(f"  ✓ 杠杆调整成功: {new_leverage}x")
            else:
                if self.logger:
                    self.logger.info(f"  ✓ 杠杆调整为: {leverage}x")
        
        except Exception as e:
            if self.logger:
                self.logger.error(f"  调整杠杆失败: {e}")

