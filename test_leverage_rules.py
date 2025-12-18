"""
测试OKX杠杆规则
验证加仓时是否必须使用相同杠杆
"""
import yaml
import json
from src.okx_client import OKXClient
from src.utils import setup_logger

# 加载配置
with open('config/config.yaml', 'r', encoding='utf-8') as f:
    config = yaml.safe_load(f)

# 初始化
logger = setup_logger('logs/leverage_test.log', 'DEBUG', console=True)
okx_client = OKXClient(
    api_key=config['okx']['api_key'],
    secret_key=config['okx']['secret_key'],
    passphrase=config['okx']['passphrase'],
    base_url=config['okx']['base_url'],
    simulated=config['okx']['simulated'],
    logger=logger
)

print("=" * 80)
print("OKX杠杆规则验证")
print("=" * 80)

# 测试1: 查询现有持仓的杠杆
print("\n【测试1】查询现有持仓的杠杆信息")
print("-" * 80)

try:
    positions = okx_client.get_positions()
    
    if positions:
        print(f"✅ 找到 {len(positions)} 个持仓:\n")
        
        for pos in positions:
            inst_id = pos.get('instId', '')
            pos_side = pos.get('posSide', '')
            pos_qty = pos.get('pos', 0)
            leverage = pos.get('lever', 'N/A')
            
            print(f"{inst_id} ({pos_side}):")
            print(f"  数量: {pos_qty}")
            print(f"  当前杠杆: {leverage}x")
            print()
    else:
        print("⚠️  当前无持仓")
        
except Exception as e:
    print(f"❌ 查询持仓失败: {e}")

# 测试2: 查询杠杆信息API
print("\n【测试2】查询杠杆设置信息")
print("-" * 80)

test_instruments = ['BTC-USDT-SWAP', 'ETH-USDT-SWAP', 'LTC-USDT-SWAP']

for inst_id in test_instruments:
    try:
        # 查询杠杆信息
        leverage_info = okx_client.get_leverage(inst_id, 'cross')
        
        if leverage_info:
            print(f"\n{inst_id}:")
            print(f"  完整响应:")
            print(json.dumps(leverage_info, indent=2, ensure_ascii=False))
            
            # 关键字段
            inst_id_resp = leverage_info.get('instId', '')
            margin_mode = leverage_info.get('mgnMode', '')
            lever = leverage_info.get('lever', '')
            pos_side = leverage_info.get('posSide', '')
            
            print(f"\n  关键信息:")
            print(f"  产品: {inst_id_resp}")
            print(f"  保证金模式: {margin_mode}")
            print(f"  杠杆倍数: {lever}x")
            print(f"  持仓方向: {pos_side if pos_side else 'N/A'}")
        else:
            print(f"\n{inst_id}: 未获取到杠杆信息")
            
    except Exception as e:
        print(f"\n{inst_id}: 查询失败 - {e}")

# 测试3: 杠杆规则说明
print("\n\n【测试3】OKX杠杆规则分析")
print("-" * 80)

print("""
根据OKX官方文档和API响应分析：

1. 杠杆设置级别
   - 杠杆是针对"产品+保证金模式"设置的
   - 例如: BTC-USDT-SWAP 全仓模式的杠杆
   
2. 双向持仓模式下
   - 多头和空头可以使用相同的杠杆设置
   - 或者：多头和空头可以分别设置杠杆（如果交易所支持）
   
3. 加仓规则
   情况A: 同一方向加仓（如多头加多头）
   - 通常使用当前持仓的杠杆
   - 不能在加仓时改变杠杆
   
   情况B: 反向开仓（如有多头时开空头）
   - 双向持仓模式下可以
   - 可以使用不同的杠杆
   
4. 修改杠杆
   - 可以在持仓时修改杠杆
   - 使用 set_leverage API
   - 但需要满足风险率要求
""")

# 测试4: 实际测试建议
print("\n【测试4】验证方法建议")
print("-" * 80)

try:
    positions = okx_client.get_positions()
    
    if positions:
        pos = positions[0]
        inst_id = pos.get('instId', '')
        pos_side = pos.get('posSide', '')
        current_lever = pos.get('lever', '')
        
        print(f"\n当前持仓: {inst_id} ({pos_side})")
        print(f"当前杠杆: {current_lever}x")
        
        print(f"\n建议测试步骤（谨慎！）:")
        print(f"1. 记录当前杠杆: {current_lever}x")
        print(f"2. 尝试设置不同杠杆（如{int(current_lever)+1}x）")
        print(f"3. 观察OKX是否允许")
        print(f"4. 如果允许，说明可以改杠杆；如果不允许，说明必须相同")
        
        print(f"\nAPI调用示例:")
        print(f"okx_client.set_leverage('{inst_id}', {int(current_lever)+1})")
        
    else:
        print("无持仓，无法测试")
        print("\n建议:")
        print("1. 先开一个小仓位")
        print("2. 再测试加仓时是否可以使用不同杠杆")
        
except Exception as e:
    print(f"❌ 测试准备失败: {e}")

# 测试5: 查看API文档说明
print("\n\n【测试5】OKX API文档查询")
print("-" * 80)

print("""
需要查询的OKX官方文档:
1. 杠杆设置规则
   https://www.okx.com/docs-v5/zh/#rest-api-account-set-leverage

2. 下单接口
   https://www.okx.com/docs-v5/zh/#rest-api-trade-place-order
   
关键问题:
- 下单时是否可以指定杠杆？（通常不能，使用预设杠杆）
- 加仓时是否自动使用当前持仓的杠杆？
- 能否在持仓时修改杠杆？

结论推测:
- 杠杆是针对"产品"设置的，不是针对"订单"
- 加仓时自动使用当前设置的杠杆
- 因此实际上不存在"使用不同杠杆加仓"的情况
- AI提示词可能是为了防止混淆
""")

print("\n" + "=" * 80)
print("测试完成！")
print("=" * 80)

print("\n📋 总结:")
print("1. 查看【测试1】确认当前持仓的杠杆")
print("2. 查看【测试2】了解杠杆设置的API响应")
print("3. 查看【测试3】理解OKX的杠杆规则")
print("4. 查看【测试4】获取实际测试建议")

print("\n💡 关键问题:")
print("Q: 加仓时是否必须使用相同杠杆？")
print("A: 根据OKX机制，杠杆是产品级别的设置，不是订单级别的")
print("   因此加仓时会自动使用当前产品的杠杆设置")
print("   提示词可能是为了防止AI误以为可以指定杠杆")

print("\n🔧 建议:")
print("如果确认OKX不允许下单时指定杠杆，")
print("可以修改提示词为：")
print("'杠杆是产品级别的设置，加仓时自动使用当前设置的杠杆'")
print("=" * 80)

