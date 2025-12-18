"""
技术指标计算模块
实现常用的技术分析指标：EMA, MACD, RSI, ATR等
"""
from typing import List, Tuple


def calculate_ema(prices: List[float], period: int) -> List[float]:
    """
    计算指数移动平均线（EMA）
    
    Args:
        prices: 价格列表
        period: 周期
    
    Returns:
        EMA值列表
    """
    if len(prices) < period:
        return [prices[-1]] if prices else [0]
    
    ema_values = []
    multiplier = 2 / (period + 1)
    
    # 第一个EMA使用简单移动平均
    sma = sum(prices[:period]) / period
    ema_values.append(sma)
    
    # 后续EMA计算
    for i in range(period, len(prices)):
        ema = (prices[i] - ema_values[-1]) * multiplier + ema_values[-1]
        ema_values.append(ema)
    
    return ema_values


def calculate_rsi(prices: List[float], period: int = 14) -> float:
    """
    计算相对强弱指标（RSI）- 使用Wilder's Smoothing
    
    Args:
        prices: 价格列表
        period: 周期，默认14
    
    Returns:
        RSI值（0-100）
    """
    if len(prices) < period + 1:
        return 50.0
    
    # 计算价格变化
    deltas = [prices[i] - prices[i-1] for i in range(1, len(prices))]
    
    # 分离上涨和下跌
    gains = [d if d > 0 else 0 for d in deltas]
    losses = [-d if d < 0 else 0 for d in deltas]
    
    # 第一个平均值用简单平均（SMA）
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    
    # 后续使用Wilder's Smoothing（类似EMA）
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    
    if avg_loss == 0:
        return 100.0
    
    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    
    return rsi


def calculate_rsi_series(prices: List[float], period: int = 14) -> List[float]:
    """
    计算RSI序列 - 使用Wilder's Smoothing（优化版）
    
    Args:
        prices: 价格列表
        period: 周期
    
    Returns:
        RSI值列表
    """
    if len(prices) < period + 1:
        return [50.0] * len(prices)
    
    # 计算价格变化
    deltas = [prices[i] - prices[i-1] for i in range(1, len(prices))]
    
    # 分离上涨和下跌
    gains = [d if d > 0 else 0 for d in deltas]
    losses = [-d if d < 0 else 0 for d in deltas]
    
    # 第一个平均值用简单平均（SMA）
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    
    rsi_values = []
    
    # 计算第一个RSI
    if avg_loss == 0:
        rsi_values.append(100.0)
    else:
        rs = avg_gain / avg_loss
        rsi_values.append(100 - (100 / (1 + rs)))
    
    # 后续使用Wilder's Smoothing逐步计算
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        
        if avg_loss == 0:
            rsi_values.append(100.0)
        else:
            rs = avg_gain / avg_loss
            rsi_values.append(100 - (100 / (1 + rs)))
    
    return rsi_values


def calculate_macd(prices: List[float], fast: int = 12, slow: int = 26, signal: int = 9) -> Tuple[float, float, float]:
    """
    计算MACD指标
    
    Args:
        prices: 价格列表
        fast: 快线周期，默认12
        slow: 慢线周期，默认26
        signal: 信号线周期，默认9
    
    Returns:
        (MACD, Signal, Histogram)
    """
    if len(prices) < slow:
        return 0.0, 0.0, 0.0
    
    # 计算快慢EMA
    ema_fast = calculate_ema(prices, fast)
    ema_slow = calculate_ema(prices, slow)
    
    # MACD = 快线 - 慢线
    min_len = min(len(ema_fast), len(ema_slow))
    macd_line = [ema_fast[i] - ema_slow[i] for i in range(min_len)]
    
    if len(macd_line) < signal:
        return macd_line[-1] if macd_line else 0.0, 0.0, 0.0
    
    # 信号线 = MACD的EMA
    signal_line = calculate_ema(macd_line, signal)
    
    # 柱状图 = MACD - 信号线
    histogram = macd_line[-1] - signal_line[-1]
    
    return macd_line[-1], signal_line[-1], histogram


def calculate_macd_series(prices: List[float], fast: int = 12, slow: int = 26, signal: int = 9) -> List[float]:
    """
    计算MACD序列（返回MACD线、信号线、柱状图的最近10个值）
    
    Args:
        prices: 价格列表
        fast: 快线周期，默认12
        slow: 慢线周期，默认26
        signal: 信号线周期，默认9
    
    Returns:
        MACD值列表（只返回MACD线，保持向后兼容）
    """
    if len(prices) < slow:
        return [0.0] * min(10, len(prices))
    
    ema_fast_list = calculate_ema(prices, fast)
    ema_slow_list = calculate_ema(prices, slow)
    
    min_len = min(len(ema_fast_list), len(ema_slow_list))
    macd_values = [ema_fast_list[i] - ema_slow_list[i] for i in range(min_len)]
    
    return macd_values[-10:] if len(macd_values) > 10 else macd_values


