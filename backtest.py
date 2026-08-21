"""512890 策略回测：每月定投、MA60 趋势等。"""

import argparse
import os
from datetime import datetime, timedelta

import pandas as pd
import yfinance as yf

# ---------- 可配置参数 ----------
TICKER = "512890.SS"
BACKTEST_YEARS = 3
MONTHLY_AMOUNT = 1000  # 元（定投策略）
MA_PERIOD = 60  # MA60 趋势策略均线周期
MA_BAND = 0.05  # MA60 区间策略：偏离均线的买卖阈值

cache_dir = os.path.join(os.getcwd(), "yfinance_cache")
os.makedirs(cache_dir, exist_ok=True)
yf.set_tz_cache_location(cache_dir)

DISCLAIMER = [
    "说明:",
    "- 数据来源 Yahoo Finance，未计交易佣金与滑点",
    "- 复权价近似含分红再投资，与真实账户可能有偏差",
    "- 历史回测不代表未来收益，不构成投资建议",
]


def fetch_data(years: int = BACKTEST_YEARS) -> pd.DataFrame:
    """拉取日线，优先使用复权收盘价。"""
    end = datetime.now().strftime("%Y-%m-%d")
    start = (datetime.now() - timedelta(days=years * 365 + 30)).strftime("%Y-%m-%d")

    raw = yf.download(TICKER, start=start, end=end)
    if raw.empty:
        raise ValueError(f"未获取到 {TICKER} 数据")

    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)

    df = raw.rename_axis("date").reset_index()
    col_map = {c.lower(): c for c in df.columns}

    if "adj close" in col_map:
        price_col = col_map["adj close"]
    elif "close" in col_map:
        price_col = col_map["close"]
    else:
        raise KeyError(f"缺少价格列，实际列: {list(df.columns)}")

    date_col = col_map.get("date", col_map.get("datetime", "Date"))
    df = df[[date_col, price_col]].copy()
    df.columns = ["date", "price"]
    df["date"] = pd.to_datetime(df["date"])
    df["price"] = pd.to_numeric(df["price"], errors="coerce")
    df = df.dropna(subset=["price"]).sort_values("date").reset_index(drop=True)

    if len(df) < MA_PERIOD + 5:
        raise ValueError(f"数据不足（仅 {len(df)} 行），请检查网络或标的代码")

    return df


