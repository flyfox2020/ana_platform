import os
import pandas as pd
import logging
from flask import Flask, render_template, request, jsonify
from datetime import datetime
import numpy as np
import tushare as ts


# ============================================================================
# 指数数据相关
# ============================================================================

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


# ============================================================================
# 三个账户的统一定义
#   - key:         前端 / payload 内部使用的英文键（前端 JS 硬编码：不可改）
#   - cn_name:     Excel 中资产行的中文名称（与模板 asset.name 匹配：不可改）
#   - payload_key: 输出到 data 的月度收益列表键（模板硬编码：不可改）
#   - initial_key: 输出到 data 的初始值键（模板硬编码：不可改）
# ============================================================================
ACCOUNTS = [
    {'key': 'fund',      'cn_name': '基金',     'payload_key': 'monthlyFund_returns',      'initial_key': 'fund_initial_value'},
    {'key': 'cmc',       'cn_name': '招商证券', 'payload_key': 'monthlyCmc_returns',       'initial_key': 'cmc_initial_value'},
    {'key': 'eastmoney', 'cn_name': '东方财富', 'payload_key': 'monthlyEastmoney_returns', 'initial_key': 'eastmoney_initial_value'},
]


# ============================================================================
# Flask 应用 / 配置 / 日志
# ============================================================================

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


# ============================================================================
# 智能分析引擎 —— 生成 6 类洞察
# ============================================================================