def calculate_macd_full_series(prices: List[float], fast: int = 12, slow: int = 26, signal: int = 9) -> Tuple[List[float], List[float], List[float]]:
    """
    计算完整的MACD序列（包含信号线和柱状图）
    
    Args:
        prices: 价格列表
        fast: 快线周期，默认12
        slow: 慢线周期，默认26
        signal: 信号线周期，默认9
    
    Returns:
        (MACD线列表, 信号线列表, 柱状图列表)
    """
    if len(prices) < slow + signal:
        return [], [], []
    
    # 计算快慢EMA
    ema_fast_list = calculate_ema(prices, fast)
    ema_slow_list = calculate_ema(prices, slow)
    
    # MACD = 快线 - 慢线
    min_len = min(len(ema_fast_list), len(ema_slow_list))
    macd_line = [ema_fast_list[i] - ema_slow_list[i] for i in range(min_len)]
    
    if len(macd_line) < signal:
        return macd_line, macd_line, [0] * len(macd_line)
    
    # 信号线 = MACD的EMA
    signal_line = calculate_ema(macd_line, signal)
    
    # 柱状图 = MACD - 信号线
    histogram = []
    min_signal_len = min(len(macd_line), len(signal_line))
    for i in range(min_signal_len):
        macd_idx = len(macd_line) - min_signal_len + i
        hist = macd_line[macd_idx] - signal_line[i]
        histogram.append(hist)
    
    return macd_line[-min_signal_len:], signal_line, histogram


def calculate_atr(highs: List[float], lows: List[float], closes: List[float], period: int = 14) -> float:
    """
    计算平均真实波幅（ATR）- 使用Wilder's Smoothing
    
    Args:
        highs: 最高价列表
        lows: 最低价列表
        closes: 收盘价列表
        period: 周期
    
    Returns:
        ATR值
    """
    if len(highs) < period + 1 or len(lows) < period + 1 or len(closes) < period + 1:
        return 0.0
    
    # 计算所有真实波幅
    true_ranges = []
    for i in range(1, len(closes)):
        high_low = highs[i] - lows[i]
        high_close = abs(highs[i] - closes[i-1])
        low_close = abs(lows[i] - closes[i-1])
        true_range = max(high_low, high_close, low_close)
        true_ranges.append(true_range)
    
    if len(true_ranges) < period:
        return sum(true_ranges) / len(true_ranges) if true_ranges else 0.0
    
    # 第一个ATR使用简单平均（SMA）
    atr = sum(true_ranges[:period]) / period
    
    # 后续使用Wilder's Smoothing（平滑处理）
    for i in range(period, len(true_ranges)):
        atr = (atr * (period - 1) + true_ranges[i]) / period
    
    return atr


def calculate_volume_avg(volumes: List[float], period: int = 20) -> float:
    """
    计算平均成交量
    
    Args:
        volumes: 成交量列表
        period: 周期
    
    Returns:
        平均成交量
    """
    if len(volumes) < period:
        return sum(volumes) / len(volumes) if volumes else 0.0
    
    return sum(volumes[-period:]) / period


def calculate_bollinger_bands(prices: List[float], period: int = 20, std_dev: float = 2.0) -> Tuple[float, float, float]:
    """
    计算布林带（Bollinger Bands）
    
    Args:
        prices: 价格列表
        period: 周期，默认20
        std_dev: 标准差倍数，默认2
    
    Returns:
        (上轨, 中轨, 下轨)
    """
    if len(prices) < period:
        last_price = prices[-1] if prices else 0
        return last_price, last_price, last_price
    
    # 计算中轨（SMA）
    recent_prices = prices[-period:]
    middle = sum(recent_prices) / period
    
    # 计算标准差
    variance = sum((p - middle) ** 2 for p in recent_prices) / period
    std = variance ** 0.5
    
    # 计算上轨和下轨
    upper = middle + (std_dev * std)
    lower = middle - (std_dev * std)
    
    return upper, middle, lower


def calculate_bollinger_bands_series(prices: List[float], period: int = 20, std_dev: float = 2.0) -> Tuple[List[float], List[float], List[float]]:
    """
    计算布林带序列
    
    Args:
        prices: 价格列表
        period: 周期
        std_dev: 标准差倍数
    
    Returns:
        (上轨列表, 中轨列表, 下轨列表)
    """
    if len(prices) < period:
        return [], [], []
    
    upper_band = []
    middle_band = []
    lower_band = []
    
    for i in range(period - 1, len(prices)):
        window_prices = prices[i - period + 1:i + 1]
        middle = sum(window_prices) / period
        variance = sum((p - middle) ** 2 for p in window_prices) / period
        std = variance ** 0.5
        
        upper_band.append(middle + (std_dev * std))
        middle_band.append(middle)
        lower_band.append(middle - (std_dev * std))
    
    return upper_band, middle_band, lower_band


