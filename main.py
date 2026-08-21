import yfinance as yf
import pandas as pd
import os
import smtplib
from email.mime.text import MIMEText
from email.header import Header
from datetime import datetime, timedelta

# 设置缓存目录到当前目录
cache_dir = os.path.join(os.getcwd(), "yfinance_cache")
os.makedirs(cache_dir, exist_ok=True)
yf.set_tz_cache_location(cache_dir)

# 邮箱环境变量（不硬编码，从GitHub Secrets读取）
MAIL_HOST = os.getenv("MAIL_HOST", "smtp.qq.com")
MAIL_USER = os.getenv("MAIL_USER")
MAIL_PASS = os.getenv("MAIL_PASS")
MAIL_RECEIVER = os.getenv("MAIL_RECEIVER")

# 时间
end = datetime.now().strftime("%Y-%m-%d")
start = (datetime.now()-timedelta(days=500)).strftime("%Y-%m-%d")

print(f"请求日期范围: {start} 至 {end}")

# 使用 yfinance 获取 512890 数据（.SS 表示上海交易所）
df = yf.download("512890.SS", start=start, end=end)

# 处理 yfinance 返回的 MultiIndex 列名问题
if isinstance(df.columns, pd.MultiIndex):
    df.columns = df.columns.get_level_values(0)

# 将索引强制命名为 date，避免 Date/Datetime/index 不一致
df = df.rename_axis("date").reset_index()

# 清理无效行（yfinance 可能在区间末尾返回空数据行）
for _col in ("Close", "close"):
    if _col in df.columns:
        df = df[df[_col].notna()].copy()
        break

# 选择需要的列并重命名（兼容不同大小写）
col_map = {c.lower(): c for c in df.columns}
required = ["date", "open", "high", "low", "close", "volume"]
missing = [c for c in required if c not in col_map]
if missing:
    raise KeyError(f"Missing required columns from yfinance result: {missing}. Actual columns: {list(df.columns)}")

df = df[[col_map[c] for c in required]]
df.columns = required

# 格式化日期
df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")

# 添加代码列
df['code'] = 'sh.512890'

# 重新排列列顺序
df = df[['date', 'code', 'open', 'high', 'low', 'close', 'volume']]

print(f"实际返回数据量: {len(df)} 行")
if len(df) > 0:
    print(f"数据日期范围: {df['date'].iloc[0]} 至 {df['date'].iloc[-1]}")

# 转换数据类型
df["close"] = df["close"].astype(float)
df["high"] = df["high"].astype(float)

# 检查数据量
data_length = len(df)
print(f"获取到 {data_length} 天的历史数据")

# 根据数据量计算可用的均线
df["MA5"] = df["close"].rolling(5).mean()
df["MA10"] = df["close"].rolling(10).mean()
df["MA20"] = df["close"].rolling(20).mean()

if data_length >= 60:
    df["MA60"] = df["close"].rolling(60).mean()
else:
    df["MA60"] = None

if data_length >= 120:
    df["MA120"] = df["close"].rolling(120).mean()
else:
    df["MA120"] = None

if data_length >= 250:
    df["MA250"] = df["close"].rolling(250).mean()
else:
    df["MA250"] = None

if data_length >= 400:
    df["MA400"] = df["close"].rolling(400).mean()
else:
    df["MA400"] = None

# 获取最新一日数据
latest_row = df.iloc[-1]
latest_close = latest_row["close"]
latest_date = latest_row["date"]

# 计算近一年高点和回撤
high_max = df["high"].tail(250).max()
drawback_from_high = abs((latest_close - high_max) / high_max) * 100

# 输出结果
print("=" * 60)
print(f"红利低波512890分析报告 - {latest_date}")
print("=" * 60)
print(f"最新收盘价: {latest_close:.4f}")
print(f"\n近一年高点: {high_max:.4f}")
print(f"距离最高价回撤: {drawback_from_high:.2f}%")
print(f"\n均线分析:")

# 计算并输出各均线分析
mas = []
if pd.notna(latest_row["MA5"]):
    ma5_diff = latest_close - latest_row["MA5"]
    ma5_drawback = ((latest_close - latest_row["MA5"]) / latest_row["MA5"]) * 100
    mas.append(("MA5", latest_row["MA5"], ma5_diff, ma5_drawback))

if pd.notna(latest_row["MA10"]):
    ma10_diff = latest_close - latest_row["MA10"]
    ma10_drawback = ((latest_close - latest_row["MA10"]) / latest_row["MA10"]) * 100
    mas.append(("MA10", latest_row["MA10"], ma10_diff, ma10_drawback))