class FinancialAnalyzer:
    """根据 process_excel 产出的 data 生成 6 类智能洞察。

    保持对外契约：FinancialAnalyzer(data).generate_insights() -> List[Dict]
    每个 insight 字段：{title, description, level, category}
    """

    def __init__(self, data):
        self.data = data
        self._insights = []

    def generate_insights(self):
        self._insights = []
        self._insight_total_trend()
        self._insight_allocation()
        self._insight_recent_return()
        self._insight_volatility()
        self._insight_contribution()
        self._insight_actual_return()
        return self._insights

    # --- 工具方法 ----------------------------------------------------------

    def _emit(self, category, level, title, description):
        self._insights.append({
            'title': title,
            'description': description,
            'level': level,
            'category': category,
        })

    # --- 6 类洞察 ----------------------------------------------------------

    def _insight_total_trend(self):
        """1. 总资产趋势洞察"""
        summary = self.data.get('summary', {})
        end_month_columns = self.data.get('end_month_columns', [])

        if not (summary and end_month_columns and len(end_month_columns) >= 2):
            return

        first_month = end_month_columns[0]
        last_month = end_month_columns[-1]
        first_value = summary['all_data'].get(first_month, 0)
        last_value = summary['all_data'].get(last_month, 0)

        if first_value <= 0:
            return

        growth_rate = (last_value - first_value) / first_value
        first_label = first_month.split("-")[0]

        if growth_rate > 0.1:
            self._emit(
                '资产趋势', 'positive',
                '总资产增长显著',
                f'自{first_label}月以来，总资产增长了{growth_rate:.2%}，表现良好。',
            )
        elif growth_rate < 0:
            self._emit(
                '资产趋势', 'negative',
                '总资产有所下降',
                f'自{first_label}月以来，总资产下降了{-growth_rate:.2%}，建议关注资产配置。',
            )
        else:
            self._emit(
                '资产趋势', 'neutral',
                '总资产基本稳定',
                f'自{first_label}月以来，总资产变化不大，增长了{growth_rate:.2%}。',
            )

    def _insight_allocation(self):
        """2. 资产配置洞察"""
        assets = self.data.get('assets', [])
        raw_assets = [a for a in assets if a['name'] != '汇总']
        end_month_columns = self.data.get('end_month_columns', [])
        summary = self.data.get('summary', {})

        if not (raw_assets and end_month_columns):
            return

        last_month_column = end_month_columns[-1]
        total_value = summary['all_data'].get(last_month_column, 0) if summary else 0
        if total_value <= 0:
            return

        # 计算各资产占比
        asset_allocations = [
            {
                'name': a['name'],
                'allocation': (a['all_data'].get(last_month_column, 0) / total_value) if total_value > 0 else 0,
                'value': a['all_data'].get(last_month_column, 0),
            }
            for a in raw_assets
        ]
        if not asset_allocations:
            return

        max_allocation = max(asset_allocations, key=lambda x: x['allocation'])
        if max_allocation['allocation'] > 0.6:
            self._emit(
                '资产配置', 'warning',
                '资产集中度过高',
                f'{max_allocation["name"]}占总资产的{max_allocation["allocation"]:.2%}，建议考虑分散投资以降低风险。',
            )
        elif max_allocation['allocation'] < 0.3:
            self._emit(
                '资产配置', 'positive',
                '资产配置较为分散',
                f'各类资产配置相对均衡，最大占比资产为{max_allocation["name"]}，占比{max_allocation["allocation"]:.2%}。',
            )

    def _insight_recent_return(self):
        """3. 收益表现洞察（近 3 月平均月收益率）"""
        monthly_returns = self.data.get('monthly_returns', [])
        if not (monthly_returns and len(monthly_returns) >= 3):
            return

        recent_returns = [r['return_rate'] for r in monthly_returns[-3:]]
        avg_recent_return = sum(recent_returns) / len(recent_returns) if recent_returns else 0

        if avg_recent_return > 1:
            self._emit(
                '收益表现', 'positive',
                '近期收益表现良好',
                f'近三个月平均月收益率为{avg_recent_return:.2f}%，表现优秀。',
            )
        elif avg_recent_return < 0:
            self._emit(
                '收益表现', 'negative',
                '近期收益为负',
                f'近三个月平均月收益率为{avg_recent_return:.2f}%，建议检查投资组合。',
            )
        else:
            self._emit(
                '收益表现', 'neutral',
                '近期收益平稳',
                f'近三个月平均月收益率为{avg_recent_return:.2f}%，收益较为稳定。',
            )

    def _insight_volatility(self):
        """4. 波动性洞察（≥6 个月样本时的总体标准差）"""
        monthly_returns = self.data.get('monthly_returns', [])
        if not (monthly_returns and len(monthly_returns) >= 6):
            return

        returns = [r['return_rate'] for r in monthly_returns]
        mean = sum(returns) / len(returns)
        std_dev = (sum((r - mean) ** 2 for r in returns) / len(returns)) ** 0.5

        if std_dev > 2:
            self._emit(
                '风险评估', 'caution',
                '收益波动较大',
                f'月收益率标准差为{std_dev:.2f}%，收益波动较大，建议调整资产配置以降低风险。',
            )
        else:
            self._emit(
                '风险评估', 'positive',
                '收益相对稳定',
                f'月收益率标准差为{std_dev:.2f}%，收益波动较小，风险控制良好。',
            )

    def _insight_contribution(self):
        """5. 收益贡献洞察（找出当月收益最大 / 最小贡献者）"""
        assets = self.data.get('assets', [])
        raw_assets = [a for a in assets if a['name'] != '汇总']
        monthly_returns = self.data.get('monthly_returns', [])

        if not (raw_assets and len(monthly_returns) > 0):
            return

        last_month = monthly_returns[-1]['month']
        last_month_column = f"{last_month}月末" if last_month else None
        if not last_month_column:
            return

        prev_month = str(int(last_month) - 1).zfill(2) if int(last_month) > 1 else "12"
        prev_month_column = f"{prev_month}月末"
        transfer_column = f"{last_month}转入"
        withdraw_column = f"{last_month}转出"

        asset_returns = []
        for asset in raw_assets:
            if last_month_column not in asset['all_data']:
                continue
            end_value = asset['all_data'].get(last_month_column, 0)
            # 没有上月数据时回退到当月末值（口径与原实现一致）
            start_value = asset['all_data'].get(prev_month_column, end_value)
            transfer = asset['all_data'].get(transfer_column, 0)
            withdraw = asset['all_data'].get(withdraw_column, 0)
            asset_return = end_value - start_value - transfer + withdraw
            last_total_ra = monthly_returns[-1]['return_amount']
            asset_returns.append({
                'name': asset['name'],
                'return': asset_return,
                'contribution': (asset_return / last_total_ra) if last_total_ra != 0 else 0,
            })

        if not asset_returns:
            return

        # 最大正贡献
        max_contributor = max(asset_returns, key=lambda x: x['return'])
        if max_contributor['return'] > 0:
            self._emit(
                '收益结构', 'info',
                '主要收益来源',
                f'{max_contributor["name"]}对{last_month}月收益贡献最大，贡献了{max_contributor["return"]:.2f}元。',
            )

        # 最大亏损来源
        min_contributor = min(asset_returns, key=lambda x: x['return'])
        if min_contributor['return'] < 0:
            self._emit(
                '收益结构', 'warning',
                '主要亏损来源',
                f'{min_contributor["name"]}在{last_month}月亏损最大，亏损了{-min_contributor["return"]:.2f}元。',
            )

    def _insight_actual_return(self):
        """6. 实际收益洞察"""
        if 'actual_return' not in self.data or self.data['actual_return'] is None:
            return

        actual_return = self.data['actual_return']
        if actual_return > 0:
            self._emit(
                '实际收益', 'positive',
                '实际收益为正',
                f'考虑所有转入转出后，实际收益为{actual_return:.2f}元，表现良好。',
            )
        elif actual_return < 0:
            self._emit(
                '实际收益', 'negative',
                '实际收益为负',
                f'考虑所有转入转出后，实际亏损为{-actual_return:.2f}元，建议调整投资策略。',
            )
        else:
            self._emit(
                '实际收益', 'neutral',
                '实际收益持平',
                f'考虑所有转入转出后，实际收益基本持平。',
            )