def calculate_sar(highs: List[float], lows: List[float], acceleration: float = 0.02, maximum: float = 0.2) -> List[float]:
    """
    计算抛物线SAR（Parabolic SAR）
    
    Args:
        highs: 最高价列表
        lows: 最低价列表
        acceleration: 加速因子，默认0.02
        maximum: 最大加速因子，默认0.2
    
    Returns:
        SAR值列表
    """
    if len(highs) < 5 or len(lows) < 5:
        return [lows[0] if lows else 0] * len(highs)
    
    sar_values = []
    
    # 初始化
    trend = 1  # 1 = 上涨, -1 = 下跌
    sar = lows[0]
    ep = highs[0]  # 极值点
    af = acceleration
    
    for i in range(len(highs)):
        sar_values.append(sar)
        
        if i == 0:
            continue
        
        # 计算新的SAR
        sar = sar + af * (ep - sar)
        
        # 检查趋势反转
        if trend == 1:  # 上涨趋势
            if lows[i] < sar:
                # 趋势反转为下跌
                trend = -1
                sar = ep
                ep = lows[i]
                af = acceleration
            else:
                # 继续上涨
                if highs[i] > ep:
                    ep = highs[i]
                    af = min(af + acceleration, maximum)
        else:  # 下跌趋势
            if highs[i] > sar:
                # 趋势反转为上涨
                trend = 1
                sar = ep
                ep = highs[i]
                af = acceleration
            else:
                # 继续下跌
                if lows[i] < ep:
                    ep = lows[i]
                    af = min(af + acceleration, maximum)
    
    return sar_values


def calculate_stochastic(highs: List[float], lows: List[float], closes: List[float], period: int = 14, smooth_k: int = 3, smooth_d: int = 3) -> Tuple[float, float]:
    """
    计算随机指标（KDJ/Stochastic）- 完整版本
    
    Args:
        highs: 最高价列表
        lows: 最低价列表
        closes: 收盘价列表
        period: 周期，默认14
        smooth_k: K值平滑周期，默认3
        smooth_d: D值平滑周期，默认3
    
    Returns:
        (K值, D值)
    """
    if len(closes) < period + smooth_k + smooth_d:
        return 50.0, 50.0
    
    # 计算原始K值序列（RSV - Raw Stochastic Value）
    rsv_values = []
    for i in range(period - 1, len(closes)):
        window_highs = highs[i - period + 1:i + 1]
        window_lows = lows[i - period + 1:i + 1]
        window_close = closes[i]
        
        highest = max(window_highs)
        lowest = min(window_lows)
        
        if highest == lowest:
            rsv = 50.0
        else:
            rsv = ((window_close - lowest) / (highest - lowest)) * 100
        
        rsv_values.append(rsv)
    
    # 计算K值（RSV的smooth_k日移动平均）
    k_values = []
    for i in range(smooth_k - 1, len(rsv_values)):
        k = sum(rsv_values[i - smooth_k + 1:i + 1]) / smooth_k
        k_values.append(k)
    
    if not k_values:
        return 50.0, 50.0
    
    # 计算D值（K值的smooth_d日移动平均）
    if len(k_values) < smooth_d:
        d = sum(k_values) / len(k_values)
    else:
        d = sum(k_values[-smooth_d:]) / smooth_d
    
    k = k_values[-1]
    
    return k, d


def calculate_stochastic_series(highs: List[float], lows: List[float], closes: List[float], period: int = 14, smooth_k: int = 3, smooth_d: int = 3) -> Tuple[List[float], List[float], List[float]]:
    """
    计算KDJ指标序列（包含J值）
    
    Args:
        highs: 最高价列表
        lows: 最低价列表
        closes: 收盘价列表
        period: 周期，默认14
        smooth_k: K值平滑周期，默认3
        smooth_d: D值平滑周期，默认3
    
    Returns:
        (K值列表, D值列表, J值列表)
    """
    if len(closes) < period + smooth_k + smooth_d:
        return [], [], []
    
    # 计算原始K值序列（RSV）
    rsv_values = []
    for i in range(period - 1, len(closes)):
        window_highs = highs[i - period + 1:i + 1]
        window_lows = lows[i - period + 1:i + 1]
        window_close = closes[i]
        
        highest = max(window_highs)
        lowest = min(window_lows)
        
        if highest == lowest:
            rsv = 50.0
        else:
            rsv = ((window_close - lowest) / (highest - lowest)) * 100
        
        rsv_values.append(rsv)
    
    # 计算K值（RSV的smooth_k日移动平均）
    k_values = []
    for i in range(smooth_k - 1, len(rsv_values)):
        k = sum(rsv_values[i - smooth_k + 1:i + 1]) / smooth_k
        k_values.append(k)
    
    if not k_values:
        return [], [], []
    
    # 计算D值（K值的smooth_d日移动平均）
    d_values = []
    for i in range(smooth_d - 1, len(k_values)):
        d = sum(k_values[i - smooth_d + 1:i + 1]) / smooth_d
        d_values.append(d)
    
    if not d_values:
        return k_values, k_values, k_values
    
    # 计算J值 = 3K - 2D
    j_values = []
    min_len = min(len(k_values), len(d_values))
    for i in range(min_len):
        k_idx = len(k_values) - min_len + i
        j = 3 * k_values[k_idx] - 2 * d_values[i]
        j_values.append(j)
    
    return k_values[-min_len:], d_values, j_values