if pd.notna(latest_row["MA20"]):
    ma20_diff = latest_close - latest_row["MA20"]
    ma20_drawback = ((latest_close - latest_row["MA20"]) / latest_row["MA20"]) * 100
    mas.append(("MA20", latest_row["MA20"], ma20_diff, ma20_drawback))

if pd.notna(latest_row["MA60"]):
    ma60_diff = latest_close - latest_row["MA60"]
    ma60_drawback = ((latest_close - latest_row["MA60"]) / latest_row["MA60"]) * 100
    mas.append(("MA60", latest_row["MA60"], ma60_diff, ma60_drawback))

if pd.notna(latest_row["MA120"]):
    ma120_diff = latest_close - latest_row["MA120"]
    ma120_drawback = ((latest_close - latest_row["MA120"]) / latest_row["MA120"]) * 100
    mas.append(("MA120", latest_row["MA120"], ma120_diff, ma120_drawback))

if pd.notna(latest_row["MA250"]):
    ma250_diff = latest_close - latest_row["MA250"]
    ma250_drawback = ((latest_close - latest_row["MA250"]) / latest_row["MA250"]) * 100
    mas.append(("MA250", latest_row["MA250"], ma250_diff, ma250_drawback))

if pd.notna(latest_row["MA400"]):
    ma400_diff = latest_close - latest_row["MA400"]
    ma400_drawback = ((latest_close - latest_row["MA400"]) / latest_row["MA400"]) * 100
    mas.append(("MA400", latest_row["MA400"], ma400_diff, ma400_drawback))

for ma_name, ma_value, diff, drawback in mas:
    print(f"{ma_name}: {ma_value:.4f} | 差额: {diff:.4f} | 偏离: {drawback:.2f}%")

print("=" * 60)

# 保存到CSV
df.to_csv("512890_data.csv", index=False, encoding="utf-8-sig")

# 保存分析结果到文本文件
with open("512890_analysis.txt", "w", encoding="utf-8") as f:
    f.write("=" * 60 + "\n")
    f.write(f"红利低波512890分析报告 - {latest_date}\n")
    f.write("=" * 60 + "\n")
    f.write(f"最新收盘价: {latest_close:.4f}\n")
    f.write(f"\n近一年高点: {high_max:.4f}\n")
    f.write(f"距离最高价回撤: {drawback_from_high:.2f}%\n")
    f.write(f"\n均线分析:\n")
    
    for ma_name, ma_value, diff, drawback in mas:
        f.write(f"{ma_name}: {ma_value:.4f} | 差额: {diff:.4f} | 偏离: {drawback:.2f}%\n")
    
    f.write("=" * 60 + "\n")

print("分析结果已保存到 512890_analysis.txt")


# 发送邮件函数
def send_email(subject, content):
    if not all([MAIL_USER, MAIL_PASS, MAIL_RECEIVER]):
        print("未配置邮箱信息，跳过邮件发送")
        return False
    try:
        msg = MIMEText(content, 'plain', 'utf-8')
        # 修复 QQ 邮箱报错：From 头需要正确编码
        from_header = Header("红利低波512890策略", 'utf-8')
        from_header.append(f"<{MAIL_USER}>", 'ascii')
        msg['From'] = from_header
        msg['To'] = MAIL_RECEIVER
        msg['Subject'] = Header(subject, 'utf-8')

        server = smtplib.SMTP_SSL(MAIL_HOST, 465)
        server.login(MAIL_USER, MAIL_PASS)
        server.sendmail(MAIL_USER, MAIL_RECEIVER.split(','), msg.as_string())
        server.quit()
        print("✅ 邮件发送成功")
        return True
    except Exception as e:
        print(f"❌ 邮件发送失败: {e}")
        return False


# 构造邮件内容
email_content = f"""红利低波512890 分析报告

数据日期：{latest_date}
最新收盘价：{latest_close:.4f}
近一年高点：{high_max:.4f}
距离最高价回撤：{drawback_from_high:.2f}%

均线分析：
"""

for ma_name, ma_value, diff, drawback in mas:
    email_content += f"{ma_name}: {ma_value:.4f} | 差额: {diff:.4f} | 偏离: {drawback:.2f}%\n"

email_content += "\n系统自动发送"

# 发送邮件
email_title = f"【512890分析】回撤 {drawback_from_high:.2f}%"
send_email(email_title, email_content)