def _first_trading_days_per_month(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["year_month"] = df["date"].dt.to_period("M")
    return df.groupby("year_month", as_index=False).first()


def run_dca_backtest(df: pd.DataFrame, monthly_amount: float = MONTHLY_AMOUNT) -> dict:
    """每月首个交易日定投。"""
    month_starts = _first_trading_days_per_month(df)

    trades = []
    cum_shares = 0.0
    total_invested = 0.0
    trade_dates = []

    for _, row in month_starts.iterrows():
        price = row["price"]
        bought = monthly_amount / price
        cum_shares += bought
        total_invested += monthly_amount
        d = row["date"]
        trade_dates.append(d)
        trades.append(
            {
                "date": d.strftime("%Y-%m-%d"),
                "price": round(price, 4),
                "amount": monthly_amount,
                "shares": round(bought, 4),
                "cumulative_shares": round(cum_shares, 4),
                "cumulative_invested": round(total_invested, 2),
            }
        )

    shares_timeline = []
    ti = 0
    running_shares = 0.0
    for d in df["date"]:
        while ti < len(trade_dates) and trade_dates[ti] <= d:
            running_shares += monthly_amount / df.loc[df["date"] == trade_dates[ti], "price"].iloc[0]
            ti += 1
        shares_timeline.append(running_shares)

    equity_df = df[["date", "price"]].copy()
    equity_df["shares"] = shares_timeline
    equity_df["invested"] = equity_df["date"].apply(
        lambda d: sum(monthly_amount for td in trade_dates if td <= d)
    )
    equity_df["value"] = equity_df["shares"] * equity_df["price"]

    return {
        "name": "每月定投",
        "trades": pd.DataFrame(trades),
        "equity": equity_df,
        "total_invested": total_invested,
        "final_value": equity_df["value"].iloc[-1],
    }


def run_ma60_backtest(df: pd.DataFrame, initial_capital: float) -> dict:
    """
    MA60 区间策略：当日价格低于 MA60 的 5% 买入，高于 MA60 的 5% 卖出，中间持有。
    """
    work = df[["date", "price"]].copy()
    work["ma"] = work["price"].rolling(MA_PERIOD).mean()

    cash = initial_capital
    shares = 0.0
    trades = []
    values = []
    positions = []

    for _, row in work.iterrows():
        price = row["price"]
        ma = row["ma"]

        if pd.isna(ma):
            values.append(cash + shares * price)
            positions.append(1 if shares > 0 else 0)
            continue

        if shares == 0 and price < ma * (1 - MA_BAND):
            shares = cash / price
            trades.append(
                {
                    "date": row["date"].strftime("%Y-%m-%d"),
                    "action": "buy",
                    "price": round(price, 4),
                    "shares": round(shares, 4),
                    "amount": round(cash, 2),
                }
            )
            cash = 0.0
        elif shares > 0 and price > ma * (1 + MA_BAND):
            cash = shares * price
            trades.append(
                {
                    "date": row["date"].strftime("%Y-%m-%d"),
                    "action": "sell",
                    "price": round(price, 4),
                    "shares": round(shares, 4),
                    "amount": round(cash, 2),
                }
            )
            shares = 0.0

        values.append(cash + shares * price)
        positions.append(1 if shares > 0 else 0)

    equity_df = work.copy()
    equity_df["value"] = values
    equity_df["position"] = positions
    equity_df["invested"] = initial_capital

    return {
        "name": f"MA{MA_PERIOD} 区间",
        "trades": pd.DataFrame(trades),
        "equity": equity_df,
        "total_invested": initial_capital,
        "final_value": values[-1],
        "trade_count": len(trades),
        "days_in_market": sum(positions),
    }


def run_lump_sum_benchmark(df: pd.DataFrame, total_invested: float) -> dict:
    """回测首日一次性投入相同总金额，持有至末日。"""
    first_price = df["price"].iloc[0]
    shares = total_invested / first_price

    equity_df = df[["date", "price"]].copy()
    equity_df["value"] = shares * equity_df["price"]
    equity_df["invested"] = total_invested

    return {
        "equity": equity_df,
        "total_invested": total_invested,
        "final_value": equity_df["value"].iloc[-1],
    }


def calc_metrics(total_invested: float, final_value: float, equity: pd.DataFrame, start_date, end_date) -> dict:
    if total_invested <= 0:
        raise ValueError("总投入必须大于 0")

    total_return = (final_value - total_invested) / total_invested
    days = (end_date - start_date).days
    years = max(days / 365.25, 1 / 365.25)
    cagr = (final_value / total_invested) ** (1 / years) - 1

    values = equity["value"].astype(float)
    running_max = values.cummax()
    drawdown = (values - running_max) / running_max.replace(0, pd.NA)
    max_drawdown = drawdown.min()
    if pd.isna(max_drawdown):
        max_drawdown = 0.0

    return {
        "total_return_pct": total_return * 100,
        "cagr_pct": cagr * 100,
        "max_drawdown_pct": max_drawdown * 100,
        "years": years,
    }


def format_dca_report(dca: dict, bench: dict, dca_metrics: dict, bench_metrics: dict, df: pd.DataFrame) -> str:
    start_s = df["date"].iloc[0].strftime("%Y-%m-%d")
    end_s = df["date"].iloc[-1].strftime("%Y-%m-%d")
    excess_return = dca_metrics["total_return_pct"] - bench_metrics["total_return_pct"]

    lines = [
        "=" * 60,
        f"512890 每月定投回测（近{BACKTEST_YEARS}年）",
        "=" * 60,
        f"策略: 每月首个交易日定投 {MONTHLY_AMOUNT:.0f} 元",
        f"标的: {TICKER}（复权价）",
        f"区间: {start_s} ~ {end_s}",
        "",
        f"定投次数: {len(dca['trades'])} 次",
        f"总投入: {dca['total_invested']:.2f} 元",
        f"期末市值: {dca['final_value']:.2f} 元",
        f"总收益率: {dca_metrics['total_return_pct']:.2f}%",
        f"年化收益率: {dca_metrics['cagr_pct']:.2f}%",
        f"最大回撤: {dca_metrics['max_drawdown_pct']:.2f}%",
        "",
        "基准（一次性买入持有，相同总投入）:",
        f"  总投入: {bench['total_invested']:.2f} 元",
        f"  期末市值: {bench['final_value']:.2f} 元",
        f"  总收益率: {bench_metrics['total_return_pct']:.2f}%",
        f"  年化收益率: {bench_metrics['cagr_pct']:.2f}%",
        f"  最大回撤: {bench_metrics['max_drawdown_pct']:.2f}%",
        "",
        f"超额收益（定投 - 基准）: {excess_return:.2f} 个百分点",
        "",
        *DISCLAIMER,
        "=" * 60,
    ]
    return "\n".join(lines)


def format_ma60_report(
    strategy: dict,
    bench: dict,
    strat_metrics: dict,
    bench_metrics: dict,
    df: pd.DataFrame,
    initial_capital: float,
) -> str:
    start_s = df["date"].iloc[0].strftime("%Y-%m-%d")
    end_s = df["date"].iloc[-1].strftime("%Y-%m-%d")
    total_days = len(df)
    in_market_pct = strategy["days_in_market"] / total_days * 100 if total_days else 0
    excess_return = strat_metrics["total_return_pct"] - bench_metrics["total_return_pct"]

    lines = [
        "=" * 60,
        f"512890 MA{MA_PERIOD} 区间策略回测（近{BACKTEST_YEARS}年）",
        "=" * 60,
        f"策略规则: 当日价格 < MA{MA_PERIOD}×{1 - MA_BAND:.2f} 买入；当日价格 > MA{MA_PERIOD}×{1 + MA_BAND:.2f} 卖出",
        f"初始资金: {initial_capital:.2f} 元（与同期定投总投入一致，便于对比）",
        f"标的: {TICKER}（复权价）",
        f"区间: {start_s} ~ {end_s}",
        "",
        f"调仓次数: {strategy['trade_count']} 次",
        f"持仓天数占比: {in_market_pct:.1f}%",
        f"期末市值: {strategy['final_value']:.2f} 元",
        f"总收益率: {strat_metrics['total_return_pct']:.2f}%",
        f"年化收益率: {strat_metrics['cagr_pct']:.2f}%",
        f"最大回撤: {strat_metrics['max_drawdown_pct']:.2f}%",
        "",
        "基准（一次性买入持有，相同初始资金）:",
        f"  期末市值: {bench['final_value']:.2f} 元",
        f"  总收益率: {bench_metrics['total_return_pct']:.2f}%",
        f"  年化收益率: {bench_metrics['cagr_pct']:.2f}%",
        f"  最大回撤: {bench_metrics['max_drawdown_pct']:.2f}%",
        "",
        f"超额收益（MA{MA_PERIOD} - 基准）: {excess_return:.2f} 个百分点",
        "",
        *DISCLAIMER,
        "=" * 60,
    ]
    return "\n".join(lines)


def _save_report(report: str, report_file: str, trades: pd.DataFrame, trades_file: str):
    print(report)
    with open(report_file, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"\n报告已保存: {report_file}")
    if not trades.empty:
        trades.to_csv(trades_file, index=False, encoding="utf-8-sig")
        print(f"交易明细已保存: {trades_file}")
    else:
        print(f"无交易记录，跳过: {trades_file}")


def run_dca(df: pd.DataFrame):
    start_date = df["date"].iloc[0]
    end_date = df["date"].iloc[-1]

    dca = run_dca_backtest(df, MONTHLY_AMOUNT)
    bench = run_lump_sum_benchmark(df, dca["total_invested"])

    dca_metrics = calc_metrics(dca["total_invested"], dca["final_value"], dca["equity"], start_date, end_date)
    bench_metrics = calc_metrics(bench["total_invested"], bench["final_value"], bench["equity"], start_date, end_date)

    report = format_dca_report(dca, bench, dca_metrics, bench_metrics, df)
    _save_report(report, "backtest_report.txt", dca["trades"], "backtest_trades.csv")


def run_ma60(df: pd.DataFrame):
    start_date = df["date"].iloc[0]
    end_date = df["date"].iloc[-1]

    # 用定投总投入作为 MA60 策略初始资金，便于横向对比
    dca_preview = run_dca_backtest(df, MONTHLY_AMOUNT)
    initial_capital = dca_preview["total_invested"]

    strategy = run_ma60_backtest(df, initial_capital)
    bench = run_lump_sum_benchmark(df, initial_capital)

    strat_metrics = calc_metrics(
        strategy["total_invested"], strategy["final_value"], strategy["equity"], start_date, end_date
    )
    bench_metrics = calc_metrics(
        bench["total_invested"], bench["final_value"], bench["equity"], start_date, end_date
    )

    report = format_ma60_report(strategy, bench, strat_metrics, bench_metrics, df, initial_capital)
    _save_report(report, "backtest_report_ma60.txt", strategy["trades"], "backtest_trades_ma60.csv")


def main():
    parser = argparse.ArgumentParser(description="512890 策略回测")
    parser.add_argument(
        "--strategy",
        choices=["dca", "ma60", "all"],
        default="ma60",
        help="dca=每月定投, ma60=MA60趋势, all=全部运行",
    )
    args = parser.parse_args()

    df = fetch_data(BACKTEST_YEARS)

    if args.strategy in ("dca", "all"):
        print("\n>>> 运行：每月定投\n")
        run_dca(df)

    if args.strategy in ("ma60", "all"):
        print("\n>>> 运行：MA60 趋势\n")
        run_ma60(df)


if __name__ == "__main__":
    main()
