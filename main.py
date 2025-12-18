"""
OKX AI量化交易系统 - 主程序入口
"""
import os
import sys
import yaml
import argparse
from pathlib import Path

# 添加src目录到路径
sys.path.insert(0, os.path.dirname(__file__))

from src.okx_client import OKXClient
from src.deepseek_client import DeepSeekClient
from src.data_collector import DataCollector
from src.trading_bot import TradingBot
from src.utils import setup_logger


def load_config(config_path: str) -> dict:
    """
    加载配置文件
    
    Args:
        config_path: 配置文件路径
    
    Returns:
        配置字典
    """
    if not os.path.exists(config_path):
        print(f"错误: 配置文件不存在: {config_path}")
        print("请复制 config/config_example.yaml 为 config/config.yaml 并填入真实的API密钥")
        sys.exit(1)
    
    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    
    return config


def validate_config(config: dict) -> bool:
    """
    验证配置的有效性
    
    Args:
        config: 配置字典
    
    Returns:
        是否有效
    """
    # 检查必需的配置项
    if 'okx' not in config:
        print("错误: 配置文件缺少 'okx' 部分")
        return False
    
    okx_config = config['okx']
    required_okx_keys = ['api_key', 'secret_key', 'passphrase']
    for key in required_okx_keys:
        if key not in okx_config or not okx_config[key] or okx_config[key].startswith('your_'):
            print(f"错误: OKX {key} 未配置或使用了示例值，请在 config.yaml 中填入真实的API密钥")
            return False
    
    if 'deepseek' not in config:
        print("错误: 配置文件缺少 'deepseek' 部分")
        return False
    
    deepseek_config = config['deepseek']
    if 'api_key' not in deepseek_config or not deepseek_config['api_key'] or deepseek_config['api_key'].startswith('your_'):
        print("错误: DeepSeek api_key 未配置或使用了示例值，请在 config.yaml 中填入真实的API密钥")
        return False
    
    return True


def main():
    """主函数"""
    # 解析命令行参数
    parser = argparse.ArgumentParser(description='OKX AI量化交易系统')
    parser.add_argument('-c', '--config', default='config/config.yaml', 
                       help='配置文件路径 (默认: config/config.yaml)')
    parser.add_argument('--dry-run', action='store_true',
                       help='模拟运行，只收集数据和AI分析，不执行真实交易')
    parser.add_argument('--once', action='store_true',
                       help='只运行一个周期后退出')
    
    args = parser.parse_args()
    
    # 加载配置
    print("=" * 80)
    print("OKX AI量化交易系统")
    print("=" * 80)
    print(f"\n正在加载配置: {args.config}")
    
    config = load_config(args.config)
    
    # 验证配置
    if not validate_config(config):
        sys.exit(1)
    
    print("✓ 配置文件加载成功\n")
    
    # 设置日志
    log_config = config.get('logging', {})
    log_file = log_config.get('file', 'logs/trading.log')
    log_level = log_config.get('level', 'INFO')
    log_console = log_config.get('console', True)
    
    logger = setup_logger(log_file, log_level, log_console)
    logger.info("=" * 80)
    logger.info("OKX AI量化交易系统启动")
    logger.info("=" * 80)
    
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
    logger.info("✓ OKX客户端初始化完成")
    
    # 初始化DeepSeek客户端
    deepseek_config = config['deepseek']
    deepseek_client = DeepSeekClient(
        api_key=deepseek_config['api_key'],
        model=deepseek_config.get('model', 'deepseek-chat'),
        base_url=deepseek_config.get('base_url', 'https://api.deepseek.com'),
        logger=logger
    )
    logger.info("✓ DeepSeek客户端初始化完成")
    
    # 初始化数据收集器
    trading_config = config.get('trading', {})
    symbols = trading_config.get('symbols', ['BTC', 'ETH'])
    
    data_collector = DataCollector(
        okx_client=okx_client,
        symbols=symbols,
        logger=logger
    )
    logger.info("✓ 数据收集器初始化完成")
    
    # 初始化交易机器人
    trading_bot = TradingBot(
        okx_client=okx_client,
        deepseek_client=deepseek_client,
        data_collector=data_collector,
        config=config,
        logger=logger
    )
    logger.info("✓ 交易机器人初始化完成")
    
    # 特殊模式处理
    if args.dry_run:
        logger.info("\n【模拟运行模式】只收集数据和AI分析，不执行交易\n")
        # TODO: 实现dry-run模式
    
    if args.once:
        logger.info("\n【单次运行模式】执行一个周期后退出\n")
        trading_bot.run_cycle()
        logger.info("\n单次运行完成")
    else:
        # 启动交易机器人
        logger.info("\n所有组件初始化完成，开始运行交易机器人...\n")
        trading_bot.start()


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n收到停止信号，程序退出")
        sys.exit(0)
    except Exception as e:
        print(f"\n程序异常退出: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

