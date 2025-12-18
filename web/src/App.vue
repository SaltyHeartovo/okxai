<script setup lang="ts">
import { ref, onMounted, onUnmounted, nextTick } from 'vue'
import * as echarts from 'echarts'

// 账户余额数据
interface AccountBalance {
  total_equity: number
  available_balance: number
  margin_used: number
  margin_ratio: number
  unrealized_pnl: number
  timestamp: string
}

// 历史数据项
interface BalanceHistoryItem {
  timestamp: string
  total_equity: number
}

// 市场数据项
interface MarketData {
  symbol: string
  price: number
  change_24h: number
  high_24h: number
  low_24h: number
  volume_24h: number
}

// 持仓信息项
interface PositionInfo {
  symbol: string
  side: string
  quantity: number        // 真实币数量
  contracts: number       // 合约张数
  entry_price: number
  current_price: number
  unrealized_pnl: number
  unrealized_pnl_ratio: number
  leverage: number
}

// AI决策记录项
interface AIDecisionRecord {
  timestamp: string
  analysis: string
  actions_count: number
  actions_summary: string
  confidence?: number  // 决策置信度
  actions: Array<{
    action: string
    symbol?: string
    size?: number
    leverage?: number
    reason?: string
  }>
}

// 历史持仓信息项
interface HistoricalPositionInfo {
  symbol: string
  side: string
  quantity: number
  contracts: number
  entry_price: number
  close_price: number
  pnl: number
  pnl_ratio: number
  leverage: number
  open_time: string
  close_time: string
  close_type: string
}

// 持仓页签类型
type PositionTab = 'current' | 'history'

const balance = ref<AccountBalance>({
  total_equity: 0,
  available_balance: 0,
  margin_used: 0,
  margin_ratio: 0,
  unrealized_pnl: 0,
  timestamp: ''
})

const historyData = ref<BalanceHistoryItem[]>([])
const marketData = ref<MarketData[]>([])
const positions = ref<PositionInfo[]>([])
const historicalPositions = ref<HistoricalPositionInfo[]>([])
const activePositionTab = ref<PositionTab>('current')
const aiDecisions = ref<AIDecisionRecord[]>([])
const expandedDecisions = ref<Set<number>>(new Set())
const loading = ref(true)
const error = ref('')
let intervalId: number | null = null
let chartInstance: echarts.ECharts | null = null

// 切换决策展开/收起
const toggleDecision = (index: number) => {
  if (expandedDecisions.value.has(index)) {
    expandedDecisions.value.delete(index)
  } else {
    expandedDecisions.value.add(index)
  }
  // 触发响应式更新
  expandedDecisions.value = new Set(expandedDecisions.value)
}

// 检查是否展开
const isExpanded = (index: number) => {
  return expandedDecisions.value.has(index)
}

// 获取操作类型文本
const getActionTypeText = (actionType: string) => {
  const typeMap: Record<string, string> = {
    'open_long': '开多',
    'open_short': '开空',
    'close_position': '平仓',
    'adjust_leverage': '调整杠杆',
    'hold': '观望'
  }
  return typeMap[actionType] || actionType
}

// 获取操作类型样式类名
const getActionTypeClass = (actionType: string) => {
  if (actionType === 'open_long') return 'action-long'
  if (actionType === 'open_short') return 'action-short'
  if (actionType === 'close_position') return 'action-close'
  return 'action-other'
}

// 获取置信度样式类名
const getConfidenceClass = (confidence: number) => {
  if (confidence >= 0.8) return 'confidence-high'
  if (confidence >= 0.6) return 'confidence-medium'
  return 'confidence-low'
}

// API基础地址 - 自动检测环境
// 开发环境使用localhost，生产环境使用公网IP
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 
  (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1' 
    ? 'http://localhost:8000' 
    : `http://${window.location.hostname}:8000`)

// 获取账户余额
const fetchBalance = async () => {
  try {
    console.log('正在请求:', `${API_BASE_URL}/api/account/balance`)
    const response = await fetch(`${API_BASE_URL}/api/account/balance`)
    console.log('响应状态:', response.status, response.statusText)
    console.log('响应头:', response.headers)
    
    if (!response.ok) {
      const errorText = await response.text()
      console.error('响应错误内容:', errorText)
      throw new Error(`获取数据失败: ${response.status}`)
    }
    
    const data = await response.json()
    console.log('账户数据:', data)
    balance.value = data
    loading.value = false
    error.value = ''
  } catch (err) {
    console.error('获取账户余额失败:', err)
    error.value = '无法连接到服务器'
    loading.value = false
  }
}

// 获取历史数据
const fetchHistory = async () => {
  try {
    const response = await fetch(`${API_BASE_URL}/api/account/balance/history`)
    if (response.ok) {
      historyData.value = await response.json()
      await nextTick()
      initChart()
    }
  } catch (err) {
    console.error('获取历史数据失败:', err)
  }
}

// 获取持仓信息
const fetchPositions = async () => {
  try {
    const response = await fetch(`${API_BASE_URL}/api/positions`)
    if (response.ok) {
      positions.value = await response.json()
      console.log('持仓数据获取成功:', positions.value.length, '个持仓')
    }
  } catch (err) {
    console.error('获取持仓信息失败:', err)
  }
}

