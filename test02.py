import yfinance as yf
import pandas as pd
import os
from datetime import datetime, timedelta

# 设置缓存目录到当前目录
cache_dir = os.path.join(os.getcwd(), "yfinance_cache")
os.makedirs(cache_dir, exist_ok=True)
yf.set_tz_cache_location(cache_dir)

# 时间
end = datetime.now().strftime("%Y-%m-%d")
start = (datetime.now()-timedelta(days=500)).strftime("%Y-%m-%d")

print(f"请求日期范围: {start} 至 {end}")

# 使用 yfinance.download 获取数据
df = yf.download("512890.SS", start=start, end=end)

# 重置索引，将日期作为列
df = df.reset_index()

# 选择需要的列并重命名
df = df[['Date', 'Open', 'High', 'Low', 'Close']]
df.columns = ['date', 'open', 'high', 'low', 'close']

# 格式化日期
df['date'] = df['date'].dt.strftime('%Y-%m-%d')

# 添加代码列
df['code'] = 'sh.512890'

# 重新排列列顺序
df = df[['date', 'code', 'open', 'high', 'low', 'close']]

# 检查数据量
data_length = len(df)
print(f"获取到 {data_length} 天的历史数据")

if data_length > 0:
    print(f"数据日期范围: {df['date'].iloc[0]} 至 {df['date'].iloc[-1]}")

# 保存到CSV
df.to_csv("512890_data.csv", index=False, encoding="utf-8-sig")

print("数据已保存到 512890_data.csv")