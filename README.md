# 红利低波512890 ETF 自动分析工具

![GitHub Actions](https://github.com/yourusername/DLV/actions/workflows/run.yml/badge.svg)
![Python Version](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

## 项目简介

本项目是一个针对 **红利低波512890 ETF** 的自动化分析工具，通过 Python 脚本定期获取基金数据，计算均线指标和回撤百分比，并自动发送分析报告邮件。

**功能亮点：**
- 📊 自动获取 512890 每日行情数据
- 📈 计算 MA5、MA10、MA20、MA60、MA120、MA250 均线
- 📉 分析历史最高价回撤百分比
- 📧 自动发送邮件分析报告
- ⏰ GitHub Actions 工作日定时执行

## 技术栈

- **Python 3.10+** - 核心开发语言
- **yfinance** - Yahoo Finance 数据接口
- **pandas** - 数据处理和分析
- **smtplib** - 邮件发送
- **GitHub Actions** - 自动化定时任务

## 快速开始

### 安装依赖

```bash
pip install yfinance pandas
```

### 本地运行

```bash
# 每日分析 + 邮件（需配置邮箱环境变量）
python main.py

# 策略回测（近 3 年，无需邮箱）
python backtest.py --strategy ma60   # MA60 趋势（默认）
python backtest.py --strategy dca    # 每月定投
python backtest.py --strategy all    # 全部策略
```

### 策略回测

[`backtest.py`](backtest.py) 对 **512890** 支持多种策略（近 3 年、复权价）：

| 策略 | 规则 | 输出文件 |
|------|------|----------|
| **MA60 趋势** `--strategy ma60` | 昨日收盘 > 昨日 MA60 则持有，否则空仓 | `backtest_report_ma60.txt`、`backtest_trades_ma60.csv` |
| **每月定投** `--strategy dca` | 每月首个交易日投入固定金额（默认 1000 元） | `backtest_report.txt`、`backtest_trades.csv` |

两种策略均以 **相同资金规模** 对比「一次性买入持有」基准（MA60 的初始资金 = 同期定投总投入）。

可在 `backtest.py` 顶部修改 `MONTHLY_AMOUNT`、`MA_PERIOD`、`BACKTEST_YEARS`。

**局限**：数据来自 Yahoo Finance，未计佣金与滑点；历史回测不代表未来收益。

### 环境变量配置

在运行前需要配置以下环境变量（用于邮件发送）：

| 变量名 | 说明 | 示例 |
|--------|------|------|
| `MAIL_HOST` | SMTP 服务器地址 | `smtp.qq.com` |
| `MAIL_USER` | 发件人邮箱 | `your_email@qq.com` |
| `MAIL_PASS` | 邮箱授权码 | `your_auth_code` |
| `MAIL_RECEIVER` | 收件人邮箱 | `receiver@example.com` |

## 项目结构

```
DLV/
├── .github/
│   └── workflows/
│       └── run.yml          # GitHub Actions 工作流配置
├── main.py                  # 主程序入口（每日分析 + 邮件）
├── backtest.py              # 每月定投回测
├── plan.md                  # 项目计划文档
├── 512890_data.csv          # 历史数据文件（自动生成）
├── 512890_analysis.txt      # 分析报告（自动生成）
├── backtest_report.txt      # 定投回测报告
├── backtest_trades.csv      # 定投交易明细
├── backtest_report_ma60.txt # MA60 趋势回测报告
├── backtest_trades_ma60.csv # MA60 买卖明细
├── yfinance_cache/          # yfinance 缓存目录
└── README.md                # 项目说明文档
```

## 功能说明

### 数据获取
- 使用 yfinance 获取上海交易所 512890.SS 的历史行情数据
- 默认获取最近 500 天的日K线数据

### 均线计算
- **MA5** - 5日均线
- **MA10** - 10日均线
- **MA20** - 20日均线
- **MA60** - 60日均线
- **MA120** - 120日均线
- **MA250** - 250日均线

### 回撤分析
- 计算当前收盘价相对于历史最高价的回撤百分比
- 分析收盘价相对于各均线的差额和回撤

### 邮件报告
- 自动构造包含分析结果的邮件内容
- 支持多个收件人（逗号分隔）
- 使用 SMTP_SSL 安全发送

## GitHub Actions 配置

### Secrets 设置

在 GitHub 仓库的 **Settings > Secrets and variables > Actions** 中添加以下 secrets：

| Secret 名称 | 值 |
|-------------|-----|
| `MAIL_HOST` | SMTP 服务器地址 |
| `MAIL_USER` | 发件人邮箱 |
| `MAIL_PASS` | 邮箱授权码 |
| `MAIL_RECEIVER` | 收件人邮箱 |

### 执行时间

工作流默认配置为 **周一至周五 北京时间 09:40** 自动执行。

如需修改执行时间，编辑 `.github/workflows/run.yml` 中的 cron 表达式：

```yaml
schedule:
  - cron: "40 1 * * 1-5"  # UTC 时间 1:40 = 北京时间 09:40
```

## 使用示例

### 输出示例

```
请求日期范围: 2025-01-12 至 2026-05-27
实际返回数据量: 327 行
数据日期范围: 2025-01-13 至 2026-05-26
获取到 327 天的历史数据
============================================================
红利低波512890分析报告 - 2026-05-26
============================================================
最新收盘价: 1.1560

历史最高价: 1.2480
距离最高价回撤: -7.37%

均线分析:
MA5: 1.1576 | 差额: -0.0016 | 回撤: -0.14%
MA10: 1.1637 | 差额: -0.0077 | 回撤: -0.66%
MA20: 1.1746 | 差额: -0.0185 | 回撤: -1.58%
MA60: 1.1842 | 差额: -0.0282 | 回撤: -2.38%
MA120: 1.1792 | 差额: -0.0232 | 回撤: -1.96%
MA250: 1.1844 | 差额: -0.0284 | 回撤: -2.40%
============================================================
分析结果已保存到 512890_analysis.txt
✅ 邮件发送成功
```

## 注意事项

1. **数据来源**：数据来自 Yahoo Finance，可能存在延迟或偏差
2. **均线计算**：需要足够的历史数据才能计算长期均线（如 MA120 需要 120 天数据）
3. **邮件配置**：QQ 邮箱需要开启 SMTP 服务并获取授权码
4. **工作日执行**：工作流仅在周一至周五执行，避免周末无数据时运行

## 贡献指南

欢迎提交 Issue 和 Pull Request！

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 打开 Pull Request

## 许可证

本项目采用 MIT 许可证，详见 [LICENSE](LICENSE) 文件。

## 联系方式

如有问题或建议，欢迎通过以下方式联系：
- GitHub Issues: [提交问题](https://github.com/yourusername/DLV/issues)

---

⭐ 如果这个项目对你有帮助，请给个 Star！

# 红利低波 #512890 #ETF分析 #Python #量化投资 #GitHubActions