"""
工具函数模块
"""
import logging
import os
from datetime import datetime


def setup_logger(log_file, level='INFO', console=True):
    """
    配置日志系统
    
    Args:
        log_file: 日志文件路径
        level: 日志级别
        console: 是否输出到控制台
    
    Returns:
        logger对象
    """
    # 确保日志目录存在
    log_dir = os.path.dirname(log_file)
    if log_dir and not os.path.exists(log_dir):
        os.makedirs(log_dir)
    
    # 创建logger
    logger = logging.getLogger('OKXTradingBot')
    logger.setLevel(getattr(logging, level.upper()))
    
    # 清除已有的handlers
    logger.handlers = []
    
    # 创建文件handler
    file_handler = logging.FileHandler(log_file, encoding='utf-8')
    file_handler.setLevel(getattr(logging, level.upper()))
    
    # 创建格式化器
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    
    # 如果需要，添加控制台handler
    if console:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(getattr(logging, level.upper()))
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)
    
    return logger


def format_datetime(dt=None):
    """
    格式化日期时间为字符串
    
    Args:
        dt: datetime对象，如果为None则使用当前时间
    
    Returns:
        格式化的日期时间字符串
    """
    if dt is None:
        dt = datetime.now()
    return dt.strftime('%Y-%m-%d %H:%M:%S')


def safe_float(value, default=0.0):
    """
    安全地转换为浮点数
    
    Args:
        value: 要转换的值
        default: 转换失败时的默认值
    
    Returns:
        浮点数
    """
    try:
        return float(value)
    except (ValueError, TypeError):
        return default


def format_number(num, decimals=4):
    """
    格式化数字，保留指定小数位
    
    Args:
        num: 数字
        decimals: 小数位数
    
    Returns:
        格式化的字符串
    """
    try:
        return f"{float(num):.{decimals}f}"
    except (ValueError, TypeError):
        return "0.0000"

