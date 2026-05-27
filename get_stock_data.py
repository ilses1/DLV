import akshare as ak
import pandas as pd
import time
import logging
from functools import wraps
from typing import Optional, Dict, List, Tuple
from datetime import datetime, timedelta
import json
import os

class Config:
    DEFAULT_SYMBOL = "512890"
    DEFAULT_START_DATE = "20180101"
    DEFAULT_END_DATE = ""
    MAX_RETRIES = 3
    RETRY_DELAY = 2
    OUTPUT_DIR = "data"
    LOG_LEVEL = logging.INFO
    
    MA_PERIODS = [5, 10, 20, 30, 60, 120, 250]
    
    @classmethod
    def setup_logging(cls):
        os.makedirs(cls.OUTPUT_DIR, exist_ok=True)
        logging.basicConfig(
            level=cls.LOG_LEVEL,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(os.path.join(cls.OUTPUT_DIR, 'stock_data.log'), encoding='utf-8'),
                logging.StreamHandler()
            ]
        )
        return logging.getLogger(__name__)

logger = Config.setup_logging()

def retry_on_failure(max_retries: int = Config.MAX_RETRIES, delay: int = Config.RETRY_DELAY):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            last_exception = None
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    last_exception = e
                    logger.warning(f"第 {attempt + 1} 次尝试失败: {type(e).__name__}: {e}")
                    if attempt < max_retries - 1:
                        logger.info(f"等待 {delay} 秒后重试...")
                        time.sleep(delay)
            if last_exception:
                logger.error(f"所有尝试失败: {type(last_exception).__name__}: {last_exception}")
                raise last_exception
            else:
                logger.error("所有尝试失败，但未捕获到异常")
                raise RuntimeError("所有重试尝试均失败")
        return wrapper
    return decorator

class DataValidator:
    @staticmethod
    def validate_dataframe(df: Optional[pd.DataFrame], min_rows: int = 1) -> bool:
        if df is None:
            logger.error("数据为空")
            return False
        if df.empty:
            logger.error("数据框为空")
            return False
        if len(df) < min_rows:
            logger.warning(f"数据量不足，需要至少 {min_rows} 行，实际获得 {len(df)} 行")
            return False
        return True
    
    @staticmethod
    def validate_required_columns(df: pd.DataFrame, required_columns: List[str]) -> bool:
        missing_columns = [col for col in required_columns if col not in df.columns]
        if missing_columns:
            logger.error(f"缺少必要列: {missing_columns}")
            return False
        return True
    
    @staticmethod
    def validate_date_format(date_str: str) -> bool:
        try:
            datetime.strptime(date_str, "%Y%m%d")
            return True
        except ValueError:
            try:
                datetime.strptime(date_str, "%Y-%m-%d")
                return True
            except ValueError:
                logger.error(f"日期格式错误: {date_str}")
                return False

