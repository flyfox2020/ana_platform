import os
import pandas as pd
import logging
from flask import Flask, render_template, request, redirect, url_for, jsonify
from datetime import datetime
import numpy as np
import tushare as ts

# 获取指数最新数据的通用函数
def get_index_data(index_code, year_open_price, default_name):
    try:
        # 尝试使用ts.get_realtime_quotes获取实时数据
        realtime_data = ts.get_realtime_quotes(index_code)
        if not realtime_data.empty:
            # 提取数据
            name = realtime_data.iloc[0]['name']
            price = float(realtime_data.iloc[0]['price'])
            pre_close = float(realtime_data.iloc[0]['pre_close'])
            
            # 计算涨跌幅
            change_rate = ((price - pre_close) / pre_close) * 100
        
            # 计算今年以来的涨跌幅
            year_change_rate = ((price - year_open_price) / year_open_price) * 100
            
            return {
                'name': name,
                'price': round(price, 4),
                'change_rate': round(change_rate, 4),
                'year_change_rate': round(year_change_rate, 4)
            }
        else:
            logging.warning(f"未找到{default_name}实时数据")
            return {
                'name': default_name,
                'price': 0,
                'change_rate': 0,
                'year_change_rate': 0
            }
    except Exception as e:
        logging.error(f"获取{default_name}数据失败: {e}")
        # 返回默认值，避免页面出错
        return {
            'name': default_name,
            'price': 0,
            'change_rate': 0,
            'year_change_rate': 0
        }

# 获取上证指数最新数据
def get_sh_index_data():
    return get_index_data('sh', 3968.84, '上证指数')

# 获取沪深300指数最新数据
def get_hs300_index_data():
    return get_index_data('hs300', 4629.94, '沪深300')

app = Flask(__name__)

# 配置
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'xlsx', 'xls'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB

