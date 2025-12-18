"""
测试OKX账户持仓模式
验证是否能同时持有同一币种的多空仓位
"""
import yaml
import json
from src.okx_client import OKXClient
from src.utils import setup_logger

# 加载配置
with open('config/config.yaml', 'r', encoding='utf-8') as f:
    config = yaml.safe_load(f)

# 初始化
logger = setup_logger('logs/position_mode_test.log', 'DEBUG', console=True)
okx_client = OKXClient(
    api_key=config['okx']['api_key'],
    secret_key=config['okx']['secret_key'],
    passphrase=config['okx']['passphrase'],
    base_url=config['okx']['base_url'],
    simulated=config['okx']['simulated'],
    logger=logger
)

print("=" * 80)
print("OKX账户持仓模式测试")
print("=" * 80)

# 测试1: 查询账户配置（持仓模式）
print("\n【测试1】查询账户配置")
print("-" * 80)

try:
    # OKX账户配置API
    endpoint = '/api/v5/account/config'
    result = okx_client._request('GET', endpoint)
    
    if result and result.get('code') == '0':
        data = result.get('data', [])
        if data:
            config_info = data[0]
            print("✅ 账户配置信息:")
            print(json.dumps(config_info, indent=2, ensure_ascii=False))
            
            # 关键字段
            pos_mode = config_info.get('posMode', 'unknown')
            print(f"\n关键信息:")
            print(f"  持仓模式(posMode): {pos_mode}")
            
            if pos_mode == 'long_short_mode':
                print(f"  ✅ 双向持仓模式 - 可以同时持有多空仓位")
            elif pos_mode == 'net_mode':
                print(f"  ⚠️  单向持仓模式 - 不能同时持有多空仓位")
            else:
                print(f"  ❓ 未知模式: {pos_mode}")
            
            # 其他配置
            auto_loan = config_info.get('autoLoan', False)
            print(f"  自动借币: {auto_loan}")
    else:
        print(f"❌ API调用失败: {result}")
        
except Exception as e:
    print(f"❌ 查询账户配置失败: {e}")
    import traceback
    traceback.print_exc()

# 测试2: 查询当前持仓（查看posSide字段）
print("\n\n【测试2】查询当前持仓")
print("-" * 80)

try:
    positions = okx_client.get_positions()
    
    if positions:
        print(f"✅ 找到 {len(positions)} 个持仓:\n")
        
        # 统计持仓模式
        pos_modes = {}
        for pos in positions:
            inst_id = pos.get('instId', '')
            pos_side = pos.get('posSide', 'unknown')
            pos_qty = pos.get('pos', 0)
            
            print(f"{inst_id}:")
            print(f"  持仓方向(posSide): {pos_side}")
            print(f"  持仓数量(pos): {pos_qty}")
            print(f"  持仓模式判断: {'双向持仓' if pos_side in ['long', 'short'] else '单向持仓(net)'}")
            print()
            
            # 记录模式
            symbol = inst_id.split('-')[0]
            if symbol not in pos_modes:
                pos_modes[symbol] = []
            pos_modes[symbol].append(pos_side)
        
        # 检查是否有同一币种的多空持仓
        print("持仓模式分析:")
        has_both_sides = False
        for symbol, sides in pos_modes.items():
            if 'long' in sides and 'short' in sides:
                print(f"  ✅ {symbol}: 同时持有多空仓位！")
                has_both_sides = True
            else:
                print(f"  {symbol}: {'多头' if 'long' in sides else '空头' if 'short' in sides else '单向'}持仓")
        
        if not has_both_sides:
            print("\n⚠️  当前没有币种同时持有多空仓位")
    else:
        print("⚠️  当前无持仓")
        
except Exception as e:
    print(f"❌ 查询持仓失败: {e}")

# 测试3: 尝试设置持仓模式
print("\n\n【测试3】查询持仓模式设置API")
print("-" * 80)
print("注意: 只查询，不修改")