class ETFDataFetcher:
    def __init__(self, symbol: str = Config.DEFAULT_SYMBOL):
        self.symbol = symbol
        self.data_sources = [
            self._try_fund_etf_hist_em,
            self._try_stock_zh_a_hist,
            self._try_fund_etf_hist_sina,
            self._try_with_market_prefix,
            self._try_fund_etf_fund_daily_em
        ]
    
    @retry_on_failure()
    def _try_fund_etf_hist_em(self, start_date: str, end_date: str, symbol: Optional[str] = None) -> Optional[pd.DataFrame]:
        logger.info(f"尝试使用 fund_etf_hist_em 获取 {symbol or self.symbol} 数据...")
        df = ak.fund_etf_hist_em(
            symbol=symbol or self.symbol,
            start_date=start_date,
            end_date=end_date
        )
        if DataValidator.validate_dataframe(df):
            logger.info(f"fund_etf_hist_em 成功获取到 {len(df)} 条数据")
            return self._standardize_columns(df)
        return None
    
    @retry_on_failure()
    def _try_stock_zh_a_hist(self, start_date: str, end_date: str) -> Optional[pd.DataFrame]:
        logger.info(f"尝试使用 stock_zh_a_hist 获取 {self.symbol} 数据...")
        df = ak.stock_zh_a_hist(
            symbol=self.symbol,
            start_date=start_date,
            end_date=end_date,
            adjust="qfq"
        )
        if DataValidator.validate_dataframe(df):
            logger.info(f"stock_zh_a_hist 成功获取到 {len(df)} 条数据")
            return self._standardize_columns(df)
        return None
    
    @retry_on_failure()
    def _try_fund_etf_hist_sina(self, start_date: str, end_date: str) -> Optional[pd.DataFrame]:
        logger.info(f"尝试使用 fund_etf_hist_sina 获取 {self.symbol} 数据...")
        df = ak.fund_etf_hist_sina(symbol=self.symbol)
        if DataValidator.validate_dataframe(df):
            logger.info(f"fund_etf_hist_sina 成功获取到 {len(df)} 条数据")
            return self._standardize_columns(df)
        return None
    
    def _try_with_market_prefix(self, start_date: str, end_date: str) -> Optional[pd.DataFrame]:
        for prefix in ['sh', 'sz']:
            try:
                logger.info(f"尝试使用带市场前缀的代码 {prefix}{self.symbol}...")
                df = self._try_fund_etf_hist_em(start_date, end_date, f"{prefix}{self.symbol}")
                if df is not None:
                    logger.info(f"fund_etf_hist_em ({prefix}{self.symbol}) 成功获取到 {len(df)} 条数据")
                    return df
            except Exception as e:
                logger.warning(f"fund_etf_hist_em ({prefix}{self.symbol}) 接口失败: {type(e).__name__}: {e}")
        return None
    
    def _try_fund_etf_fund_daily_em(self, start_date: str, end_date: str) -> Optional[pd.DataFrame]:
        try:
            logger.info("尝试使用 fund_etf_fund_daily_em 获取单日数据...")
            df = ak.fund_etf_fund_daily_em()
            df = df[df['基金代码'] == self.symbol]
            
            if DataValidator.validate_dataframe(df):
                logger.info(f"fund_etf_fund_daily_em 成功获取到 {len(df)} 条数据（单日数据）")
                today = datetime.now().strftime('%Y-%m-%d')
                
                df = df.rename(columns={
                    '基金代码': '代码',
                    '基金简称': '名称',
                    '类型': '类型',
                })
                
                price_col = [col for col in df.columns if '单位净值' in col]
                if price_col:
                    df = df.rename(columns={price_col[0]: '收盘'})
                    if '增长率' in df.columns:
                        df = df.rename(columns={'增长率': '涨跌幅'})
                    
                    df['日期'] = today
                    df['开盘'] = df['收盘']
                    df['最高'] = df['收盘']
                    df['最低'] = df['收盘']
                    df['成交量'] = 0
                    df['成交额'] = 0
                    
                    return self._standardize_columns(df)
        except Exception as e:
            logger.warning(f"fund_etf_fund_daily_em 接口失败: {type(e).__name__}: {e}")
        return None
    
    def _standardize_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        column_mapping = {
            '日期': '日期',
            'date': '日期',
            '收盘': '收盘',
            'close': '收盘',
            '收盘价': '收盘',
            '开盘': '开盘',
            'open': '开盘',
            '开盘价': '开盘',
            '最高': '最高',
            'high': '最高',
            '最高价': '最高',
            '最低': '最低',
            'low': '最低',
            '最低价': '最低',
            '成交量': '成交量',
            'volume': '成交量',
            '成交额': '成交额',
            'amount': '成交额',
            '涨跌幅': '涨跌幅',
            'change_pct': '涨跌幅',
        }
        
        df = df.rename(columns={k: v for k, v in column_mapping.items() if k in df.columns})
        
        required_columns = ['日期', '收盘']
        if not DataValidator.validate_required_columns(df, required_columns):
            raise ValueError(f"数据缺少必要列: {required_columns}")
        
        if '日期' in df.columns:
            df['日期'] = pd.to_datetime(df['日期'])
        
        numeric_columns = ['收盘', '开盘', '最高', '最低', '成交量', '成交额', '涨跌幅']
        for col in numeric_columns:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')
        
        return df.sort_values('日期').reset_index(drop=True)
    
    def fetch_data(self, start_date: str = Config.DEFAULT_START_DATE, end_date: str = Config.DEFAULT_END_DATE) -> Optional[pd.DataFrame]:
        if not DataValidator.validate_date_format(start_date):
            raise ValueError(f"开始日期格式错误: {start_date}")
        
        if end_date and not DataValidator.validate_date_format(end_date):
            raise ValueError(f"结束日期格式错误: {end_date}")
        
        for data_source in self.data_sources:
            try:
                df = data_source(start_date, end_date)
                if df is not None:
                    logger.info(f"成功获取 {self.symbol} 的数据，共 {len(df)} 条记录")
                    return df
            except Exception as e:
                logger.warning(f"数据源失败: {type(e).__name__}: {e}")
                continue
        
        logger.error(f"所有数据源都无法获取 {self.symbol} 的数据")
        return None