// 获取历史持仓信息
const fetchHistoricalPositions = async () => {
  try {
    const response = await fetch(`${API_BASE_URL}/api/positions/history`)
    if (response.ok) {
      historicalPositions.value = await response.json()
      console.log('历史持仓数据获取成功:', historicalPositions.value.length, '条记录')
    }
  } catch (err) {
    console.error('获取历史持仓失败:', err)
  }
}

// 切换持仓页签
const switchPositionTab = (tab: PositionTab) => {
  activePositionTab.value = tab
  if (tab === 'history' && historicalPositions.value.length === 0) {
    fetchHistoricalPositions()
  }
}

// 获取AI决策历史
const fetchAIDecisions = async () => {
  try {
    const response = await fetch(`${API_BASE_URL}/api/ai/decisions/history`)
    if (response.ok) {
      aiDecisions.value = await response.json()
      console.log('AI决策历史获取成功:', aiDecisions.value.length, '条记录')
    }
  } catch (err) {
    console.error('获取AI决策历史失败:', err)
  }
}

// 获取市场数据 - 通过后端API代理（避免CORS问题）
const fetchMarketData = async () => {
  try {
    const response = await fetch(`${API_BASE_URL}/api/market/data`)
    
    if (response.ok) {
      const data = await response.json()
      marketData.value = data
      console.log('市场数据获取成功:', data.length, '个币种')
    } else {
      console.error('获取市场数据失败，状态码:', response.status)
    }
  } catch (err) {
    console.error('获取市场数据失败:', err)
  }
}

// 初始化图表
const initChart = () => {
  const chartDom = document.getElementById('balance-chart')
  if (!chartDom) return
  
  if (chartInstance) {
    chartInstance.dispose()
  }
  
  chartInstance = echarts.init(chartDom)
  
  // 苹果风格配置
  const option = {
    grid: {
      left: '3%',
      right: '3%',
      top: '10%',
      bottom: '10%',
      containLabel: true
    },
    xAxis: {
      type: 'time',
      axisLine: { lineStyle: { color: '#e5e5e5', width: 1 } },
      axisLabel: { 
        color: '#86868b', 
        fontSize: 11,
        fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif'
      },
      splitLine: { show: false },
      axisTick: { show: false }
    },
    yAxis: {
      type: 'value',
      axisLine: { show: false },
      axisLabel: { 
        color: '#86868b', 
        fontSize: 11,
        fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif',
        formatter: (value: number) => {
          return value.toLocaleString('en-US', { maximumFractionDigits: 0 })
        }
      },
      splitLine: { 
        lineStyle: { 
          color: '#f5f5f7', 
          type: 'solid',
          width: 1
        } 
      },
      axisTick: { show: false }
    },
    series: [{
      type: 'line',
      data: historyData.value.map(item => [item.timestamp, item.total_equity]),
      smooth: true,
      lineStyle: { 
        color: '#007aff', 
        width: 2.5
      },
      areaStyle: {
        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: 'rgba(0, 122, 255, 0.15)' },
          { offset: 1, color: 'rgba(0, 122, 255, 0.01)' }
        ])
      },
      symbol: 'circle',
      symbolSize: 6,
      itemStyle: { 
        color: '#007aff',
        borderWidth: 2,
        borderColor: '#ffffff'
      },
      emphasis: {
        scale: true,
        itemStyle: {
          shadowBlur: 10,
          shadowColor: 'rgba(0, 122, 255, 0.5)'
        }
      }
    }],
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255, 255, 255, 0.98)',
      borderColor: '#e5e5e5',
      borderWidth: 1,
      textStyle: { 
        color: '#1d1d1f', 
        fontSize: 12,
        fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif'
      },
      padding: [8, 12],
      formatter: (params: any) => {
        const param = params[0]
        const date = new Date(param.value[0])
        const dateStr = date.toLocaleString('zh-CN', {
          month: '2-digit',
          day: '2-digit',
          hour: '2-digit',
          minute: '2-digit'
        })
        const value = param.value[1].toLocaleString('zh-CN', {
          minimumFractionDigits: 2,
          maximumFractionDigits: 2
        })
        return `${dateStr}<br/>账户权益: ${value} USDT`
      }
    }
  }
  
  chartInstance.setOption(option)
  
  // 响应窗口大小变化
  window.addEventListener('resize', () => {
    chartInstance?.resize()
  })
}

// 格式化金额
const formatMoney = (value: number) => {
  return new Intl.NumberFormat('zh-CN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  }).format(value)
}

// 格式化百分比
const formatPercent = (value: number) => {
  return (value * 100).toFixed(2)
}

// 格式化价格（根据币种自动调整小数位）
const formatPrice = (value: number) => {
  if (value >= 1000) {
    return new Intl.NumberFormat('zh-CN', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    }).format(value)
  } else if (value >= 1) {
    return new Intl.NumberFormat('zh-CN', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 4
    }).format(value)
  } else {
    return new Intl.NumberFormat('zh-CN', {
      minimumFractionDigits: 4,
      maximumFractionDigits: 6
    }).format(value)
  }
}

// 格式化数量（根据大小自动调整小数位）
const formatQuantity = (value: number) => {
  if (value >= 1000) {
    // 大数量（如DOGE）：保留0-2位小数
    return new Intl.NumberFormat('zh-CN', {
      minimumFractionDigits: 0,
      maximumFractionDigits: 2
    }).format(value)
  } else if (value >= 1) {
    // 中等数量（如SOL, ETH）：保留2-4位小数
    return new Intl.NumberFormat('zh-CN', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 4
    }).format(value)
  } else {
    // 小数量（如BTC）：保留4-6位小数
    return new Intl.NumberFormat('zh-CN', {
      minimumFractionDigits: 4,
      maximumFractionDigits: 6
    }).format(value)
  }
}

