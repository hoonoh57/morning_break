"""기술적 지표 계산 모듈 (순수 함수, 상태 없음)"""

import numpy as np
import pandas as pd
import math


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Average True Range"""
    h, l, c = df['high'], df['low'], df['close']
    tr = pd.concat([
        h - l,
        (h - c.shift(1)).abs(),
        (l - c.shift(1)).abs()
    ], axis=1).max(axis=1)
    return tr.ewm(span=period, adjust=False).mean()


def supertrend(df: pd.DataFrame, period: int = 14,
               multiplier: float = 3.0) -> pd.DataFrame:
    """
    SuperTrend 계산.
    컬럼 추가: 'supertrend', 'st_direction' (1=상승, -1=하락)
    원본 df를 변경하지 않고 복사본 반환.
    """
    df = df.copy()
    _atr = atr(df, period)
    mid = (df['high'] + df['low']) / 2

    upper = (mid + multiplier * _atr).values
    lower = (mid - multiplier * _atr).values
    close = df['close'].values

    direction = np.ones(len(df), dtype=int)
    st = np.full(len(df), np.nan)

    for i in range(1, len(df)):
        # band 조정
        if lower[i] > lower[i - 1] or close[i - 1] < lower[i - 1]:
            pass
        else:
            lower[i] = lower[i - 1]

        if upper[i] < upper[i - 1] or close[i - 1] > upper[i - 1]:
            pass
        else:
            upper[i] = upper[i - 1]

        # direction
        if direction[i - 1] == 1:
            direction[i] = -1 if close[i] < lower[i] else 1
        else:
            direction[i] = 1 if close[i] > upper[i] else -1

        st[i] = lower[i] if direction[i] == 1 else upper[i]

    df['supertrend'] = st
    df['st_direction'] = direction
    return df


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Wilder's RSI"""
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)

    avg_gain = gain.rolling(window=period, min_periods=period).mean()
    avg_loss = loss.rolling(window=period, min_periods=period).mean()

    for i in range(period, len(series)):
        avg_gain.iloc[i] = (avg_gain.iloc[i - 1] * (period - 1) + gain.iloc[i]) / period
        avg_loss.iloc[i] = (avg_loss.iloc[i - 1] * (period - 1) + loss.iloc[i]) / period

    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def add_day_open(df: pd.DataFrame) -> pd.DataFrame:
    """당일 시가 컬럼 추가"""
    df = df.copy()
    df['date'] = df['datetime'].dt.date
    day_open = df.groupby('date')['open'].first()
    df['day_open'] = df['date'].map(day_open)
    return df


def add_amount(df: pd.DataFrame) -> pd.DataFrame:
    """거래대금 및 이동평균 컬럼 추가"""
    df = df.copy()
    df['amount'] = df['volume'] * (
        df['open'] + df['close'] + df['high'] + df['low']
    ) / 4
    df['volume_ma5'] = df['volume'].rolling(5).mean()
    df['amount_ma5'] = df['amount'].rolling(5).mean()
    df['amount_ma20'] = df['amount'].rolling(20).mean()
    return df


class JMA:
    def __init__(self):
        self._phase: int = 0
        self._power: int = 0

        self.e0: float = float('nan')
        self.e1: float = float('nan')
        self.e2: float = float('nan')
        self.last_jma: float = float('nan')
        self.last_up: float = float('nan')
        self.last_down: float = float('nan')
        self.last_slope: float = float('nan')
        self.previous_results = {}

    def calculate(self, prices: list[float], period: int, phase: int = 50, power: int = 2):
        length = len(prices)
        jma = [0.0] * length
        up = [0.0] * length
        down = [0.0] * length
        slope = [0.0] * length

        key = f"{period}_{phase}_{power}"
        start_index = 0
        if key in self.previous_results:
            cached = self.previous_results[key]
            self.e0, self.e1, self.e2 = cached[0], cached[1], cached[2]
            self.last_jma, self.last_up, self.last_down, self.last_slope = cached[3], cached[4], cached[5], cached[6]
            start_index = cached[7] + 1
        else:
            self.e0 = float('nan')
            self.e1 = 0.0
            self.e2 = 0.0
            self.last_jma = float('nan')
            self.last_up = float('nan')
            self.last_down = float('nan')
            self.last_slope = float('nan')

        for i in range(start_index, length):
            curr = self._calculate_for_index(prices, i, period, phase, power)
            jma[i], up[i], down[i] = curr[0], curr[1], curr[2]

            if i > 0:
                prev_jma = jma[i - 1]
                if prev_jma != 0 and not math.isnan(prev_jma):
                    slope[i] = round((jma[i] / prev_jma - 1) * 100, 1)
                else:
                    slope[i] = 0.0
            else:
                slope[i] = 0.0

            if i > 0:
                if not math.isnan(up[i]) and not math.isnan(down[i - 1]):
                    up[i - 1] = down[i - 1]
                elif not math.isnan(down[i]) and not math.isnan(up[i - 1]):
                    down[i - 1] = up[i - 1]

        self.previous_results[key] = (
            self.e0, self.e1, self.e2,
            self.last_jma, self.last_up, self.last_down, self.last_slope,
            length - 1
        )
        return jma, up, down, slope

    def _calculate_for_index(self, prices: list[float], index: int, period: int, phase: int, power: int):
        if phase < -100:
            phase_ratio = 0.5
        elif phase > 100:
            phase_ratio = 2.5
        else:
            phase_ratio = phase / 100 + 1.5

        beta = 0.45 * (period - 1) / (0.45 * (period - 1) + 2)
        alpha = beta ** power
        src = prices[index]

        if math.isnan(self.e0):
            self.e0 = src
            self.e1 = 0.0
            self.e2 = 0.0
            self.last_jma = src

        self.e0 = (1 - alpha) * src + alpha * self.e0
        self.e1 = (src - self.e0) * (1 - beta) + beta * self.e1
        self.e2 = (self.e0 + phase_ratio * self.e1 - self.last_jma) * ((1 - alpha) ** 2) + (alpha ** 2) * self.e2

        if index < period:
            current_jma = sum(prices[:index + 1]) / (index + 1)
        else:
            current_jma = self._to_digit(self.e2 + self.last_jma, 1)

        if current_jma > self.last_jma:
            up_value = self._to_digit(current_jma, 1)
            down_value = float('nan')
            self.last_up = up_value
        elif current_jma < self.last_jma:
            down_value = self._to_digit(current_jma, 1)
            up_value = float('nan')
            self.last_down = down_value
        else:
            up_value = self._to_digit(current_jma, 1) if not math.isnan(self.last_up) else float('nan')
            down_value = self._to_digit(current_jma, 1) if not math.isnan(self.last_down) else float('nan')

        self.last_jma = current_jma
        return current_jma, up_value, down_value

    @staticmethod
    def _to_digit(value: float, digits: int) -> float:
        return round(value, digits)


def add_jma(df: pd.DataFrame, period: int = 20, phase: int = 50, power: int = 2) -> pd.DataFrame:
    df = df.copy()
    prices = pd.to_numeric(df["close"], errors="coerce").ffill().bfill().tolist()
    jma_calc = JMA()
    jma, up, down, slope = jma_calc.calculate(prices, period=period, phase=phase, power=power)
    df["jma"] = pd.to_numeric(pd.Series(jma), errors="coerce")
    df["jma_up"] = pd.to_numeric(pd.Series(up), errors="coerce")
    df["jma_down"] = pd.to_numeric(pd.Series(down), errors="coerce")
    df["jma_slope"] = pd.to_numeric(pd.Series(slope), errors="coerce")
    return df