class TechnicalIndicators:
    @staticmethod
    def calculate_moving_averages(df: pd.DataFrame, periods: List[int] = Config.MA_PERIODS) -> pd.DataFrame:
        df_copy = df.copy()
        for period in periods:
            if len(df_copy) >= period:
                df_copy[f'{period}MA'] = df_copy['收盘'].rolling(window=period).mean()
            else:
                logger.warning(f"数据量不足，无法计算 {period} 日移动平均线")
        return df_copy
    
    @staticmethod
    def calculate_rsi(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
        df_copy = df.copy()
        if len(df_copy) < period + 1:
            logger.warning(f"数据量不足，无法计算 RSI（需要至少 {period + 1} 天数据）")
            return df_copy
        
        delta = df_copy['收盘'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
        
        rs = gain / loss
        df_copy['RSI'] = 100 - (100 / (1 + rs))
        return df_copy
    
    @staticmethod
    def calculate_macd(df: pd.DataFrame, fast_period: int = 12, slow_period: int = 26, signal_period: int = 9) -> pd.DataFrame:
        df_copy = df.copy()
        if len(df_copy) < slow_period:
            logger.warning(f"数据量不足，无法计算 MACD（需要至少 {slow_period} 天数据）")
            return df_copy
        
        exp1 = df_copy['收盘'].ewm(span=fast_period, adjust=False).mean()
        exp2 = df_copy['收盘'].ewm(span=slow_period, adjust=False).mean()
        df_copy['MACD'] = exp1 - exp2
        df_copy['MACD_Signal'] = df_copy['MACD'].ewm(span=signal_period, adjust=False).mean()
        df_copy['MACD_Hist'] = df_copy['MACD'] - df_copy['MACD_Signal']
        
        return df_copy
    
    @staticmethod
    def calculate_bollinger_bands(df: pd.DataFrame, period: int = 20, std_dev: int = 2) -> pd.DataFrame:
        df_copy = df.copy()
        if len(df_copy) < period:
            logger.warning(f"数据量不足，无法计算布林带（需要至少 {period} 天数据）")
            return df_copy
        
        df_copy['BB_Middle'] = df_copy['收盘'].rolling(window=period).mean()
        df_copy['BB_Std'] = df_copy['收盘'].rolling(window=period).std()
        df_copy['BB_Upper'] = df_copy['BB_Middle'] + (df_copy['BB_Std'] * std_dev)
        df_copy['BB_Lower'] = df_copy['BB_Middle'] - (df_copy['BB_Std'] * std_dev)
        
        return df_copy
    
    @staticmethod
    def calculate_all_indicators(df: pd.DataFrame) -> pd.DataFrame:
        logger.info("开始计算技术指标...")
        df = TechnicalIndicators.calculate_moving_averages(df)
        df = TechnicalIndicators.calculate_rsi(df)
        df = TechnicalIndicators.calculate_macd(df)
        df = TechnicalIndicators.calculate_bollinger_bands(df)
        logger.info("技术指标计算完成")
        return df

class DataExporter:
    @staticmethod
    def save_to_csv(df: pd.DataFrame, filename: str) -> str:
        os.makedirs(Config.OUTPUT_DIR, exist_ok=True)
        filepath = os.path.join(Config.OUTPUT_DIR, filename)
        df.to_csv(filepath, index=False, encoding='utf-8-sig')
        logger.info(f"数据已保存到 {filepath}")
        return filepath
    
    @staticmethod
    def save_to_json(df: pd.DataFrame, filename: str) -> str:
        os.makedirs(Config.OUTPUT_DIR, exist_ok=True)
        filepath = os.path.join(Config.OUTPUT_DIR, filename)
        df.to_json(filepath, orient='records', force_ascii=False, indent=2)
        logger.info(f"数据已保存到 {filepath}")
        return filepath
    
    @staticmethod
    def save_summary(df: pd.DataFrame, symbol: str) -> Dict:
        summary = {
            'symbol': symbol,
            'data_count': len(df),
            'date_range': {
                'start': df['日期'].min().strftime('%Y-%m-%d'),
                'end': df['日期'].max().strftime('%Y-%m-%d')
            },
            'latest_data': {
                'date': df['日期'].max().strftime('%Y-%m-%d'),
                'close': float(df['收盘'].iloc[-1]),
                'change_pct': float(df['涨跌幅'].iloc[-1]) if '涨跌幅' in df.columns else None
            },
            'statistics': {
                'max_close': float(df['收盘'].max()),
                'min_close': float(df['收盘'].min()),
                'avg_close': float(df['收盘'].mean()),
                'total_volume': float(df['成交量'].sum()) if '成交量' in df.columns else None
            }
        }
        
        summary_file = os.path.join(Config.OUTPUT_DIR, f'{symbol}_summary.json')
        with open(summary_file, 'w', encoding='utf-8') as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        
        logger.info(f"数据摘要已保存到 {summary_file}")
        return summary

def main(symbol: str = Config.DEFAULT_SYMBOL, 
         start_date: str = Config.DEFAULT_START_DATE, 
         end_date: str = Config.DEFAULT_END_DATE):
    logger.info(f"开始获取 {symbol} 数据...")
    
    try:
        fetcher = ETFDataFetcher(symbol)
        df = fetcher.fetch_data(start_date, end_date)
        
        if df is None or df.empty:
            logger.error("未能获取有效数据")
            return None
        
        logger.info(f"成功获取 {len(df)} 条数据")
        
        if len(df) >= 20:
            logger.info("正在计算技术指标...")
            df_with_indicators = TechnicalIndicators.calculate_all_indicators(df)
            
            logger.info("\n最新数据:")
            latest_cols = ['日期', '收盘', '5MA', '20MA', '120MA', 'RSI', 'MACD']
            available_cols = [col for col in latest_cols if col in df_with_indicators.columns]
            print(df_with_indicators[available_cols].tail(10))
            
            DataExporter.save_to_csv(df_with_indicators, f"{symbol}_data.csv")
            DataExporter.save_to_json(df_with_indicators, f"{symbol}_data.json")
            summary = DataExporter.save_summary(df_with_indicators, symbol)
            
            logger.info(f"数据摘要: {summary}")
            return df_with_indicators
        else:
            logger.warning(f"数据量不足，无法计算技术指标（需要至少20天数据，实际获得{len(df)}天）")
            logger.info("获取到的数据:")
            print(df[['日期', '收盘']].tail(10))
            
            DataExporter.save_to_csv(df, f"{symbol}_data.csv")
            return df
            
    except Exception as e:
        logger.error(f"程序执行失败: {type(e).__name__}: {e}")
        raise

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='ETF数据获取和分析工具')
    parser.add_argument('--symbol', type=str, default=Config.DEFAULT_SYMBOL, help='ETF代码')
    parser.add_argument('--start_date', type=str, default=Config.DEFAULT_START_DATE, help='开始日期 (YYYYMMDD)')
    parser.add_argument('--end_date', type=str, default=Config.DEFAULT_END_DATE, help='结束日期 (YYYYMMDD)')
    
    args = parser.parse_args()
    
    main(
        symbol=args.symbol,
        start_date=args.start_date,
        end_date=args.end_date
    )