// 组件挂载时
onMounted(() => {
  fetchBalance()
  fetchHistory()
  fetchMarketData()
  fetchPositions()
  fetchHistoricalPositions()
  fetchAIDecisions()
  // 每5秒刷新一次
  intervalId = setInterval(() => {
    fetchBalance()
    fetchHistory()
    fetchMarketData()
    fetchPositions()
    fetchAIDecisions()
    if (activePositionTab.value === 'history') {
      fetchHistoricalPositions()
    }
  }, 5000) as unknown as number
})

// 组件卸载时清除定时器和图表
onUnmounted(() => {
  if (intervalId !== null) {
    clearInterval(intervalId)
  }
  if (chartInstance) {
    chartInstance.dispose()
  }
  window.removeEventListener('resize', () => {
    chartInstance?.resize()
  })
})
</script>

<template>
  <div class="app-container">
    <!-- 顶部账户余额卡片 -->
    <div class="balance-card-wrapper">
      <div class="balance-card">
        <!-- 加载状态 -->
        <div v-if="loading" class="loading-state">
          <div class="spinner"></div>
          <p>正在加载账户数据...</p>
        </div>

        <!-- 错误状态 -->
        <div v-else-if="error" class="error-state">
          <div class="error-icon">⚠️</div>
          <p>{{ error }}</p>
          <button @click="fetchBalance" class="retry-btn">重试</button>
        </div>

        <!-- 余额展示 - 横条样式 -->
        <div v-else class="balance-content-horizontal">
          <div class="balance-item">
            <div class="label">总权益</div>
            <div class="value">{{ formatMoney(balance.total_equity) }} <span class="currency">USDT</span></div>
          </div>

          <div class="divider"></div>

          <div class="balance-item">
            <div class="label">可用余额</div>
            <div class="value">{{ formatMoney(balance.available_balance) }} <span class="currency">USDT</span></div>
          </div>

          <div class="divider"></div>

          <div class="balance-item">
            <div class="label">已用保证金</div>
            <div class="value">{{ formatMoney(balance.margin_used) }} <span class="currency">USDT</span></div>
          </div>

          <div class="divider"></div>

          <div class="balance-item">
            <div class="label">未实现盈亏</div>
            <div class="value" :class="balance.unrealized_pnl >= 0 ? 'profit' : 'loss'">
              {{ balance.unrealized_pnl >= 0 ? '+' : '' }}{{ formatMoney(balance.unrealized_pnl) }} <span class="currency">USDT</span>
            </div>
          </div>

          <div class="divider"></div>

          <div class="balance-item">
            <div class="label">保证金率</div>
            <div class="value">{{ formatPercent(balance.margin_ratio) }}%</div>
          </div>
        </div>
      </div>
    </div>

    <!-- 币种价格横条 -->
    <div class="price-card-wrapper">
      <div class="price-card">
        <div v-if="marketData.length === 0" class="loading-state">
          <div class="spinner"></div>
          <p>正在加载市场数据...</p>
        </div>
        <div v-else class="price-content-horizontal">
          <div v-for="coin in marketData" :key="coin.symbol" class="price-item">
            <div class="coin-symbol">{{ coin.symbol }}</div>
            <div class="coin-price">{{ formatPrice(coin.price) }} <span class="currency">USDT</span></div>
          </div>
        </div>
      </div>
    </div>

    <!-- 曲线图和AI决策并排显示 -->
    <div class="chart-and-decisions-wrapper">
      <!-- 左侧：余额变化曲线图 -->
      <div class="chart-card-wrapper">
        <div class="chart-card">
          <div class="chart-header">
            <h3 class="chart-title">账户权益变化</h3>
            <span class="chart-period">最近7天</span>
          </div>
          <div id="balance-chart" class="chart-container"></div>
        </div>
      </div>

      <!-- 右侧：AI决策历史 -->
      <div class="decisions-card-wrapper">
        <div class="decisions-card">
          <div class="decisions-header">
            <h3 class="decisions-title">AI决策记录</h3>
            <span class="decisions-count">{{ aiDecisions.length }} 条</span>
          </div>
          
          <!-- 无记录提示 -->
          <div v-if="aiDecisions.length === 0" class="no-decisions">
            <div class="no-decisions-icon">🤖</div>
            <p>暂无AI决策记录</p>
          </div>

          <!-- 决策列表 -->
          <div v-else class="decisions-list">
            <div v-for="(decision, index) in aiDecisions.slice().reverse()" :key="index" class="decision-item">
              <div class="decision-time">
                {{ new Date(decision.timestamp).toLocaleString('zh-CN', { 
                  month: '2-digit', 
                  day: '2-digit', 
                  hour: '2-digit', 
                  minute: '2-digit' 
                }) }}
              </div>
              <div class="decision-summary">
                <span class="decision-badge">{{ decision.actions_count }}项操作</span>
                <span v-if="decision.confidence !== undefined" 
                      class="confidence-badge" 
                      :class="getConfidenceClass(decision.confidence)">
                  置信度 {{ (decision.confidence * 100).toFixed(0) }}%
                </span>
                <span class="decision-actions">{{ decision.actions_summary }}</span>
              </div>
              
              <!-- 操作详情列表 -->
              <div v-if="decision.actions && decision.actions.length > 0" class="actions-details">
                <div v-for="(action, actionIndex) in decision.actions" :key="actionIndex" class="action-item">
                  <div class="action-header">
                    <span class="action-type" :class="getActionTypeClass(action.action)">
                      {{ getActionTypeText(action.action) }}
                    </span>
                    <span v-if="action.symbol" class="action-symbol">{{ action.symbol }}</span>
                  </div>
                  <div class="action-params">
                    <span v-if="action.size" class="action-param">数量: {{ action.size }}</span>
                    <span v-if="action.leverage" class="action-param">杠杆: {{ action.leverage }}x</span>
                  </div>
                  <div v-if="action.reason" class="action-reason">{{ action.reason }}</div>
                </div>
              </div>
              
              <div class="decision-analysis" :class="{ 'expanded': isExpanded(index) }">
                {{ decision.analysis }}
              </div>
              <button 
                v-if="decision.analysis.length > 100" 
                @click="toggleDecision(index)" 
                class="expand-btn"
              >
                {{ isExpanded(index) ? '收起' : '展开' }}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 持仓列表 - 带页签切换 -->
    <div class="positions-card-wrapper">
      <div class="positions-card">
        <div class="positions-header">
          <div class="positions-tabs">
            <button 
              :class="['tab-btn', { active: activePositionTab === 'current' }]"
              @click="switchPositionTab('current')"
            >
              当前持仓
            </button>
            <button 
              :class="['tab-btn', { active: activePositionTab === 'history' }]"
              @click="switchPositionTab('history')"
            >
              历史持仓
            </button>
          </div>
          <span class="positions-count">
            {{ activePositionTab === 'current' ? positions.length : historicalPositions.length }} 条
          </span>
        </div>
        
        <!-- 当前持仓内容 -->
        <div v-show="activePositionTab === 'current'">
          <div v-if="positions.length === 0" class="no-positions">
            <div class="no-positions-icon">📊</div>
            <p>暂无持仓</p>
          </div>

          <div v-else class="positions-list">
            <div v-for="position in positions" :key="position.symbol" class="position-item">
              <div class="position-header-row">
                <div class="position-symbol-side">
                  <span class="position-symbol">{{ position.symbol }}-USDT</span>
                  <span class="position-side" :class="position.side === 'long' ? 'side-long' : 'side-short'">
                    {{ position.side === 'long' ? '做多' : '做空' }}
                  </span>
                  <span class="position-leverage">{{ position.leverage }}x</span>
                </div>
                <div class="position-pnl" :class="position.unrealized_pnl >= 0 ? 'pnl-profit' : 'pnl-loss'">
                  <div class="pnl-amount">{{ position.unrealized_pnl >= 0 ? '+' : '' }}{{ formatMoney(position.unrealized_pnl) }} USDT</div>
                  <div class="pnl-ratio">{{ position.unrealized_pnl >= 0 ? '+' : '' }}{{ (position.unrealized_pnl_ratio * 100).toFixed(2) }}%</div>
                </div>
              </div>
              
              <div class="position-details">
                <div class="position-detail-item">
                  <span class="detail-label">持仓量</span>
                  <span class="detail-value">
                    {{ formatQuantity(position.quantity) }} {{ position.symbol }}
                    <span class="detail-contracts">({{ position.contracts?.toFixed(2) || '0' }}张)</span>
                  </span>
                </div>
                <div class="position-detail-item">
                  <span class="detail-label">入场价</span>
                  <span class="detail-value">{{ formatPrice(position.entry_price) }}</span>
                </div>
                <div class="position-detail-item">
                  <span class="detail-label">当前价</span>
                  <span class="detail-value">{{ formatPrice(position.current_price) }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- 历史持仓内容 -->
        <div v-show="activePositionTab === 'history'">
          <div v-if="historicalPositions.length === 0" class="no-positions">
            <div class="no-positions-icon">📜</div>
            <p>暂无历史持仓记录</p>
          </div>

          <div v-else class="positions-list">
            <div v-for="position in historicalPositions" :key="`${position.symbol}-${position.close_time}`" class="position-item">
              <div class="position-header-row">
                <div class="position-symbol-side">
                  <span class="position-symbol">{{ position.symbol }}-USDT</span>
                  <span class="position-side" :class="position.side === 'long' ? 'side-long' : 'side-short'">
                    {{ position.side === 'long' ? '做多' : '做空' }}
                  </span>
                  <span class="position-leverage">{{ position.leverage }}x</span>
                </div>
                <div class="position-pnl" :class="position.pnl >= 0 ? 'pnl-profit' : 'pnl-loss'">
                  <div class="pnl-amount">{{ position.pnl >= 0 ? '+' : '' }}{{ formatMoney(position.pnl) }} USDT</div>
                  <div class="pnl-ratio">{{ position.pnl >= 0 ? '+' : '' }}{{ (position.pnl_ratio * 100).toFixed(2) }}%</div>
                </div>
              </div>
              
              <div class="position-details">
                <div class="position-detail-item">
                  <span class="detail-label">持仓量</span>
                  <span class="detail-value">
                    {{ formatQuantity(position.quantity) }} {{ position.symbol }}
                    <span class="detail-contracts">({{ position.contracts?.toFixed(2) || '0' }}张)</span>
                  </span>
                </div>
                <div class="position-detail-item">
                  <span class="detail-label">开仓价</span>
                  <span class="detail-value">{{ formatPrice(position.entry_price) }}</span>
                </div>
                <div class="position-detail-item">
                  <span class="detail-label">平仓价</span>
                  <span class="detail-value">{{ formatPrice(position.close_price) }}</span>
                </div>
              </div>
              
              <div class="position-time-info">
                <span class="time-label">开仓时间: {{ new Date(parseInt(position.open_time)).toLocaleString('zh-CN') }}</span>
                <span class="time-separator">→</span>
                <span class="time-label">平仓时间: {{ new Date(parseInt(position.close_time)).toLocaleString('zh-CN') }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 苹果风格 - 横条样式 */
.app-container {
  min-height: 100vh;
  background: #ffffff;
  padding: 1.5rem 2rem;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "Helvetica Neue", sans-serif;
}

.balance-card-wrapper {
  width: 100%;
  max-width: 100%;
  margin: 0;
}

/* 卡片主体 - 横条样式 */
.balance-card {
  background: #ffffff;
  border: 1px solid rgba(0, 0, 0, 0.08);
  border-radius: 12px;
  padding: 0;
  box-shadow: 
    0 1px 4px rgba(0, 0, 0, 0.04),
    0 1px 2px rgba(0, 0, 0, 0.06);
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
  overflow: hidden;
  animation: fadeIn 0.4s ease-out;
}

.balance-card:hover {
  box-shadow: 
    0 2px 8px rgba(0, 0, 0, 0.08),
    0 1px 3px rgba(0, 0, 0, 0.08);
}

@keyframes fadeIn {
  from {
    opacity: 0;
    transform: translateY(-10px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

/* 横条内容区域 */
.balance-content-horizontal {
  display: flex;
  align-items: center;
  padding: 16px 24px;
  gap: 0;
}

.balance-item {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 0 20px;
}

.balance-item:first-child {
  padding-left: 0;
}

.balance-item:last-child {
  padding-right: 0;
}

.divider {
  width: 1px;
  height: 40px;
  background: rgba(0, 0, 0, 0.06);
  flex-shrink: 0;
}

.label {
  font-size: 11px;
  font-weight: 400;
  color: #86868b;
  text-transform: none;
  letter-spacing: -0.01em;
  white-space: nowrap;
}

.value {
  font-size: 18px;
  font-weight: 600;
  color: #1d1d1f;
  letter-spacing: -0.02em;
  white-space: nowrap;
}

.value.profit {
  color: #34c759;
}

.value.loss {
  color: #ff3b30;
}

.currency {
  font-size: 0.7em;
  font-weight: 400;
  color: #86868b;
  margin-left: 2px;
}

/* 加载状态 */
.loading-state {
  text-align: center;
  padding: 60px 28px;
  color: #86868b;
}

.spinner {
  width: 40px;
  height: 40px;
  margin: 0 auto 16px;
  border: 2px solid #e5e5e5;
  border-top-color: #1d1d1f;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.loading-state p {
  font-size: 14px;
  font-weight: 400;
}

/* 错误状态 */
.error-state {
  text-align: center;
  padding: 60px 28px;
  color: #ff3b30;
}

.error-icon {
  font-size: 48px;
  margin-bottom: 12px;
}

.error-state p {
  font-size: 14px;
  color: #86868b;
  margin-bottom: 20px;
}

.retry-btn {
  margin-top: 0;
  padding: 10px 24px;
  background: #007aff;
  color: white;
  border: none;
  border-radius: 12px;
  font-size: 15px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s ease;
  letter-spacing: -0.01em;
}

.retry-btn:hover {
  background: #0051d5;
  transform: scale(1.02);
}

.retry-btn:active {
  transform: scale(0.98);
}

/* 响应式设计 */
@media (max-width: 1024px) {
  .balance-content-horizontal {
    padding: 14px 20px;
  }

  .balance-item {
    padding: 0 16px;
  }

  .value {
    font-size: 16px;
  }

  .label {
    font-size: 10px;
  }
}

@media (max-width: 768px) {
  .app-container {
    padding: 1rem;
  }

  .balance-content-horizontal {
    flex-wrap: wrap;
    padding: 12px 16px;
    gap: 12px;
  }

  .balance-item {
    flex: 0 0 calc(50% - 6px);
    padding: 12px;
    background: #fafafa;
    border-radius: 8px;
    border: 1px solid rgba(0, 0, 0, 0.04);
  }

  .balance-item:first-child {
    padding: 12px;
  }

  .balance-item:last-child {
    padding: 12px;
  }

  .divider {
    display: none;
  }

  .value {
    font-size: 15px;
  }

  .label {
    font-size: 10px;
  }
}

/* 币种价格横条样式 */
.price-card-wrapper {
  width: 100%;
  max-width: 100%;
  margin-top: 1.5rem;
}

.price-card {
  background: #ffffff;
  border: 1px solid rgba(0, 0, 0, 0.08);
  border-radius: 12px;
  padding: 0;
  box-shadow: 
    0 1px 4px rgba(0, 0, 0, 0.04),
    0 1px 2px rgba(0, 0, 0, 0.06);
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
  overflow: hidden;
}

.price-card:hover {
  box-shadow: 
    0 2px 8px rgba(0, 0, 0, 0.08),
    0 1px 3px rgba(0, 0, 0, 0.08);
}

.price-content-horizontal {
  display: flex;
  align-items: center;
  padding: 14px 24px;
  gap: 0;
  flex-wrap: wrap;
}

.price-item {
  flex: 1;
  min-width: 100px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 0 16px;
  border-right: 1px solid rgba(0, 0, 0, 0.06);
}

.price-item:first-child {
  padding-left: 0;
}

.price-item:last-child {
  padding-right: 0;
  border-right: none;
}

.coin-symbol {
  font-size: 11px;
  font-weight: 500;
  color: #86868b;
  letter-spacing: -0.01em;
  text-transform: none;
}

.coin-price {
  font-size: 18px;
  font-weight: 600;
  color: #1d1d1f;
  letter-spacing: -0.02em;
  white-space: nowrap;
}

.coin-price .currency {
  font-size: 0.7em;
  font-weight: 400;
  color: #86868b;
  margin-left: 2px;
}

@media (max-width: 1200px) {
  .price-item {
    flex: 0 0 calc(25% - 12px);
    border-right: none;
    border-bottom: 1px solid rgba(0, 0, 0, 0.06);
  }

  .price-item:nth-child(4n) {
    border-right: none;
  }

  .price-item:nth-last-child(-n+4) {
    border-bottom: none;
  }
}

@media (max-width: 768px) {
  .price-content-horizontal {
    padding: 12px 16px;
    gap: 0;
  }

  .price-item {
    flex: 0 0 calc(50% - 8px);
    padding: 10px 12px;
    border-right: none;
    border-bottom: 1px solid rgba(0, 0, 0, 0.06);
  }

  .price-item:first-child {
    padding: 10px 12px;
  }

  .price-item:nth-child(2n) {
    border-right: none;
  }

  .price-item:nth-last-child(-n+2) {
    border-bottom: none;
  }

  .coin-symbol {
    font-size: 10px;
  }

  .coin-price {
    font-size: 16px;
  }
}

/* 曲线图和AI决策并排布局 */
.chart-and-decisions-wrapper {
  display: grid;
  grid-template-columns: 1fr 400px;
  gap: 1.5rem;
  margin-top: 1.5rem;
}

@media (max-width: 1200px) {
  .chart-and-decisions-wrapper {
    grid-template-columns: 1fr;
  }
}

/* AI决策记录样式 */
.decisions-card-wrapper {
  width: 100%;
}

.decisions-card {
  background: #ffffff;
  border: 1px solid rgba(0, 0, 0, 0.08);
  border-radius: 12px;
  padding: 20px 24px;
  box-shadow: 
    0 1px 4px rgba(0, 0, 0, 0.04),
    0 1px 2px rgba(0, 0, 0, 0.06);
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
  height: 580px;
  display: flex;
  flex-direction: column;
}

.decisions-card:hover {
  box-shadow: 
    0 2px 8px rgba(0, 0, 0, 0.08),
    0 1px 3px rgba(0, 0, 0, 0.08);
}

.decisions-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
  flex-shrink: 0;
}

.decisions-title {
  font-size: 17px;
  font-weight: 600;
  color: #1d1d1f;
  margin: 0;
  letter-spacing: -0.02em;
}

.decisions-count {
  font-size: 12px;
  color: #86868b;
  font-weight: 400;
}

.no-decisions {
  text-align: center;
  padding: 80px 20px;
  color: #86868b;
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
}

.no-decisions-icon {
  font-size: 48px;
  margin-bottom: 12px;
  opacity: 0.5;
}

.no-decisions p {
  font-size: 14px;
  margin: 0;
}

.decisions-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  overflow-y: auto;
  overflow-x: hidden;
  padding-right: 4px;
  flex: 1;
  min-height: 0;
}

/* 自定义滚动条 - 苹果风格 */
.decisions-list::-webkit-scrollbar {
  width: 6px;
}

.decisions-list::-webkit-scrollbar-track {
  background: transparent;
}

.decisions-list::-webkit-scrollbar-thumb {
  background: #d1d1d6;
  border-radius: 3px;
}

.decisions-list::-webkit-scrollbar-thumb:hover {
  background: #c1c1c6;
}

.decision-item {
  background: #fafafa;
  border: 1px solid rgba(0, 0, 0, 0.04);
  border-radius: 8px;
  padding: 12px;
  transition: all 0.2s ease;
}

.decision-item:hover {
  background: #f5f5f7;
  border-color: rgba(0, 0, 0, 0.08);
}

.decision-time {
  font-size: 11px;
  color: #86868b;
  margin-bottom: 6px;
  font-weight: 400;
}

.decision-summary {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
  flex-wrap: wrap;
}

.decision-badge {
  font-size: 10px;
  font-weight: 500;
  color: #007aff;
  background: rgba(0, 122, 255, 0.1);
  padding: 3px 8px;
  border-radius: 4px;
}

.confidence-badge {
  font-size: 10px;
  font-weight: 500;
  padding: 3px 8px;
  border-radius: 4px;
}

.confidence-high {
  color: #34c759;
  background: rgba(52, 199, 89, 0.15);
}

.confidence-medium {
  color: #ff9500;
  background: rgba(255, 149, 0, 0.15);
}

.confidence-low {
  color: #86868b;
  background: rgba(134, 134, 139, 0.1);
}

.decision-actions {
  font-size: 12px;
  font-weight: 500;
  color: #1d1d1f;
  letter-spacing: -0.01em;
}

/* 操作详情列表 */
.actions-details {
  margin: 8px 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.action-item {
  background: #ffffff;
  border: 1px solid rgba(0, 0, 0, 0.08);
  border-radius: 6px;
  padding: 8px 10px;
}

.action-header {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 4px;
}

.action-type {
  font-size: 10px;
  font-weight: 600;
  padding: 2px 6px;
  border-radius: 3px;
}

.action-long {
  color: #34c759;
  background: rgba(52, 199, 89, 0.15);
}

.action-short {
  color: #ff3b30;
  background: rgba(255, 59, 48, 0.15);
}

.action-close {
  color: #ff9500;
  background: rgba(255, 149, 0, 0.15);
}

.action-other {
  color: #007aff;
  background: rgba(0, 122, 255, 0.15);
}

.action-symbol {
  font-size: 11px;
  font-weight: 600;
  color: #1d1d1f;
}

.action-params {
  display: flex;
  gap: 8px;
  margin-bottom: 4px;
}

.action-param {
  font-size: 10px;
  color: #86868b;
  font-weight: 400;
}

.action-reason {
  font-size: 11px;
  color: #86868b;
  line-height: 1.4;
  margin-top: 4px;
}

.decision-analysis {
  font-size: 12px;
  color: #86868b;
  line-height: 1.5;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  text-overflow: ellipsis;
  transition: all 0.3s ease;
  margin-top: 8px;
}

.decision-analysis.expanded {
  display: block;
  -webkit-line-clamp: unset;
  line-clamp: unset;
  -webkit-box-orient: unset;
}

.expand-btn {
  margin-top: 8px;
  padding: 4px 12px;
  font-size: 11px;
  font-weight: 500;
  color: #007aff;
  background: transparent;
  border: 1px solid rgba(0, 122, 255, 0.3);
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s ease;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif;
  letter-spacing: -0.01em;
}

.expand-btn:hover {
  background: rgba(0, 122, 255, 0.08);
  border-color: rgba(0, 122, 255, 0.5);
}

.expand-btn:active {
  transform: scale(0.96);
  background: rgba(0, 122, 255, 0.12);
}

@media (max-width: 1200px) {
  .chart-card,
  .decisions-card {
    height: 480px;
  }
}

@media (max-width: 768px) {
  .chart-card {
    padding: 16px 20px;
    height: 380px;
  }

  .decisions-card {
    padding: 16px 20px;
    height: 380px;
  }

  .decision-item {
    padding: 10px;
  }
}

/* 持仓列表样式 */
.positions-card-wrapper {
  width: 100%;
  max-width: 100%;
  margin-top: 1.5rem;
}

.positions-card {
  background: #ffffff;
  border: 1px solid rgba(0, 0, 0, 0.08);
  border-radius: 12px;
  padding: 20px 24px;
  box-shadow: 
    0 1px 4px rgba(0, 0, 0, 0.04),
    0 1px 2px rgba(0, 0, 0, 0.06);
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
}

.positions-card:hover {
  box-shadow: 
    0 2px 8px rgba(0, 0, 0, 0.08),
    0 1px 3px rgba(0, 0, 0, 0.08);
}

.positions-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.positions-tabs {
  display: flex;
  gap: 8px;
}

.tab-btn {
  padding: 6px 16px;
  font-size: 13px;
  font-weight: 500;
  color: #86868b;
  background: transparent;
  border: 1px solid rgba(0, 0, 0, 0.1);
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.2s ease;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif;
  letter-spacing: -0.01em;
}

.tab-btn:hover {
  background: #f5f5f7;
  border-color: rgba(0, 0, 0, 0.15);
}

.tab-btn.active {
  color: #ffffff;
  background: #007aff;
  border-color: #007aff;
}

.tab-btn.active:hover {
  background: #0051d5;
  border-color: #0051d5;
}

.positions-title {
  font-size: 17px;
  font-weight: 600;
  color: #1d1d1f;
  margin: 0;
  letter-spacing: -0.02em;
}

.positions-count {
  font-size: 12px;
  color: #86868b;
  font-weight: 400;
}

.no-positions {
  text-align: center;
  padding: 40px 20px;
  color: #86868b;
}

.no-positions-icon {
  font-size: 48px;
  margin-bottom: 12px;
  opacity: 0.5;
}

.no-positions p {
  font-size: 14px;
  margin: 0;
}

.positions-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.position-item {
  background: #fafafa;
  border: 1px solid rgba(0, 0, 0, 0.04);
  border-radius: 10px;
  padding: 16px;
  transition: all 0.2s ease;
}

.position-item:hover {
  background: #f5f5f7;
  border-color: rgba(0, 0, 0, 0.08);
}

.position-header-row {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 12px;
}

.position-symbol-side {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.position-symbol {
  font-size: 15px;
  font-weight: 600;
  color: #1d1d1f;
  letter-spacing: -0.01em;
}

.position-side {
  font-size: 11px;
  font-weight: 500;
  padding: 3px 8px;
  border-radius: 4px;
}

.side-long {
  color: #34c759;
  background: rgba(52, 199, 89, 0.15);
}

.side-short {
  color: #ff3b30;
  background: rgba(255, 59, 48, 0.15);
}

.position-leverage {
  font-size: 11px;
  font-weight: 500;
  color: #86868b;
  background: rgba(0, 0, 0, 0.05);
  padding: 3px 8px;
  border-radius: 4px;
}

.position-pnl {
  text-align: right;
}

.pnl-amount {
  font-size: 16px;
  font-weight: 600;
  letter-spacing: -0.02em;
  line-height: 1.2;
}

.pnl-ratio {
  font-size: 12px;
  font-weight: 500;
  margin-top: 2px;
}

.pnl-profit {
  color: #34c759;
}

.pnl-loss {
  color: #ff3b30;
}

.position-details {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
  padding-top: 12px;
  border-top: 1px solid rgba(0, 0, 0, 0.06);
}

.position-detail-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.detail-label {
  font-size: 11px;
  color: #86868b;
  font-weight: 400;
}

.detail-value {
  font-size: 14px;
  color: #1d1d1f;
  font-weight: 500;
  letter-spacing: -0.01em;
}

.detail-contracts {
  font-size: 11px;
  color: #86868b;
  font-weight: 400;
  margin-left: 4px;
}

.position-time-info {
  margin-top: 12px;
  padding-top: 8px;
  border-top: 1px solid rgba(0, 0, 0, 0.06);
  font-size: 11px;
  color: #86868b;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.time-label {
  font-weight: 400;
}

.time-separator {
  font-size: 12px;
  color: #c1c1c6;
  font-weight: 300;
}

@media (max-width: 768px) {
  .positions-card {
    padding: 16px 20px;
  }

  .position-item {
    padding: 14px;
  }

  .position-symbol {
    font-size: 14px;
  }

  .pnl-amount {
    font-size: 15px;
  }

  .pnl-ratio {
    font-size: 11px;
  }

  .position-details {
    grid-template-columns: 1fr;
    gap: 10px;
  }

  .position-detail-item {
    flex-direction: row;
    justify-content: space-between;
  }
}

/* 图表卡片样式 */
.chart-card-wrapper {
  width: 100%;
}

.chart-card {
  background: #ffffff;
  border: 1px solid rgba(0, 0, 0, 0.08);
  border-radius: 12px;
  padding: 20px 24px;
  box-shadow: 
    0 1px 4px rgba(0, 0, 0, 0.04),
    0 1px 2px rgba(0, 0, 0, 0.06);
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
  height: 580px;
  display: flex;
  flex-direction: column;
}

.chart-card:hover {
  box-shadow: 
    0 2px 8px rgba(0, 0, 0, 0.08),
    0 1px 3px rgba(0, 0, 0, 0.08);
}

.chart-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
  flex-shrink: 0;
}

.chart-title {
  font-size: 17px;
  font-weight: 600;
  color: #1d1d1f;
  margin: 0;
  letter-spacing: -0.02em;
}

.chart-period {
  font-size: 12px;
  color: #86868b;
  font-weight: 400;
}

.chart-container {
  width: 100%;
  flex: 1;
  min-height: 0;
}

@media (max-width: 768px) {
  .chart-card {
    padding: 16px 20px;
  }

  .chart-container {
    height: 250px;
  }

  .chart-title {
    font-size: 16px;
  }

  .chart-period {
    font-size: 11px;
  }
}

/* 适配暗黑模式（可选） */
@media (prefers-color-scheme: dark) {
  .app-container {
    background: #000000;
  }

  .balance-card,
  .price-card,
  .chart-card,
  .decisions-card,
  .positions-card {
    background: #1c1c1e;
    border-color: rgba(255, 255, 255, 0.1);
  }

  .value,
  .chart-title,
  .decisions-title,
  .positions-title,
  .coin-symbol,
  .coin-price,
  .position-symbol,
  .detail-value,
  .decision-actions {
    color: #f5f5f7;
  }

  .confidence-high {
    color: #34c759;
    background: rgba(52, 199, 89, 0.2);
  }

  .confidence-medium {
    color: #ff9500;
    background: rgba(255, 149, 0, 0.2);
  }

  .confidence-low {
    color: #98989d;
    background: rgba(152, 152, 157, 0.15);
  }

  .label,
  .chart-period,
  .decisions-count,
  .positions-count,
  .detail-label,
  .decision-time,
  .decision-analysis {
    color: #98989d;
  }

  .price-item {
    border-color: rgba(255, 255, 255, 0.08);
  }

  .decision-item,
  .position-item {
    background: #2c2c2e;
    border-color: rgba(255, 255, 255, 0.08);
  }

  .decision-item:hover,
  .position-item:hover {
    background: #3a3a3c;
  }

  .position-details {
    border-color: rgba(255, 255, 255, 0.08);
  }

  .action-item {
    background: #2c2c2e;
    border-color: rgba(255, 255, 255, 0.08);
  }

  .action-symbol {
    color: #f5f5f7;
  }

  .decisions-list::-webkit-scrollbar-thumb {
    background: #3a3a3c;
  }

  .divider {
    background: rgba(255, 255, 255, 0.08);
  }

  .currency {
    color: #98989d;
  }

  .spinner {
    border-color: #3a3a3c;
    border-top-color: #f5f5f7;
  }

  .tab-btn {
    color: #98989d;
    border-color: rgba(255, 255, 255, 0.15);
  }

  .tab-btn:hover {
    background: #2c2c2e;
    border-color: rgba(255, 255, 255, 0.25);
  }

  .tab-btn.active {
    color: #ffffff;
    background: #007aff;
    border-color: #007aff;
  }

  .position-time-info {
    border-color: rgba(255, 255, 255, 0.08);
  }

  .time-separator {
    color: #6e6e73;
  }

  @media (max-width: 768px) {
    .balance-item {
      background: #2c2c2e;
      border-color: rgba(255, 255, 255, 0.08);
    }
  }
}
</style>