# ============================================================================
# Excel 处理流水线 —— 内部辅助函数
# ============================================================================


def _load_workbook(file_path):
    """读取 Excel 的最后一个 sheet，返回 (df, sheet_name)。"""
    excel_file = pd.ExcelFile(file_path)
    sheet_names = excel_file.sheet_names
    last_sheet_name = sheet_names[-1]
    df = pd.read_excel(
        file_path,
        sheet_name=last_sheet_name,
        header=[0, 1],   # 第一、二行作为多级列标签
        index_col=0,     # 第一列作为行标签（资产类别）
    )
    return df, last_sheet_name


def _flatten_multi_header(df):
    """把多级表头 (一级, 二级) 合并为 "一级-二级" 字符串列名。原地修改 df。"""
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


def _clean_numeric_columns(df):
    """清洗数值列（$ , %），转 numeric，失败列强制 0。原地修改 df。"""
    for col in df.columns:
        try:
            if df[col].dtype == 'object':
                df[col] = df[col].replace(r'[\$,%]', '', regex=True)
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)
        except Exception as e:
            logger.warning(f"列'{col}'转换警告: {str(e)}")
            df[col] = 0


def _extract_raw_assets(df):
    """遍历行 → 跳过空名与"汇总" → 每行转 {name, all_data:{col: float}}。"""
    raw_assets = []
    for asset_name, row in df.iterrows():
        asset_name_str = str(asset_name).strip()
        if not asset_name_str or asset_name_str == '汇总':
            continue
        asset_info = {'name': asset_name_str, 'all_data': {}}
        for col in df.columns:
            value = row[col].item() if pd.notna(row[col]) else 0.0
            asset_info['all_data'][col] = float(value)
        raw_assets.append(asset_info)
    return raw_assets


def _build_summary(raw_assets, df):
    """按列求和得到汇总行。"""
    summary = {'name': '汇总', 'all_data': {}}
    if len(raw_assets) >= 1:
        for col in df.columns:
            total = sum(asset['all_data'][col] for asset in raw_assets)
            summary['all_data'][col] = round(total, 2)
    return summary


