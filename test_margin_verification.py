"""
测试保证金验证功能
验证OKX API的最大可开仓量查询和保证金计算
"""
import yaml
from src.okx_client import OKXClient
from src.utils import setup_logger

# 加载配置
with open('config/config.yaml', 'r', encoding='utf-8') as f:
    config = yaml.safe_load(f)

# 初始化
logger = setup_logger('logs/margin_test.log', 'DEBUG', console=True)
okx_client = OKXClient(
    api_key=config['okx']['api_key'],
    secret_key=config['okx']['secret_key'],
    passphrase=config['okx']['passphrase'],
    base_url=config['okx']['base_url'],
    simulated=config['okx']['simulated'],
    logger=logger
)

print("=" * 80)
print("保证金验证功能测试")
print("=" * 80)

# 测试1: 查询账户余额
print("\n【测试1】查询账户余额")
print("-" * 80)

try:
    balance_data = okx_client.get_account_balance()
    if balance_data and len(balance_data) > 0:
        account = balance_data[0]
        details = account.get('details', [])
        
        for detail in details:
            if detail.get('ccy') == 'USDT':
                total_equity = float(detail.get('eq', 0))
                available_balance = float(detail.get('availBal', 0))
                margin_used = float(detail.get('frozenBal', 0))
                
                print(f"✅ 账户信息（USDT）:")
                print(f"  总权益: {total_equity:.2f} USDT")
                print(f"  可用余额: {available_balance:.2f} USDT")
                print(f"  已用保证金: {margin_used:.2f} USDT")
                print(f"  保留30%缓冲后可用: {available_balance * 0.7:.2f} USDT")
                print(f"  保留40%缓冲后可用: {available_balance * 0.6:.2f} USDT")
                break
    else:
        print("❌ 未能获取账户余额")
        exit(1)
        
except Exception as e:
    print(f"❌ 查询账户余额失败: {e}")
    exit(1)

# 测试2: 获取XRP最大可开仓量（OKX官方API）
print("\n\n【测试2】获取XRP最大可开仓量（OKX官方API）")
print("-" * 80)

try:
    inst_id = 'XRP-USDT-SWAP'
    
    # 获取当前价格
    ticker = okx_client.get_ticker(inst_id)
    current_price = float(ticker.get('last', 0)) if ticker else 0
    print(f"XRP当前价格: ${current_price:.4f}")
    
    # 查询最大可开仓量（做多）
    print("\n查询最大可开仓量（做多）:")
    max_size_buy = okx_client.get_max_available_size(inst_id, 'cross', 'buy')
    if max_size_buy:
        print(f"✅ OKX返回数据:")
        print(f"  maxBuy（最大可买张数）: {max_size_buy.get('maxBuy', 'N/A')}")
        print(f"  maxSell（最大可卖张数）: {max_size_buy.get('maxSell', 'N/A')}")
        
        max_buy_contracts = float(max_size_buy.get('maxBuy', 0))
        if max_buy_contracts > 0:
            # XRP合约面值: 10 XRP/张
            max_buy_coins = max_buy_contracts * 10
            print(f"\n  转换为币数量:")
            print(f"  最大可买: {max_buy_coins:.2f} 个XRP")
            
            # 计算所需保证金（假设10倍杠杆）
            notional = max_buy_coins * current_price
            margin_10x = notional / 10
            margin_20x = notional / 20
            print(f"\n  如果全部开仓:")
            print(f"  名义价值: ${notional:.2f}")
            print(f"  10倍杠杆需要保证金: ${margin_10x:.2f}")
            print(f"  20倍杠杆需要保证金: ${margin_20x:.2f}")
    else:
        print("❌ 未能获取最大可开仓量")
    
    # 查询最大可开仓量（做空）
    print("\n查询最大可开仓量（做空）:")
    max_size_sell = okx_client.get_max_available_size(inst_id, 'cross', 'sell')
    if max_size_sell:
        print(f"✅ OKX返回数据:")
        max_sell_contracts = float(max_size_sell.get('maxSell', 0))
        if max_sell_contracts > 0:
            max_sell_coins = max_sell_contracts * 10
            print(f"  最大可卖: {max_sell_contracts} 张 = {max_sell_coins:.2f} 个XRP")
    
except Exception as e:
    print(f"❌ 查询最大可开仓量失败: {e}")
    import traceback
    traceback.print_exc()

# 测试3: 本地保证金计算
print("\n\n【测试3】本地保证金计算功能")
print("-" * 80)

test_cases = [
    {'symbol': 'XRP', 'inst_id': 'XRP-USDT-SWAP', 'size': 100, 'leverage': 10},
    {'symbol': 'XRP', 'inst_id': 'XRP-USDT-SWAP', 'size': 500, 'leverage': 10},
    {'symbol': 'XRP', 'inst_id': 'XRP-USDT-SWAP', 'size': 1000, 'leverage': 10},
    {'symbol': 'BTC', 'inst_id': 'BTC-USDT-SWAP', 'size': 0.01, 'leverage': 10},
    {'symbol': 'ETH', 'inst_id': 'ETH-USDT-SWAP', 'size': 0.1, 'leverage': 10},
]

print("测试不同数量的保证金需求:\n")