# 确保上传目录存在
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 允许的文件类型检查
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# 智能分析引擎
class FinancialAnalyzer:
    def __init__(self, data):
        self.data = data
    
    def generate_insights(self):
        insights = []
        
        # 1. 总资产趋势洞察
        summary = self.data.get('summary', {})
        end_month_columns = self.data.get('end_month_columns', [])
        
        if summary and end_month_columns and len(end_month_columns) >= 2:
            first_month = end_month_columns[0]
            last_month = end_month_columns[-1]
            
            first_value = summary['all_data'].get(first_month, 0)
            last_value = summary['all_data'].get(last_month, 0)
            
            if first_value > 0:
                growth_rate = (last_value - first_value) / first_value
                
                if growth_rate > 0.1:
                    insights.append({
                        'title': '总资产增长显著',
                        'description': f'自{first_month.split("-")[0]}月以来，总资产增长了{growth_rate:.2%}，表现良好。',
                        'level': 'positive',
                        'category': '资产趋势'
                    })
                elif growth_rate < 0:
                    insights.append({
                        'title': '总资产有所下降',
                        'description': f'自{first_month.split("-")[0]}月以来，总资产下降了{-growth_rate:.2%}，建议关注资产配置。',
                        'level': 'negative',
                        'category': '资产趋势'
                    })
                else:
                    insights.append({
                        'title': '总资产基本稳定',
                        'description': f'自{first_month.split("-")[0]}月以来，总资产变化不大，增长了{growth_rate:.2%}。',
                        'level': 'neutral',
                        'category': '资产趋势'
                    })
        
        # 2. 资产配置洞察
        assets = self.data.get('assets', [])
        raw_assets = [asset for asset in assets if asset['name'] != '汇总']
        
        if raw_assets and end_month_columns:
            last_month_column = end_month_columns[-1] if end_month_columns else None
            total_value = summary['all_data'].get(last_month_column, 0) if last_month_column else 0
            
            if total_value > 0:
                # 计算各资产占比
                asset_allocations = []
                for asset in raw_assets:
                    value = asset['all_data'].get(last_month_column, 0) if last_month_column else 0
                    allocation = value / total_value if total_value > 0 else 0
                    asset_allocations.append({
                        'name': asset['name'],
                        'allocation': allocation,
                        'value': value
                    })
                
                # 找出占比最大的资产
                max_allocation = max(asset_allocations, key=lambda x: x['allocation']) if asset_allocations else None
                
                if max_allocation and max_allocation['allocation'] > 0.6:
                    insights.append({
                        'title': '资产集中度过高',
                        'description': f'{max_allocation["name"]}占总资产的{max_allocation["allocation"]:.2%}，建议考虑分散投资以降低风险。',
                        'level': 'warning',
                        'category': '资产配置'
                    })
                elif max_allocation and max_allocation['allocation'] < 0.3:
                    insights.append({
                        'title': '资产配置较为分散',
                        'description': f'各类资产配置相对均衡，最大占比资产为{max_allocation["name"]}，占比{max_allocation["allocation"]:.2%}。',
                        'level': 'positive',
                        'category': '资产配置'
                    })
        
        # 3. 收益表现洞察
        monthly_returns = self.data.get('monthly_returns', [])
        
        if monthly_returns and len(monthly_returns) >= 3:
            recent_returns = [r['return_rate'] for r in monthly_returns[-3:]]
            avg_recent_return = sum(recent_returns) / len(recent_returns) if recent_returns else 0
            
            if avg_recent_return > 1:
                insights.append({
                    'title': '近期收益表现良好',
                    'description': f'近三个月平均月收益率为{avg_recent_return:.2f}%，表现优秀。',
                    'level': 'positive',
                    'category': '收益表现'
                })
            elif avg_recent_return < 0:
                insights.append({
                    'title': '近期收益为负',
                    'description': f'近三个月平均月收益率为{avg_recent_return:.2f}%，建议检查投资组合。',
                    'level': 'negative',
                    'category': '收益表现'
                })
            else:
                insights.append({
                    'title': '近期收益平稳',
                    'description': f'近三个月平均月收益率为{avg_recent_return:.2f}%，收益较为稳定。',
                    'level': 'neutral',
                    'category': '收益表现'
                })
        
        # 4. 波动性洞察
        if monthly_returns and len(monthly_returns) >= 6:
            returns = [r['return_rate'] for r in monthly_returns]
            std_dev = (sum((r - sum(returns)/len(returns))**2 for r in returns) / len(returns))**0.5 if returns else 0
            
            if std_dev > 2:
                insights.append({
                    'title': '收益波动较大',
                    'description': f'月收益率标准差为{std_dev:.2f}%，收益波动较大，建议调整资产配置以降低风险。',
                    'level': 'caution',
                    'category': '风险评估'
                })
            else:
                insights.append({
                    'title': '收益相对稳定',
                    'description': f'月收益率标准差为{std_dev:.2f}%，收益波动较小，风险控制良好。',
                    'level': 'positive',
                    'category': '风险评估'
                })
        
        # 5. 收益贡献洞察
        assets = self.data.get('assets', [])
        raw_assets = [asset for asset in assets if asset['name'] != '汇总']
        monthly_returns = self.data.get('monthly_returns', [])
        
        if raw_assets and len(monthly_returns) > 0:
            last_month = monthly_returns[-1]['month'] if monthly_returns else None
            last_month_column = f"{last_month}月末" if last_month else None
            
            # 查找各资产当月收益
            asset_returns = []
            for asset in raw_assets:
                if last_month_column and last_month_column in asset['all_data']:
                    # 获取当月月初值（上月末值）
                    prev_month = str(int(last_month) - 1).zfill(2) if last_month and int(last_month) > 1 else "12"
                    prev_month_column = f"{prev_month}月末"
                    
                    end_value = asset['all_data'].get(last_month_column, 0)
                    start_value = asset['all_data'].get(prev_month_column, end_value)  # 如果没有上月数据，使用当月数据
                    
                    # 获取当月转入（假设存在"转入"列）
                    transfer_column = f"{last_month}转入" if last_month else None
                    transfer = asset['all_data'].get(transfer_column, 0) if transfer_column else 0
                    
                    # 获取当月转出（假设存在"转出"列）
                    withdraw_column = f"{last_month}转出" if last_month else None
                    withdraw = asset['all_data'].get(withdraw_column, 0) if withdraw_column else 0
                    
                    # 计算当月收益
                    asset_return = end_value - start_value - transfer + withdraw
                    asset_returns.append({
                        'name': asset['name'],
                        'return': asset_return,
                        'contribution': asset_return / monthly_returns[-1]['return_amount'] if monthly_returns and monthly_returns[-1]['return_amount'] != 0 else 0
                    })
            
            if asset_returns:
                # 找出收益贡献最大的资产
                max_contributor = max(asset_returns, key=lambda x: x['return']) if asset_returns else None
                
                if max_contributor and max_contributor['return'] > 0:
                    insights.append({
                        'title': '主要收益来源',
                        'description': f'{max_contributor["name"]}对{last_month}月收益贡献最大，贡献了{max_contributor["return"]:.2f}元。',
                        'level': 'info',
                        'category': '收益结构'
                    })
                
                # 找出亏损最大的资产
                min_contributor = min(asset_returns, key=lambda x: x['return']) if asset_returns else None
                if min_contributor and min_contributor['return'] < 0:
                    insights.append({
                        'title': '主要亏损来源',
                        'description': f'{min_contributor["name"]}在{last_month}月亏损最大，亏损了{-min_contributor["return"]:.2f}元。',
                        'level': 'warning',
                        'category': '收益结构'
                    })
        
        # 6. 实际收益洞察
        if 'actual_return' in self.data and self.data['actual_return'] is not None:
            if self.data['actual_return'] > 0:
                insights.append({
                    'title': '实际收益为正',
                    'description': f'考虑所有转入转出后，实际收益为{self.data["actual_return"]:.2f}元，表现良好。',
                    'level': 'positive',
                    'category': '实际收益'
                })
            elif self.data['actual_return'] < 0:
                insights.append({
                    'title': '实际收益为负',
                    'description': f'考虑所有转入转出后，实际亏损为{-self.data["actual_return"]:.2f}元，建议调整投资策略。',
                    'level': 'negative',
                    'category': '实际收益'
                })
            else:
                insights.append({
                    'title': '实际收益持平',
                    'description': f'考虑所有转入转出后，实际收益基本持平。',
                    'level': 'neutral',
                    'category': '实际收益'
                })
        
        # 7. 最大回撤洞察
        max_dd, dd_start, dd_end = self._calculate_max_drawdown(self.data.get('monthly_returns', []))
        if max_dd > 0:
            insights.append({
                'title': '最大回撤分析',
                'description': f'历史最大回撤为{max_dd:.2%}，发生在{dd_start}月至{dd_end}月期间。',
                'level': 'warning' if max_dd > 0.1 else 'neutral',
                'category': '风险评估'
            })

        # 8. 夏普比率洞察
        sharpe = self._calculate_sharpe_ratio(self.data.get('monthly_returns', []))
        if sharpe != 0:
            level_text = '风险调整后收益优秀' if sharpe > 1.5 else ('风险调整后收益良好' if sharpe > 1 else '风险调整后收益一般')
            insights.append({
                'title': '夏普比率',
                'description': f'年化夏普比率为{sharpe:.2f}，{level_text}。',
                'level': 'positive' if sharpe > 1 else 'neutral' if sharpe > 0 else 'negative',
                'category': '风险评估'
            })

        # 9. 胜率洞察
        win_rate = self._calculate_win_rate(self.data.get('monthly_returns', []))
        if win_rate > 0:
            level_text = '表现优秀' if win_rate > 0.7 else ('表现良好' if win_rate > 0.5 else '需要改善')
            insights.append({
                'title': '胜率分析',
                'description': f'盈利月份占比为{win_rate:.2%}，{level_text}。',
                'level': 'positive' if win_rate > 0.6 else 'neutral',
                'category': '收益表现'
            })

        # 10. Sortino比率洞察
        sortino = self._calculate_sortino_ratio(self.data.get('monthly_returns', []))
        if sortino != 0:
            insights.append({
                'title': 'Sortino比率',
                'description': f'Sortino比率为{sortino:.2f}，侧重下行风险控制。',
                'level': 'positive' if sortino > 1.5 else 'neutral',
                'category': '风险评估'
            })

        return insights

    def _calculate_max_drawdown(self, monthly_returns):
        """Calculate maximum drawdown from peak."""
        if not monthly_returns:
            return 0, None, None
        peak = monthly_returns[0]['current_value']
        max_dd = 0
        dd_start = None
        dd_end = None
        temp_start = monthly_returns[0]['month']
        for r in monthly_returns:
            if r['current_value'] > peak:
                peak = r['current_value']
                temp_start = r['month']
            dd = (peak - r['current_value']) / peak if peak > 0 else 0
            if dd > max_dd:
                max_dd = dd
                dd_start = temp_start
                dd_end = r['month']
        return round(max_dd, 4), dd_start, dd_end

    def _calculate_sharpe_ratio(self, monthly_returns, risk_free_rate=0.03):
        """Calculate annualized Sharpe ratio."""
        if len(monthly_returns) < 2:
            return 0
        returns = [r['return_rate'] / 100 for r in monthly_returns]
        avg_return = sum(returns) / len(returns)
        variance = sum((r - avg_return) ** 2 for r in returns) / len(returns)
        std_dev = variance ** 0.5
        if std_dev == 0:
            return 0
        annualized_return = avg_return * 12
        annualized_std = std_dev * (12 ** 0.5)
        sharpe = (annualized_return - risk_free_rate) / annualized_std
        return round(sharpe, 4)

    def _calculate_sortino_ratio(self, monthly_returns, risk_free_rate=0.03):
        """Calculate Sortino ratio (downside deviation only)."""
        if len(monthly_returns) < 2:
            return 0
        returns = [r['return_rate'] / 100 for r in monthly_returns]
        avg_return = sum(returns) / len(returns)
        downside_returns = [min(r, 0) for r in returns]
        downside_variance = sum(r ** 2 for r in downside_returns) / len(returns)
        downside_std = downside_variance ** 0.5
        if downside_std == 0:
            return 0
        annualized_return = avg_return * 12
        annualized_downside = downside_std * (12 ** 0.5)
        sortino = (annualized_return - risk_free_rate) / annualized_downside
        return round(sortino, 4)

    def _calculate_win_rate(self, monthly_returns):
        """Calculate percentage of profitable months."""
        if not monthly_returns:
            return 0
        wins = sum(1 for r in monthly_returns if r['return_amount'] > 0)
        return round(wins / len(monthly_returns), 4)

    def _calculate_best_worst_month(self, monthly_returns):
        """Identify best and worst months."""
        if not monthly_returns:
            return None, None
        best = max(monthly_returns, key=lambda x: x['return_rate'])
        worst = min(monthly_returns, key=lambda x: x['return_rate'])
        return best, worst

    def _calculate_drawdown_series(self, monthly_returns):
        """Generate drawdown time series."""
        if not monthly_returns:
            return []
        peak = 0
        series = []
        for r in monthly_returns:
            if r['current_value'] > peak:
                peak = r['current_value']
            dd = (peak - r['current_value']) / peak if peak > 0 else 0
            series.append({
                'month': r['month'],
                'drawdown_pct': round(dd * 100, 2),
                'current_value': r['current_value'],
                'peak_value': peak
            })
        return series

    def _calculate_rolling_returns(self, monthly_returns, window=3):
        """Calculate rolling N-month returns."""
        if len(monthly_returns) < window:
            return []
        result = []
        for i in range(window - 1, len(monthly_returns)):
            product = 1.0
            for j in range(i - window + 1, i + 1):
                product *= (1 + monthly_returns[j]['return_rate'] / 100)
            result.append({
                'month': monthly_returns[i]['month'],
                'return_rate': round((product - 1) * 100, 2)
            })
        return result

    def _calculate_correlation_matrix(self):
        """Calculate asset return correlation matrix."""
        assets = [a for a in self.data.get('assets', []) if a['name'] != '汇总']
        end_cols = self.data.get('end_month_columns', [])
        if len(assets) < 2 or len(end_cols) < 3:
            return {}
        asset_returns = {}
        for asset in assets:
            returns = []
            for i in range(1, len(end_cols)):
                prev_val = asset['all_data'].get(end_cols[i - 1], 0)
                curr_val = asset['all_data'].get(end_cols[i], 0)
                if prev_val > 0:
                    returns.append((curr_val - prev_val) / prev_val)
                else:
                    returns.append(0)
            asset_returns[asset['name']] = returns
        matrix = {}
        names = list(asset_returns.keys())
        for a in names:
            matrix[a] = {}
            for b in names:
                if a == b:
                    matrix[a][b] = 1.0
                else:
                    ra = asset_returns[a]
                    rb = asset_returns[b]
                    n = min(len(ra), len(rb))
                    if n < 2:
                        matrix[a][b] = 0
                        continue
                    mean_a = sum(ra[:n]) / n
                    mean_b = sum(rb[:n]) / n
                    cov = sum((ra[i] - mean_a) * (rb[i] - mean_b) for i in range(n)) / n
                    std_a = (sum((r - mean_a) ** 2 for r in ra[:n]) / n) ** 0.5
                    std_b = (sum((r - mean_b) ** 2 for r in rb[:n]) / n) ** 0.5
                    if std_a > 0 and std_b > 0:
                        matrix[a][b] = round(cov / (std_a * std_b), 4)
                    else:
                        matrix[a][b] = 0
        return matrix

    def _calculate_asset_performance(self):
        """Calculate per-asset risk/return metrics for scatter chart."""
        assets = [a for a in self.data.get('assets', []) if a['name'] != '汇总']
        end_cols = self.data.get('end_month_columns', [])
        performance = []
        for asset in assets:
            returns = []
            for i in range(1, len(end_cols)):
                prev_val = asset['all_data'].get(end_cols[i - 1], 0)
                curr_val = asset['all_data'].get(end_cols[i], 0)
                if prev_val > 0:
                    returns.append((curr_val - prev_val) / prev_val * 100)
                else:
                    returns.append(0)
            if not returns:
                continue
            avg_ret = sum(returns) / len(returns)
            volatility = (sum((r - avg_ret) ** 2 for r in returns) / len(returns)) ** 0.5
            total_ret = sum(returns)
            perf = {
                'name': asset['name'],
                'total_return': round(total_ret, 2),
                'avg_monthly_return': round(avg_ret, 2),
                'volatility': round(volatility, 2),
            }
            performance.append(perf)
        return performance

    def _generate_benchmark_comparison(self, monthly_returns, hs300_data=None):
        """Generate cumulative return series vs CSI 300."""
        if not monthly_returns:
            return []
        initial = self.data.get('initial_value', 0)
        result = []
        for r in monthly_returns:
            if initial > 0:
                port_cum = ((r['current_value'] - initial) / initial) * 100
            else:
                port_cum = 0
            result.append({
                'month': r['month'],
                'portfolio_cumulative_rate': round(port_cum, 2),
                'hs300_cumulative_rate': 0
            })
        return result