def _classify_columns(df):
    """把 df.columns 按中文关键字分类，返回 (start, end, transfer, withdraw)。"""
    start_month_columns = [col for col in df.columns if '月初' in col]
    end_month_columns = [col for col in df.columns if '月末' in col]
    transfer_columns = [col for col in df.columns if '转入' in col]
    withdraw_columns = [col for col in df.columns if '转出' in col]
    return start_month_columns, end_month_columns, transfer_columns, withdraw_columns


def _make_month_extractor():
    """构造可复用的 extract_month 闭包（依赖 logger）。"""
    def extract_month(column_name):
        # 从列名中提取月份数字
        # 处理类似 "7月末"、"7月-月末"、"7月转入" 等格式
        try:
            if '月末' in column_name:
                month_part = column_name.split('月末')[0]
            elif '转入' in column_name:
                month_part = column_name.split('转入')[0]
            elif '转出' in column_name:
                month_part = column_name.split('转出')[0]
            else:
                month_part = column_name
            month_digits = ''.join(filter(str.isdigit, month_part))
            if month_digits:
                return int(month_digits)
            logger.warning(f"无法从列名 '{column_name}' 中提取月份")
            return None
        except Exception as e:
            logger.warning(f"提取月份时出错: {str(e)}, 列名: {column_name}")
            return None
    return extract_month


def _collect_months(columns, extract_month):
    """从所有月末/转入/转出列中提取去重、排序的月份列表。"""
    months = []
    for col in columns:
        if ('月末' in col or '转入' in col or '转出' in col):
            month = extract_month(col)
            if month is not None:
                months.append(str(month).zfill(2))
    return sorted(set(months))


def _build_month_map(cols, extract_month):
    """把月份字符串 '01'.. → 列名。"""
    month_map = {}
    for col in cols:
        month = extract_month(col)
        if month is not None:
            month_map[str(month).zfill(2)] = col
    return month_map


def _compute_trend_analysis(raw_assets, start_cols, end_cols, transfer_map, withdraw_map):
    """每个资产：growth_rates / overall_growth / is_increasing / trend_strength / total_income。

    total_income / overall_growth 公式（已在上次 bug 修复中改正）：
        net_gain = (last - first) - 累计转入 + 累计转出
    """
    trend_analysis = []
    for asset in raw_assets:
        asset_trend = {
            'name': asset['name'],
            'growth_rates': [],
            'overall_growth': 0,
            'is_increasing': False,
            'trend_strength': 0,
        }

        # 各月之间增长率
        for i in range(1, len(end_cols)):
            prev_value = asset['all_data'][end_cols[i - 1]]
            current_value = asset['all_data'][end_cols[i]]
            if prev_value != 0:
                growth_rate = (current_value - prev_value) / prev_value
                asset_trend['growth_rates'].append(round(growth_rate, 4))
            else:
                asset_trend['growth_rates'].append(0)

        # 总收益额 / 总体增长率
        if len(end_cols) >= 1:
            first_value = asset['all_data'][start_cols[0]]
            last_value = asset['all_data'][end_cols[-1]]

            asset_total_transfer = sum(
                (asset['all_data'].get(col, 0) or 0) for col in transfer_map.values()
            )
            asset_total_withdraw = sum(
                (asset['all_data'].get(col, 0) or 0) for col in withdraw_map.values()
            )

            net_gain = last_value - first_value - asset_total_transfer + asset_total_withdraw
            asset_trend['total_income'] = round(net_gain, 2)

            if first_value != 0:
                asset_trend['overall_growth'] = round(net_gain / first_value, 4)
                asset_trend['is_increasing'] = asset_trend['overall_growth'] > 0

        # 趋势强度：增长率的稳定性
        if asset_trend['growth_rates']:
            growth_std = np.std(asset_trend['growth_rates'])
            asset_trend['trend_strength'] = round(1 - growth_std, 4) if growth_std <= 1 else 0

        trend_analysis.append(asset_trend)
    return trend_analysis