try:
    # 查询持仓模式设置
    endpoint = '/api/v5/account/config'
    result = okx_client._request('GET', endpoint)
    
    if result and result.get('code') == '0':
        data = result.get('data', [])
        if data:
            config_info = data[0]
            pos_mode = config_info.get('posMode', 'unknown')
            
            print(f"当前持仓模式: {pos_mode}")
            
            if pos_mode == 'net_mode':
                print("\n如果需要改为双向持仓模式:")
                print("  1. 登录OKX网页版")
                print("  2. 进入 交易设置 > 持仓模式")
                print("  3. 选择 '买卖模式'（双向持仓）")
                print("  4. 或使用API: POST /api/v5/account/set-position-mode")
                print("     参数: {\"posMode\": \"long_short_mode\"}")
            elif pos_mode == 'long_short_mode':
                print("\n✅ 已是双向持仓模式，可以同时持有多空仓位")
                print("\n如果需要改为单向持仓模式:")
                print("  1. 必须先平掉所有持仓")
                print("  2. 使用API: POST /api/v5/account/set-position-mode")
                print("     参数: {\"posMode\": \"net_mode\"}")
                
except Exception as e:
    print(f"❌ 查询失败: {e}")

# 测试4: 实际测试（如果允许）
print("\n\n【测试4】实际持仓测试建议")
print("-" * 80)

try:
    positions = okx_client.get_positions()
    
    # 查找测试用的币种（建议用LTC或其他低价币种）
    test_symbol = None
    for pos in positions:
        inst_id = pos.get('instId', '')
        symbol = inst_id.split('-')[0]
        if symbol in ['LTC', 'XRP', 'DOGE']:  # 低价币种
            test_symbol = symbol
            break
    
    if not test_symbol:
        test_symbol = 'LTC'  # 默认使用LTC
    
    print(f"建议使用 {test_symbol} 进行测试\n")
    
    print("测试步骤（谨慎操作，建议模拟盘）:")
    print(f"  1. 开一个{test_symbol}的小额多单（如0.1个币）")
    print(f"  2. 尝试再开一个{test_symbol}的小额空单（如0.1个币）")
    print(f"  3. 观察结果:")
    print(f"     - 如果成功: 账户是双向持仓模式 ✅")
    print(f"     - 如果失败: 账户是单向持仓模式 ⚠️")
    
    print("\n⚠️  注意事项:")
    print("  - 建议在模拟盘测试")
    print("  - 使用小额资金")
    print("  - 测试完记得平仓")
    
except Exception as e:
    print(f"❌ 测试准备失败: {e}")

# 测试5: 查看代码中的持仓模式检测逻辑
print("\n\n【测试5】代码中的持仓模式检测")
print("-" * 80)

try:
    # 测试okx_client的_is_net_mode方法
    test_inst_id = 'BTC-USDT-SWAP'
    is_net = okx_client._is_net_mode(test_inst_id)
    
    print(f"调用 _is_net_mode('{test_inst_id}'):")
    print(f"  返回: {is_net}")
    print(f"  解释: {'单向持仓模式(net)' if is_net else '双向持仓模式(long/short)'}")
    
except Exception as e:
    print(f"❌ 测试失败: {e}")

print("\n" + "=" * 80)
print("测试完成！")
print("=" * 80)

print("\n📋 总结:")
print("1. 查看【测试1】的posMode字段，确认账户持仓模式")
print("2. 查看【测试2】的posSide字段，确认当前持仓的方向标识")
print("3. 如果posMode=long_short_mode，可以同时持有多空")
print("4. 如果posMode=net_mode，不能同时持有多空")
print("\n💡 提示:")
print("- 大部分用户默认是双向持仓模式(long_short_mode)")
print("- 双向持仓更灵活，可以对冲风险")
print("- 但也更复杂，需要明确指定posSide参数")
print("=" * 80)