# 核心数据处理函数
def process_excel(file_path):
    try:
        # 读取Excel：第一行和第二行作列标签，第一列作行标签
        # 先获取所有表格名，然后选择最后一个表格
        excel_file = pd.ExcelFile(file_path)
        sheet_names = excel_file.sheet_names
        last_sheet_name = sheet_names[-1]  # 获取最后一个表格名
        
        df = pd.read_excel(
            file_path,
            sheet_name=last_sheet_name,
            header=[0, 1],  # 第一行、第二行作为多级列标签
            index_col=0     # 第一列作为行标签（资产类别）
        )
        
        # 检查数据是否为空
        if df.empty:
            return None, f"工作表'{last_sheet_name}'为空"
        
        # 处理多级列标签（合并为"一级-二级"格式）
        new_columns = []
        for col in df.columns:
            level1 = str(col[0]).strip() if pd.notna(col[0]) else ""
            level2 = str(col[1]).strip() if pd.notna(col[1]) else ""
            
            if level1 and level2 and level1 != level2:
                new_col = f"{level1}-{level2}"
            else:
                new_col = level1 if level1 else level2
            
            new_columns.append(new_col if new_col else "未知列")
        df.columns = new_columns
        
        # 处理数值转换（确保JSON可序列化）
        for col in df.columns:
            try:
                # 清理特殊字符（货币符号、百分号等）
                if df[col].dtype == 'object':
                    df[col] = df[col].replace(r'[\$,%]', '', regex=True)
                # 转换为数值，空值填充为0
                df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)
            except Exception as e:
                logger.warning(f"列'{col}'转换警告: {str(e)}")
                df[col] = 0  # 转换失败时强制设为0
        
        # 提取原始资产数据（排除可能存在的汇总行）
        raw_assets = []
        asset_names = []
        for asset_name, row in df.iterrows():
            asset_name_str = str(asset_name).strip()
            if not asset_name_str or asset_name_str == '汇总':  # 跳过空行和已有汇总行
                continue
            
            asset_info = {
                'name': asset_name_str,
                'all_data': {}
            }
            
            # 提取每行数据
            for col in df.columns:
                value = row[col].item() if pd.notna(row[col]) else 0.0
                asset_info['all_data'][col] = float(value)
            
            raw_assets.append(asset_info)
            asset_names.append(asset_name_str)
        
        # 计算汇总行
        summary = {'name': '汇总', 'all_data': {}}
        if len(raw_assets) >= 1:
            for col in df.columns:
                total = sum(asset['all_data'][col] for asset in raw_assets)
                summary['all_data'][col] = round(total, 2)
        
        # 提取月末列、月初列、转入列和转出列
        start_month_columns = [col for col in df.columns if '月初' in col]
        end_month_columns = [col for col in df.columns if '月末' in col]
        transfer_columns = [col for col in df.columns if '转入' in col]
        withdraw_columns = [col for col in df.columns if '转出' in col]
        
        # 改进的月份提取函数
        def extract_month(column_name):
            # 从列名中提取月份数字
            # 处理类似 "7月末"、"7月-月末"、"7月转入" 等格式
            try:
                # 尝试多种可能的格式
                if '月末' in column_name:
                    month_part = column_name.split('月末')[0]
                elif '转入' in column_name:
                    month_part = column_name.split('转入')[0]
                elif '转出' in column_name:
                    month_part = column_name.split('转出')[0]
                else:
                    month_part = column_name
                
                # 移除非数字字符
                month_digits = ''.join(filter(str.isdigit, month_part))
                if month_digits:
                    return int(month_digits)
                else:
                    logger.warning(f"无法从列名 '{column_name}' 中提取月份")
                    return None
            except Exception as e:
                logger.warning(f"提取月份时出错: {str(e)}, 列名: {column_name}")
                return None
        
        # 提取月份列表（使用改进的提取函数）
        months = []
        for col in df.columns:
            if ('月末' in col or '转入' in col or '转出' in col):
                month = extract_month(col)
                if month is not None:
                    months.append(str(month).zfill(2))  # 转换为两位数格式
        
        # 去重并排序
        months = sorted(list(set(months)))
        
        # 趋势分析（计算增长率）
        trend_analysis = []
        for asset in raw_assets:
            asset_trend = {
                'name': asset['name'],
                'growth_rates': [],  # 各月增长率
                'overall_growth': 0,  # 总体增长率
                'is_increasing': False,  # 整体是否增长
                'trend_strength': 0  # 趋势强度
            }
            
            # 计算各月之间的增长率
            for i in range(1, len(end_month_columns)):
                prev_month = end_month_columns[i-1]
                current_month = end_month_columns[i]
                
                prev_value = asset['all_data'][prev_month]
                current_value = asset['all_data'][current_month]
                
                if prev_value != 0:  # 避免除零错误
                    growth_rate = (current_value - prev_value) / prev_value
                    asset_trend['growth_rates'].append(round(growth_rate, 4))
                else:
                    asset_trend['growth_rates'].append(0)
            
            # 计算总体增长率（第一个月到最后一个月）和总收益额
            # 口径与整体 total_return_amount 保持一致：扣除该资产全期转入，加回全期转出
            if len(end_month_columns) >= 1:
                first_month = start_month_columns[0]
                last_month = end_month_columns[-1]

                first_value = asset['all_data'][first_month]
                last_value = asset['all_data'][last_month]

                asset_total_transfer = sum(asset['all_data'].get(col, 0) for col in transfer_columns)
                asset_total_withdraw = sum(asset['all_data'].get(col, 0) for col in withdraw_columns)
                net_income = last_value - first_value - asset_total_transfer + asset_total_withdraw

                # 计算总收益额
                asset_trend['total_income'] = round(net_income, 2)

                if first_value != 0:
                    asset_trend['overall_growth'] = round(net_income / first_value, 4)
                    asset_trend['is_increasing'] = asset_trend['overall_growth'] > 0
            
            # 计算趋势强度（基于增长率的稳定性）
            if asset_trend['growth_rates']:
                growth_std = np.std(asset_trend['growth_rates'])
                # 增长率波动越小，趋势越强
                asset_trend['trend_strength'] = round(1 - growth_std, 4) if growth_std <= 1 else 0
            
            trend_analysis.append(asset_trend)
        
        # 收益分析（如果有收益率列）
        return_analysis = []
        return_columns = [col for col in df.columns if '收益率' in col]
        
        if return_columns:
            for asset in raw_assets:
                asset_return = {
                    'name': asset['name'],
                    'avg_return': 0,  # 平均收益率
                    'max_return': 0,  # 最高收益率
                    'min_return': 0,  # 最低收益率
                    'return_stability': 0,  # 收益稳定性
                    'risk_adjusted_return': 0  # 风险调整后收益
                }
                
                # 提取收益率数据
                returns = [asset['all_data'][col] for col in return_columns if asset['all_data'][col] is not None]
                
                if returns:
                    asset_return['avg_return'] = round(np.mean(returns), 4)
                    asset_return['max_return'] = round(max(returns), 4)
                    asset_return['min_return'] = round(min(returns), 4)
                    
                    # 计算收益稳定性（收益率标准差的倒数）
                    if len(returns) > 1:
                        return_std = np.std(returns)
                        asset_return['return_stability'] = round(1 / (1 + return_std), 4) if return_std > 0 else 1
                    
                    # 计算风险调整后收益（夏普比率简化版）
                    if asset_return['avg_return'] != 0 and asset_return['return_stability'] != 0:
                        asset_return['risk_adjusted_return'] = round(
                            asset_return['avg_return'] * asset_return['return_stability'], 4
                        )
                
                return_analysis.append(asset_return)
        
        # 计算每月收益及总收益
        monthly_returns = []  # 存储每月收益数据
        monthlyFund_returns = []  # 存储每月收益数据
        monthlyCmc_returns = []  # 存储每月收益数据
        monthlyEastmoney_returns = []  # 存储每月收益数据
        cumulative_returns = []  # 存储累积收益数据
        total_return = 0  # 总收益
        initial_value = 0  # 初始值
        fund_initial_value = 0  # 初始值
        cmc_initial_value = 0  # 初始值
        eastmoney_initial_value = 0  # 初始值
        cumulative_value = 0  # 累积值
        total_transfer = 0  # 总转入金额
        total_withdraw = 0  # 总转出金额
        
        if len(end_month_columns) >= 1:
            # 获取初始值（第一个月）
            initial_value = summary['all_data'].get(start_month_columns[0], 0)
            cumulative_value = initial_value
            
            # 对月末列按月份排序
            end_month_columns_sorted = sorted(end_month_columns, key=lambda x: extract_month(x) or 0)
            
            # 创建转入列映射表（月份 -> 转入列名）
            transfer_map = {}
            for col in transfer_columns:
                month = extract_month(col)
                if month is not None:
                    transfer_map[str(month).zfill(2)] = col
            
            # 创建转出列映射表（月份 -> 转出列名）
            withdraw_map = {}
            for col in withdraw_columns:
                month = extract_month(col)
                if month is not None:
                    withdraw_map[str(month).zfill(2)] = col
            
            # 计算每月收益
            for i in range(len(end_month_columns_sorted)):
                current_month_col = end_month_columns_sorted[i]
                current_month = extract_month(current_month_col)
                
                if current_month is None:
                    logger.warning(f"跳过无法解析的月份列: {current_month_col}")
                    continue
                
                # 转为两位数格式
                current_month_str = str(current_month).zfill(2)
                
                # 获取月末值
                end_value = summary['all_data'].get(current_month_col, 0)
                # 查找基金资产
                fund_asset = next((asset for asset in raw_assets if asset['name'] == '基金'), None)
                fund_end_value = fund_asset.get('all_data', {}).get(current_month_col, 0) if fund_asset else 0
                cmc_asset = next((asset for asset in raw_assets if asset['name'] == '招商证券'), None)
                cmc_end_value = cmc_asset.get('all_data', {}).get(current_month_col, 0) if cmc_asset else 0
                eastmoney_asset = next((asset for asset in raw_assets if asset['name'] == '东方财富'), None)
                eastmoney_end_value = eastmoney_asset.get('all_data', {}).get(current_month_col, 0) if eastmoney_asset else 0
                
                # 获取月初值（即上月末值）
                prev_month = str(current_month - 1).zfill(2) if current_month > 1 else "1"
                prev_month_col = None
                # 查找上月末列
                for col in end_month_columns_sorted:
                    if extract_month(col) == int(prev_month):
                        prev_month_col = col
                        break
                
                # 如果找不到上月列，尝试使用初始列
                if prev_month_col is None:
                    prev_month_col = start_month_columns[0]
                if ((extract_month(prev_month_col) == 1) and (current_month != 2)):
                    start_value = summary['all_data'].get(start_month_columns[0], 0)
                else:
                    start_value = summary['all_data'].get(prev_month_col, 0)
                fund_initial_value = fund_asset.get('all_data', {}).get(start_month_columns[0], 0) if fund_asset else 0
                cmc_initial_value = cmc_asset.get('all_data', {}).get(start_month_columns[0], 0) if cmc_asset else 0
                eastmoney_initial_value = eastmoney_asset.get('all_data', {}).get(start_month_columns[0], 0) if eastmoney_asset else 0
                # 查找基金资产
                fund_asset = next((asset for asset in raw_assets if asset['name'] == '基金'), None)
                cmc_asset = next((asset for asset in raw_assets if asset['name'] == '招商证券'), None)
                eastmoney_asset = next((asset for asset in raw_assets if asset['name'] == '东方财富'), None)
                if ((extract_month(prev_month_col) == 1)and (current_month != 2)):
                    fund_start_value = fund_asset.get('all_data', {}).get(start_month_columns[0], 0) if fund_asset else 0
                    cmc_start_value = cmc_asset.get('all_data', {}).get(start_month_columns[0], 0) if cmc_asset else 0
                    eastmoney_start_value = eastmoney_asset.get('all_data', {}).get(start_month_columns[0], 0) if eastmoney_asset else 0
                else:
                    fund_start_value = fund_asset.get('all_data', {}).get(prev_month_col, 0) if fund_asset else 0
                    cmc_start_value = cmc_asset.get('all_data', {}).get(prev_month_col, 0) if cmc_asset else 0
                    eastmoney_start_value = eastmoney_asset.get('all_data', {}).get(prev_month_col, 0) if eastmoney_asset else 0

                
                # 获取当月转入
                transfer = 0
                fund_transfer = 0  # 初始化变量
                cmc_transfer = 0  # 初始化变量
                eastmoney_transfer = 0  # 初始化变量
                if current_month_str in transfer_map:
                    transfer_col = transfer_map[current_month_str]
                    transfer = summary['all_data'].get(transfer_col, 0)
                    fund_transfer = fund_asset.get('all_data', {}).get(transfer_col, 0) if fund_asset else 0
                    cmc_transfer = cmc_asset.get('all_data', {}).get(transfer_col, 0) if cmc_asset else 0
                    eastmoney_transfer = eastmoney_asset.get('all_data', {}).get(transfer_col, 0) if eastmoney_asset else 0
                else:
                    logger.warning(f"未找到{current_month_str}月转入列，使用默认值0")
                
                # 获取当月转出
                withdraw = 0
                fund_withdraw = 0  # 初始化变量
                cmc_withdraw = 0  # 初始化变量
                eastmoney_withdraw = 0  # 初始化变量
                if current_month_str in withdraw_map:
                    withdraw_col = withdraw_map[current_month_str]
                    withdraw = summary['all_data'].get(withdraw_col, 0)
                    fund_withdraw = fund_asset.get('all_data', {}).get(withdraw_col, 0) if fund_asset else 0
                    cmc_withdraw = cmc_asset.get('all_data', {}).get(withdraw_col, 0) if cmc_asset else 0
                    eastmoney_withdraw = eastmoney_asset.get('all_data', {}).get(withdraw_col, 0) if eastmoney_asset else 0
                else:
                    logger.warning(f"未找到{current_month_str}月转出列，使用默认值0")
                
                # 累加总转入和总转出金额
                total_transfer += transfer
                total_withdraw += withdraw
                
                # 计算当月收益（考虑转入和转出）
                return_amount = end_value - start_value - transfer + withdraw
                fund_return_amount = fund_end_value - fund_start_value - fund_transfer + fund_withdraw
                cmc_return_amount = cmc_end_value - cmc_start_value - cmc_transfer + cmc_withdraw
                eastmoney_return_amount = eastmoney_end_value - eastmoney_start_value - eastmoney_transfer + eastmoney_withdraw
                
                # 计算当月收益率（基于月初值）
                return_rate = (return_amount / start_value * 100) if start_value != 0 else 0
                fund_return_rate = (fund_return_amount / fund_start_value * 100) if fund_start_value != 0 else 0
                cmc_return_rate = (cmc_return_amount / cmc_start_value * 100) if cmc_start_value != 0 else 0
                eastmoney_return_rate = (eastmoney_return_amount / eastmoney_start_value * 100) if eastmoney_start_value != 0 else 0
                
                # 更新累积值
                cumulative_value = start_value + return_amount + transfer - withdraw
                
                # 计算累积收益
                cumulative_return = cumulative_value - initial_value
                # 计算累积收益率
                cumulative_rate = ((cumulative_return) / initial_value * 100) if initial_value != 0 else 0

                monthly_returns.append({
                    'month': current_month_str,
                    'return_amount': round(return_amount, 2),
                    'return_rate': round(return_rate, 2),
                    'current_value': round(end_value, 2),
                    'start_value': round(start_value, 2),
                    'transfer': round(transfer, 2),
                    'withdraw': round(withdraw, 2)
                })
                monthlyFund_returns.append({
                    'month': current_month_str,
                    'return_amount': round(fund_return_amount, 2),
                    'return_rate': round(fund_return_rate, 2),
                    'current_value': round(fund_end_value, 2),
                    'start_value': round(fund_start_value, 2),
                    'transfer': round(fund_transfer, 2),
                    'withdraw': round(fund_withdraw, 2)
                })                
                monthlyCmc_returns.append({
                    'month': current_month_str,
                    'return_amount': round(cmc_return_amount, 2),
                    'return_rate': round(cmc_return_rate, 2),
                    'current_value': round(cmc_end_value, 2),
                    'start_value': round(cmc_start_value, 2),
                    'transfer': round(cmc_transfer, 2),
                    'withdraw': round(cmc_withdraw, 2)
                })   
                monthlyEastmoney_returns.append({
                    'month': current_month_str,
                    'return_amount': round(eastmoney_return_amount, 2),
                    'return_rate': round(eastmoney_return_rate, 2),
                    'current_value': round(eastmoney_end_value, 2),
                    'start_value': round(eastmoney_start_value, 2),
                    'transfer': round(eastmoney_transfer, 2),
                    'withdraw': round(eastmoney_withdraw, 2)
                })               
            # 计算总收益
            if initial_value > 0 and len(end_month_columns_sorted) >= 1:
                last_month_col = end_month_columns_sorted[-1]
                last_value = summary['all_data'].get(last_month_col, 0)

                # 修正总收益计算公式：总收益 = (最终资产 - 初始资产 - 总转入 + 总转出)
                total_return_amount = last_value - initial_value - total_transfer + total_withdraw
                total_return = round((total_return_amount / initial_value) * 100, 2) if initial_value != 0 else 0

        # 构建各账户月度收益贡献数据（用于饼图）
        monthly_return_contribution = []
        for i in range(len(monthly_returns)):
            fund_ret = monthlyFund_returns[i]['return_amount'] if i < len(monthlyFund_returns) else 0
            cmc_ret = monthlyCmc_returns[i]['return_amount'] if i < len(monthlyCmc_returns) else 0
            eastmoney_ret = monthlyEastmoney_returns[i]['return_amount'] if i < len(monthlyEastmoney_returns) else 0
            monthly_return_contribution.append({
                'month': monthly_returns[i]['month'],
                'fund': round(fund_ret, 2),
                'cmc': round(cmc_ret, 2),
                'eastmoney': round(eastmoney_ret, 2),
                'total': monthly_returns[i]['return_amount']
            })
        
        # 计算实际收益（考虑所有转入转出后的真实收益）
        actual_return = last_value - initial_value - total_transfer + total_withdraw if 'last_value' in locals() else 0
        
        # 生成资产分布数据
        asset_distribution = []
        if raw_assets and 'end_month_columns_sorted' in locals() and end_month_columns_sorted:
            last_month_column = end_month_columns_sorted[-1]
            total_value = summary['all_data'].get(last_month_column, 0)
            
            if total_value > 0:
                for asset in raw_assets:
                    value = asset['all_data'].get(last_month_column, 0)
                    if value > 0:  # 只包含有价值的资产
                        asset_distribution.append({
                            'name': asset['name'],
                            'value': value,
                            'percentage': round(value / total_value * 100, 2)
                        })
        
        # 生成智能建议
        data = {
            'assets': raw_assets + [summary],  # 包含汇总行
            'summary': summary,
            'months': months,
            'end_month_columns': end_month_columns_sorted if 'end_month_columns_sorted' in locals() else end_month_columns,
            'columns': df.columns.tolist(),
            'last_updated': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'trend_analysis': trend_analysis,
            'return_analysis': return_analysis,
            'monthly_returns': monthly_returns,
            'monthlyFund_returns': monthlyFund_returns,
            'monthlyCmc_returns': monthlyCmc_returns,
            'monthlyEastmoney_returns': monthlyEastmoney_returns,
            'cumulative_returns': cumulative_returns,
            'total_return': total_return,
            'initial_value': initial_value,
            'fund_initial_value': fund_initial_value,
            'cmc_initial_value': cmc_initial_value,
            'eastmoney_initial_value': eastmoney_initial_value,
            'last_value': last_value if 'last_value' in locals() else 0,
            'total_transfer': round(total_transfer, 2),
            'total_withdraw': round(total_withdraw, 2),
            'total_return_amount': round(total_return_amount, 2) if 'total_return_amount' in locals() else 0,
            'actual_return': round(actual_return, 2),
            'asset_distribution': asset_distribution,
            'monthly_return_contribution': monthly_return_contribution if 'monthly_return_contribution' in locals() else []
        }
        
        # 确保有有效的月末列数据
        if not data['end_month_columns']:
            logger.warning("未找到有效的月末列数据")
            data['end_month_columns'] = []
        
        # 运行智能分析引擎
        analyzer = FinancialAnalyzer(data)
        data['insights'] = analyzer.generate_insights()

        # 扩展风险与绩效指标
        monthly_returns = data.get('monthly_returns', [])
        max_dd, dd_start, dd_end = analyzer._calculate_max_drawdown(monthly_returns)
        sharpe = analyzer._calculate_sharpe_ratio(monthly_returns)
        sortino = analyzer._calculate_sortino_ratio(monthly_returns)
        win_rate = analyzer._calculate_win_rate(monthly_returns)
        best_month, worst_month = analyzer._calculate_best_worst_month(monthly_returns)

        data['risk_metrics'] = {
            'max_drawdown': max_dd,
            'max_drawdown_start': dd_start,
            'max_drawdown_end': dd_end,
            'sharpe_ratio': sharpe,
            'sortino_ratio': sortino,
            'win_rate': win_rate,
            'best_month': best_month,
            'worst_month': worst_month,
        }
        data['drawdown_series'] = analyzer._calculate_drawdown_series(monthly_returns)
        data['rolling_returns_3m'] = analyzer._calculate_rolling_returns(monthly_returns, 3)
        data['correlation_matrix'] = analyzer._calculate_correlation_matrix()
        data['asset_performance'] = analyzer._calculate_asset_performance()
        data['benchmark_comparison'] = analyzer._generate_benchmark_comparison(monthly_returns)

        return data, None
        
    except Exception as e:
        logger.error(f"数据处理错误: {str(e)}")
        return {
            'assets': [],
            'summary': {'name': '汇总', 'all_data': {}},
            'months': [],
            'end_month_columns': [],
            'columns': [],
            'last_updated': "",
            'trend_analysis': [],
            'return_analysis': [],
            'insights': [],
            'monthly_returns': [],
            'monthlyFund_returns': [],
            'monthlyCmc_returns': [],
            'monthlyEastmoney_returns': [],
            'cumulative_returns': [],
            'total_return': 0,
            'initial_value': 0,
            'fund_initial_value': 0,
            'cmc_initial_value': 0,
            'eastmoney_initial_value': 0,
            'last_value': 0,
            'total_transfer': 0,
            'total_withdraw': 0,
            'total_return_amount': 0,
            'actual_return': 0,
            'asset_distribution': [],
            'monthly_return_contribution': [],
            'risk_metrics': {
                'max_drawdown': 0,
                'max_drawdown_start': None,
                'max_drawdown_end': None,
                'sharpe_ratio': 0,
                'sortino_ratio': 0,
                'win_rate': 0,
                'best_month': None,
                'worst_month': None,
            },
            'drawdown_series': [],
            'rolling_returns_3m': [],
            'correlation_matrix': {},
            'asset_performance': [],
            'benchmark_comparison': []
        }, f"处理数据失败: {str(e)}"