def _compute_return_analysis(raw_assets, columns):
    """若存在"收益率"列：计算均值/最值/稳定性/风险调整后收益。"""
    return_analysis = []
    return_columns = [col for col in columns if '收益率' in col]
    if not return_columns:
        return return_analysis

    for asset in raw_assets:
        asset_return = {
            'name': asset['name'],
            'avg_return': 0,
            'max_return': 0,
            'min_return': 0,
            'return_stability': 0,
            'risk_adjusted_return': 0,
        }
        returns = [asset['all_data'][col] for col in return_columns if asset['all_data'][col] is not None]
        if returns:
            asset_return['avg_return'] = round(np.mean(returns), 4)
            asset_return['max_return'] = round(max(returns), 4)
            asset_return['min_return'] = round(min(returns), 4)
            if len(returns) > 1:
                return_std = np.std(returns)
                asset_return['return_stability'] = round(1 / (1 + return_std), 4) if return_std > 0 else 1
            if asset_return['avg_return'] != 0 and asset_return['return_stability'] != 0:
                asset_return['risk_adjusted_return'] = round(
                    asset_return['avg_return'] * asset_return['return_stability'], 4
                )
        return_analysis.append(asset_return)
    return return_analysis


def _build_monthly_row(month_str, return_amount, return_rate,
                       current_value, start_value, transfer, withdraw):
    """统一构造月度行 dict，消除 4 段重复的字典字面量。"""
    return {
        'month': month_str,
        'return_amount': round(return_amount, 2),
        'return_rate': round(return_rate, 2),
        'current_value': round(current_value, 2),
        'start_value': round(start_value, 2),
        'transfer': round(transfer, 2),
        'withdraw': round(withdraw, 2),
    }


def _resolve_month_start(summary, asset_by_key, end_cols_sorted, start_cols,
                         current_month, extract_month):
    """求当月的"月初值"（即上月末值），同时处理 1 月特例与回退。

    返回 (汇总 start_value, {account_key: start_value})。
    """
    # 上月号字符串：1 月时回退到 "1"（保持与原实现一致：原代码也用 "1"，
    # 后续若找不到列会回退到 start_cols[0]）
    prev_month = str(current_month - 1).zfill(2) if current_month > 1 else "1"
    logger.info(f"调试0207: {current_month} {prev_month}")

    # 查找上月末列
    prev_month_col = None
    for col in end_cols_sorted:
        if extract_month(col) == int(prev_month):
            prev_month_col = col
            break

    logger.info(f"调试111: {prev_month_col}")
    if prev_month_col is None:
        prev_month_col = start_cols[0]

    # 1 月（或回退到月初列）特例：用 start_cols[0] 取初值；
    # 但只有 prev 列是 1 月并且当前不是 2 月时才走这个分支（保留原始判断）
    if (extract_month(prev_month_col) == 1) and (current_month != 2):
        start_value = summary['all_data'].get(start_cols[0], 0)
        logger.info(f"{type(start_value)}")
        start_per_account = {
            acc['key']: (asset_by_key[acc['key']]['all_data'].get(start_cols[0], 0)
                         if asset_by_key[acc['key']] else 0)
            for acc in ACCOUNTS
        }
    else:
        start_value = summary['all_data'].get(prev_month_col, 0)
        start_per_account = {
            acc['key']: (asset_by_key[acc['key']]['all_data'].get(prev_month_col, 0)
                         if asset_by_key[acc['key']] else 0)
            for acc in ACCOUNTS
        }

    logger.info(f"调试0118: {start_value} {extract_month(prev_month_col) == 1}")
    return start_value, start_per_account


