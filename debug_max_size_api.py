"""
调试OKX的最大可开仓量API
查看完整的API响应结构
"""
import yaml
import json
from src.okx_client import OKXClient
from src.utils import setup_logger

# 加载配置
with open('config/config.yaml', 'r', encoding='utf-8') as f:
    config = yaml.safe_load(f)

# 初始化
logger = setup_logger('logs/debug.log', 'DEBUG', console=True)
okx_client = OKXClient(
    api_key=config['okx']['api_key'],
    secret_key=config['okx']['secret_key'],
    passphrase=config['okx']['passphrase'],
    base_url=config['okx']['base_url'],
    simulated=config['okx']['simulated'],
    logger=logger
)

print("=" * 80)
print("调试OKX最大可开仓量API")
print("=" * 80)

# 测试多个币种
test_instruments = [
    'XRP-USDT-SWAP',
    'BTC-USDT-SWAP',
    'ETH-USDT-SWAP',
]

for inst_id in test_instruments:
    print(f"\n{'=' * 80}")
    print(f"测试: {inst_id}")
    print(f"{'=' * 80}")
    
    # 获取当前价格
    try:
        ticker = okx_client.get_ticker(inst_id)
        if ticker:
            price = float(ticker.get('last', 0))
            print(f"当前价格: ${price:.4f}")
    except Exception as e:
        print(f"获取价格失败: {e}")
    
    # 测试1: 不带价格参数（市价）
    print("\n【测试1】不带价格参数（市价）")
    print("-" * 80)
    try:
        result = okx_client.get_max_available_size(inst_id, 'cross', 'buy', price=None)
        print("✅ API调用成功")
        print("\n完整响应（JSON格式）:")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        
        if result:
            print("\n关键字段:")
            for key, value in result.items():
                print(f"  {key}: {value}")
    except Exception as e:
        print(f"❌ API调用失败: {e}")
        import traceback
        traceback.print_exc()
    
    # 测试2: 带价格参数（限价）
    print("\n【测试2】带价格参数（限价）")
    print("-" * 80)
    try:
        if ticker:
            price = float(ticker.get('last', 0))
            result = okx_client.get_max_available_size(inst_id, 'cross', 'buy', price=price)
            print("✅ API调用成功")
            print("\n完整响应（JSON格式）:")
            print(json.dumps(result, indent=2, ensure_ascii=False))
    except Exception as e:
        print(f"❌ API调用失败: {e}")
    
    # 测试3: 查询做空
    print("\n【测试3】查询做空方向")
    print("-" * 80)
    try:
        result = okx_client.get_max_available_size(inst_id, 'cross', 'sell', price=None)
        print("✅ API调用成功")
        print("\n完整响应（JSON格式）:")
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except Exception as e:
        print(f"❌ API调用失败: {e}")

# 测试账户余额（对比）
print("\n\n" + "=" * 80)
print("账户信息（对比）")
print("=" * 80)

try:
    balance_data = okx_client.get_account_balance()
    if balance_data and len(balance_data) > 0:
        print("\n完整账户响应:")
        print(json.dumps(balance_data[0], indent=2, ensure_ascii=False))
except Exception as e:
    print(f"获取账户信息失败: {e}")

print("\n" + "=" * 80)
print("调试完成！")
print("=" * 80)
print("\n请检查:")
print("1. API是否返回了数据？")
print("2. 返回的字段名是什么？")
print("3. 字段的值是什么类型？")
print("4. 是否因为模拟盘的限制？")
print("=" * 80)