for i, test in enumerate(test_cases, 1):
    symbol = test['symbol']
    inst_id = test['inst_id']
    size = test['size']
    leverage = test['leverage']
    
    try:
        required_margin = okx_client.calculate_required_margin(inst_id, size, leverage)
        if required_margin:
            # 判断是否可以开仓
            can_open = required_margin <= available_balance * 0.7
            status = "✅ 可开仓" if can_open else "❌ 保证金不足"
            
            print(f"测试 {i}: {symbol} {size}个 @ {leverage}x杠杆")
            print(f"  需要保证金: ${required_margin:.2f}")
            print(f"  可用余额70%: ${available_balance * 0.7:.2f}")
            print(f"  {status}")
            
            if not can_open:
                # 计算建议开仓量
                max_margin = available_balance * 0.7
                ticker = okx_client.get_ticker(inst_id)
                current_price = float(ticker.get('last', 0)) if ticker else 0
                if current_price > 0:
                    suggested_size = (max_margin * leverage) / current_price
                    print(f"  建议开仓数量: {suggested_size:.4f} 个{symbol}")
            print()
        else:
            print(f"测试 {i}: 计算失败\n")
    
    except Exception as e:
        print(f"测试 {i}: 异常 - {e}\n")

# 测试4: 模拟AI的1000个XRP决策
print("\n【测试4】模拟AI决策：开空1000个XRP @ 10x杠杆")
print("-" * 80)

try:
    inst_id = 'XRP-USDT-SWAP'
    size = 1000  # AI的决策
    leverage = 10
    
    # 获取当前价格
    ticker = okx_client.get_ticker(inst_id)
    current_price = float(ticker.get('last', 0)) if ticker else 0
    
    print(f"AI决策: 开空 {size} 个XRP")
    print(f"当前价格: ${current_price:.4f}")
    print(f"杠杆倍数: {leverage}x")
    print()
    
    # 计算所需保证金
    required_margin = okx_client.calculate_required_margin(inst_id, size, leverage)
    print(f"计算结果:")
    print(f"  名义价值: ${size * current_price:.2f}")
    print(f"  需要保证金: ${required_margin:.2f}")
    print(f"  可用余额: ${available_balance:.2f}")
    print(f"  可用余额70%: ${available_balance * 0.7:.2f}")
    print()
    
    # 验证
    if required_margin > available_balance * 0.7:
        print("❌ 保证金验证失败 - 需要的保证金超过可用余额的70%")
        print()
        
        # 查询OKX建议
        max_size_info = okx_client.get_max_available_size(inst_id, 'cross', 'sell')
        if max_size_info:
            max_sell = float(max_size_info.get('maxSell', 0))
            max_coin = max_sell * 10  # XRP合约面值10
            print(f"OKX建议:")
            print(f"  最大可开仓: {max_sell} 张合约 = {max_coin:.2f} 个XRP")
            print()
        
        # 本地计算建议
        max_margin = available_balance * 0.7
        suggested_size = (max_margin * leverage) / current_price
        print(f"本地计算建议（保留30%缓冲）:")
        print(f"  建议开仓: {suggested_size:.2f} 个XRP")
        
        # 转换为合约张数
        suggested_contracts = suggested_size / 10  # XRP合约面值10
        print(f"  对应合约: {suggested_contracts:.0f} 张")
    else:
        print("✅ 保证金验证通过 - 可以开仓")
    
except Exception as e:
    print(f"❌ 测试失败: {e}")
    import traceback
    traceback.print_exc()

# 测试5: 测试其他币种
print("\n\n【测试5】测试其他币种的最大可开仓量")
print("-" * 80)

test_symbols = [
    {'symbol': 'BTC', 'inst_id': 'BTC-USDT-SWAP', 'contract_size': 0.01},
    {'symbol': 'ETH', 'inst_id': 'ETH-USDT-SWAP', 'contract_size': 0.1},
    {'symbol': 'SOL', 'inst_id': 'SOL-USDT-SWAP', 'contract_size': 1},
]

for sym_info in test_symbols:
    symbol = sym_info['symbol']
    inst_id = sym_info['inst_id']
    contract_size = sym_info['contract_size']
    
    try:
        # 获取价格
        ticker = okx_client.get_ticker(inst_id)
        if ticker:
            price = float(ticker.get('last', 0))
            
            # 获取最大可开仓量
            max_size_info = okx_client.get_max_available_size(inst_id, 'cross', 'buy')
            if max_size_info:
                max_buy = float(max_size_info.get('maxBuy', 0))
                max_coin = max_buy * contract_size
                
                print(f"\n{symbol}:")
                print(f"  当前价格: ${price:.2f}")
                print(f"  最大可买: {max_buy:.2f} 张 = {max_coin:.4f} 个{symbol}")
                
                # 计算10倍杠杆需要的保证金
                notional = max_coin * price
                margin = notional / 10
                print(f"  10x杠杆需要保证金: ${margin:.2f}")
        
    except Exception as e:
        print(f"\n{symbol}: 查询失败 - {e}")

print("\n" + "=" * 80)
print("测试完成！")
print("=" * 80)
print("\n总结:")
print("1. OKX的 get_max_available_size API 是否正常工作？")
print("2. calculate_required_margin 本地计算是否准确？")
print("3. 保证金验证逻辑是否合理？")
print("4. AI的决策是否会被正确拦截？")
print("\n如果所有测试都通过，说明保证金验证功能正常！")
print("=" * 80)