def _lookup_flow(month_map, current_month_str, summary, asset_by_key, kind):
    """查找当月转入/转出列对应的汇总与各账户值。

    kind: '转入' | '转出'，仅用于日志。
    """
    total = 0
    per_account = {acc['key']: 0 for acc in ACCOUNTS}
    if current_month_str in month_map:
        col = month_map[current_month_str]
        total = summary['all_data'].get(col, 0)
        for acc in ACCOUNTS:
            a = asset_by_key[acc['key']]
            per_account[acc['key']] = a['all_data'].get(col, 0) if a else 0
    else:
        logger.warning(f"未找到{current_month_str}月{kind}列，使用默认值0")
    return total, per_account


def _compute_monthly_returns(raw_assets, summary, start_cols, end_cols,
                             transfer_map, withdraw_map, extract_month):
    """核心月度循环：返回所有月度相关的状态字典。"""
    end_cols_sorted = sorted(end_cols, key=lambda x: extract_month(x) or 0)
    initial_value = summary['all_data'].get(start_cols[0], 0) if start_cols else 0
    last_value = initial_value
    total_transfer = 0
    total_withdraw = 0
    monthly_returns = []
    monthly_per_account = {acc['key']: [] for acc in ACCOUNTS}

    # 一次性查找资产对象，消除重复 next(...) 调用
    asset_by_key = {
        acc['key']: next((a for a in raw_assets if a['name'] == acc['cn_name']), None)
        for acc in ACCOUNTS
    }
    initial_per_account = {
        acc['key']: (asset_by_key[acc['key']]['all_data'].get(start_cols[0], 0)
                     if asset_by_key[acc['key']] and start_cols else 0)
        for acc in ACCOUNTS
    }

    for current_month_col in end_cols_sorted:
        current_month = extract_month(current_month_col)
        if current_month is None:
            logger.warning(f"跳过无法解析的月份列: {current_month_col}")
            continue
        current_month_str = str(current_month).zfill(2)

        # 月末值
        end_value = summary['all_data'].get(current_month_col, 0)
        end_per_account = {
            acc['key']: (asset_by_key[acc['key']]['all_data'].get(current_month_col, 0)
                         if asset_by_key[acc['key']] else 0)
            for acc in ACCOUNTS
        }

        # 月初值（含 1 月特例与回退）
        start_value, start_per_account = _resolve_month_start(
            summary, asset_by_key, end_cols_sorted, start_cols,
            current_month, extract_month,
        )

        # 转入 / 转出
        transfer, transfer_per_account = _lookup_flow(
            transfer_map, current_month_str, summary, asset_by_key, kind='转入',
        )
        withdraw, withdraw_per_account = _lookup_flow(
            withdraw_map, current_month_str, summary, asset_by_key, kind='转出',
        )
        total_transfer += transfer
        total_withdraw += withdraw

        # 汇总收益
        return_amount = end_value - start_value - transfer + withdraw
        return_rate = (return_amount / start_value * 100) if start_value != 0 else 0

        # 累积值 / 累积收益（仅用于日志，保留原计算口径）
        cumulative_value = start_value + return_amount + transfer - withdraw
        cumulative_return = cumulative_value - initial_value
        logger.info(
            f"DEBUG0117月份: {current_month_str}, 月末: {end_value}, 月初: {start_value}, "
            f"转入: {transfer}, 转出: {withdraw}, 收益: {return_amount}, 累积收益: {cumulative_return}"
        )
        logger.info(
            f"月份: {current_month_str}, 月末: {end_value}, 月初: {start_value}, "
            f"转入: {transfer}, 转出: {withdraw}, 收益: {return_amount}, 累积收益: {cumulative_return}"
        )

        monthly_returns.append(_build_monthly_row(
            current_month_str, return_amount, return_rate, end_value,
            start_value, transfer, withdraw,
        ))

        # 各账户收益（ACCOUNTS 驱动 —— 同时修复历史 fund_return_rate 分母 bug）
        for acc in ACCOUNTS:
            k = acc['key']
            sv = start_per_account[k]
            ra = end_per_account[k] - sv - transfer_per_account[k] + withdraw_per_account[k]
            rr = (ra / sv * 100) if sv != 0 else 0   # 分母统一用 start_value
            monthly_per_account[k].append(_build_monthly_row(
                current_month_str, ra, rr, end_per_account[k],
                sv, transfer_per_account[k], withdraw_per_account[k],
            ))

        last_value = end_value

    # 全期收益汇总
    total_return_amount = last_value - initial_value - total_transfer + total_withdraw
    total_return = round((total_return_amount / initial_value) * 100, 2) if initial_value != 0 else 0

    return {
        'monthly_returns': monthly_returns,
        'monthly_per_account': monthly_per_account,
        'initial_per_account': initial_per_account,
        'initial_value': initial_value,
        'last_value': last_value,
        'total_transfer': total_transfer,
        'total_withdraw': total_withdraw,
        'total_return': total_return,
        'total_return_amount': total_return_amount,
        'end_cols_sorted': end_cols_sorted,
    }


