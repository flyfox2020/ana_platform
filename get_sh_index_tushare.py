import tushare as ts

# 获取上证指数最新数据
try:
    # 尝试使用ts.get_realtime_quotes获取实时数据
    realtime_data = ts.get_realtime_quotes('sh')
    if not realtime_data.empty:
        # 提取数据
        name = realtime_data.iloc[0]['name']
        price = float(realtime_data.iloc[0]['price'])
        pre_close = float(realtime_data.iloc[0]['pre_close'])
        
        # 计算涨跌幅
        change_rate = ((price - pre_close) / pre_close) * 100
        
        # 打印结果
        print(f"{name}最新点数: {price:.4f}")
        print(f"涨跌幅: {change_rate:.4f}%")
    else:
        print("未找到上证指数实时数据")
except Exception as e:
    print(f"获取数据失败: {e}")