# 路由
@app.route('/', methods=['GET', 'POST'])
def upload_file():
    if request.method == 'POST':
        if 'file' not in request.files:
            return render_template('error.html', message='未检测到文件，请重新上传')
        
        file = request.files['file']
        
        if file.filename == '':
            return render_template('error.html', message='未选择文件，请选择Excel文件')
        
        if file and allowed_file(file.filename):
            filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{file.filename}"
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)
            logger.info(f"文件已保存: {file_path}")
            
            data, error = process_excel(file_path)
            if error:
                return render_template('error.html', message=error)
            
            # 获取指数数据
            sh_index_data = get_sh_index_data()
            hs300_index_data = get_hs300_index_data()
            
            return render_template('data_view.html', data=data, filename=filename, sh_index_data=sh_index_data, hs300_index_data=hs300_index_data)
        else:
            return render_template('error.html', message='不支持的文件类型，仅支持.xlsx和.xls')
    
    return render_template('index.html')

@app.route('/api/data/<filename>')
def get_api_data(filename):
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    if not os.path.exists(file_path):
        return jsonify({'error': '文件不存在'}), 404
    
    data, error = process_excel(file_path)
    if error:
        return jsonify({'error': error}), 500
    
    return jsonify(data)

if __name__ == '__main__':
    app.run(debug=True)