def _build_contribution(monthly_state):
    """构造各账户月度收益贡献饼图数据。

    输出字段（模板硬约束）：{month, fund, cmc, eastmoney, total}
    """
    monthly_returns = monthly_state['monthly_returns']
    monthly_per_account = monthly_state['monthly_per_account']
    contribution = []
    for i, row in enumerate(monthly_returns):
        item = {'month': row['month'], 'total': row['return_amount']}
        for acc in ACCOUNTS:
            series = monthly_per_account[acc['key']]
            item[acc['key']] = round(series[i]['return_amount'], 2) if i < len(series) else 0
        contribution.append(item)
    return contribution


def _build_asset_distribution(raw_assets, summary, end_cols_sorted):
    """末月各资产占比（用于饼图）。"""
    distribution = []
    if not (raw_assets and end_cols_sorted):
        return distribution
    last_month_column = end_cols_sorted[-1]
    total_value = summary['all_data'].get(last_month_column, 0)
    if total_value <= 0:
        return distribution
    for asset in raw_assets:
        value = asset['all_data'].get(last_month_column, 0)
        if value > 0:
            distribution.append({
                'name': asset['name'],
                'value': value,
                'percentage': round(value / total_value * 100, 2),
            })
    return distribution


def _compute_actual_return(monthly_state):
    """实际收益 = last_value - initial_value - total_transfer + total_withdraw。

    显式从 monthly_state 取值，不再依赖 `'last_value' in locals()`。
    """
    return (
        monthly_state['last_value']
        - monthly_state['initial_value']
        - monthly_state['total_transfer']
        + monthly_state['total_withdraw']
    )


def _empty_payload():
    """异常分支兜底的 data 结构（字段与正常路径对齐，前端不会破图）。"""
    payload = {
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
        'cumulative_returns': [],
        'total_return': 0,
        'initial_value': 0,
        'last_value': 0,
        'total_transfer': 0,
        'total_withdraw': 0,
        'total_return_amount': 0,
        'actual_return': 0,
        'asset_distribution': [],
        'monthly_return_contribution': [],
    }
    for acc in ACCOUNTS:
        payload[acc['payload_key']] = []
        payload[acc['initial_key']] = 0
    return payload


