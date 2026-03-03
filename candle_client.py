"""서버 API 캔들 다운로드 모듈"""

import pandas as pd
import requests
from datetime import datetime


class CandleClient:
    def __init__(self, base_url: str, timeout: int = 30):
        self._base_url = base_url.rstrip('/')
        self._timeout = timeout

    def download_minute(self, code: str, tick: int = 1,
                        stop_time: str = None) -> pd.DataFrame:
        """분봉 캔들 다운로드 → DataFrame"""
        if stop_time is None:
            today = datetime.now().strftime("%Y%m%d")
            stop_time = f"{today}000000"

        url = f"{self._base_url}/api/market/candles/minute"
        params = {"code": code, "tick": tick, "stopTime": stop_time}

        resp = requests.get(url, params=params, timeout=self._timeout)
        data = resp.json()

        if not data.get("Success") or not data.get("Data"):
            return pd.DataFrame()

        return self._to_dataframe(data["Data"])

    def download_tick(self, code: str, tick: int = 30, stop_time: str = None) -> pd.DataFrame:
        """틱 캔들 다운로드 -> DataFrame. 서버별 엔드포인트 차이를 흡수한다."""
        if stop_time is None:
            today = datetime.now().strftime("%Y%m%d")
            stop_time = f"{today}000000"

        endpoints = [
            "/api/market/candles/tick",
            "/api/market/candles/ticks",
        ]
        params = {"code": code, "tick": tick, "stopTime": stop_time}

        for ep in endpoints:
            url = f"{self._base_url}{ep}"
            try:
                resp = requests.get(url, params=params, timeout=self._timeout)
                data = resp.json()
            except Exception:
                continue
            if data.get("Success") and data.get("Data"):
                return self._to_dataframe(data["Data"])
        return pd.DataFrame()

    def download_daily(self, code: str, date: str,
                       stop_date: str) -> pd.DataFrame:
        """일봉 캔들 다운로드 → DataFrame"""
        url = f"{self._base_url}/api/market/candles/daily"
        params = {"code": code, "date": date, "stopDate": stop_date}

        resp = requests.get(url, params=params, timeout=self._timeout)
        data = resp.json()

        if not data.get("Success") or not data.get("Data"):
            return pd.DataFrame()

        return self._to_dataframe(data["Data"], time_col='일자',
                                   time_fmt='%Y%m%d')

    @staticmethod
    def _to_dataframe(rows: list, time_col: str = '체결시간',
                      time_fmt: str = '%Y%m%d%H%M%S') -> pd.DataFrame:
        df = pd.DataFrame(rows)

        col_map = {
            time_col: 'datetime',
            '시가': 'open', '고가': 'high', '저가': 'low',
            '현재가': 'close', '거래량': 'volume'
        }
        rename = {k: v for k, v in col_map.items() if k in df.columns}
        df = df.rename(columns=rename)

        for c in ['open', 'high', 'low', 'close', 'volume']:
            if c in df.columns:
                df[c] = pd.to_numeric(
                    df[c].astype(str).str.replace(',', ''),
                    errors='coerce'
                ).abs()

        if 'datetime' in df.columns:
            df['datetime'] = pd.to_datetime(df['datetime'], format=time_fmt)
            df = df.sort_values('datetime').reset_index(drop=True)

        return df