def _compose_payload(df, raw_assets, summary, months, end_cols,
                     trend_analysis, return_analysis,
                     monthly_state, monthly_return_contribution,
                     actual_return, asset_distribution):
    """组装最终 data 字典（前端契约）。"""
    data = {
        'assets': raw_assets + [summary],   # 含汇总行
        'summary': summary,
        'months': months,
        'end_month_columns': monthly_state.get('end_cols_sorted') or end_cols,
        'columns': df.columns.tolist(),
        'last_updated': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'trend_analysis': trend_analysis,
        'return_analysis': return_analysis,
        'monthly_returns': monthly_state['monthly_returns'],
        'cumulative_returns': [],            # 历史字段：前端引用为空也安全
        'total_return': monthly_state['total_return'],
        'initial_value': monthly_state['initial_value'],
        'last_value': monthly_state['last_value'],
        'total_transfer': round(monthly_state['total_transfer'], 2),
        'total_withdraw': round(monthly_state['total_withdraw'], 2),
        'total_return_amount': round(monthly_state['total_return_amount'], 2),
        'actual_return': round(actual_return, 2),
        'asset_distribution': asset_distribution,
        'monthly_return_contribution': monthly_return_contribution,
    }
    # ACCOUNTS 驱动写出三个账户字段（模板硬约束 key 不可改）
    for acc in ACCOUNTS:
        data[acc['payload_key']] = monthly_state['monthly_per_account'][acc['key']]
        data[acc['initial_key']] = monthly_state['initial_per_account'][acc['key']]

    if not data['end_month_columns']:
        logger.warning("未找到有效的月末列数据")
        data['end_month_columns'] = []
    return data


# ============================================================================
# 核心入口：process_excel —— 外部签名保持不变 (file_path) -> (data, error)
# ============================================================================

def process_excel(file_path):
    try:
        # ----- Step 1: 读 Excel -----
        df, last_sheet_name = _load_workbook(file_path)
        if df.empty:
            return None, f"工作表'{last_sheet_name}'为空"
        _flatten_multi_header(df)
        _clean_numeric_columns(df)

        # ----- Step 2: 提取资产 + 列分类 -----
        raw_assets = _extract_raw_assets(df)
        summary = _build_summary(raw_assets, df)
        start_cols, end_cols, transfer_cols, withdraw_cols = _classify_columns(df)

        extract_month = _make_month_extractor()
        months = _collect_months(df.columns, extract_month)
        transfer_map = _build_month_map(transfer_cols, extract_month)
        withdraw_map = _build_month_map(withdraw_cols, extract_month)

        # ----- Step 3: 趋势分析 / 收益率分析 -----
        trend_analysis = _compute_trend_analysis(
            raw_assets, start_cols, end_cols, transfer_map, withdraw_map,
        )
        return_analysis = _compute_return_analysis(raw_assets, df.columns)

        # ----- Step 4: 月度循环（ACCOUNTS 驱动） -----
        if len(end_cols) >= 1:
            monthly_state = _compute_monthly_returns(
                raw_assets, summary, start_cols, end_cols,
                transfer_map, withdraw_map, extract_month,
            )
        else:
            # 没有月末列时，返回与正常路径同形的空状态
            monthly_state = {
                'monthly_returns': [],
                'monthly_per_account': {acc['key']: [] for acc in ACCOUNTS},
                'initial_per_account': {acc['key']: 0 for acc in ACCOUNTS},
                'initial_value': 0,
                'last_value': 0,
                'total_transfer': 0,
                'total_withdraw': 0,
                'total_return': 0,
                'total_return_amount': 0,
                'end_cols_sorted': end_cols,
            }

        # ----- Step 5: 衍生数据 -----
        monthly_return_contribution = _build_contribution(monthly_state)
        actual_return = _compute_actual_return(monthly_state)
        asset_distribution = _build_asset_distribution(
            raw_assets, summary, monthly_state['end_cols_sorted'],
        )

        # ----- Step 6: 组装 payload -----
        data = _compose_payload(
            df, raw_assets, summary, months, end_cols,
            trend_analysis, return_analysis,
            monthly_state, monthly_return_contribution,
            actual_return, asset_distribution,
        )

        # ----- Step 7: 智能洞察 -----
        data['insights'] = FinancialAnalyzer(data).generate_insights()
        return data, None

    except Exception as e:
        logger.error(f"数据处理错误: {str(e)}")
        return _empty_payload(), f"处理数据失败: {str(e)}"


# ============================================================================
# 路由
# ============================================================================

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

            return render_template(
                'data_view.html',
                data=data,
                filename=filename,
                sh_index_data=sh_index_data,
                hs300_index_data=hs300_index_data,
            )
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
