"""Strategy definitions and factories."""

from __future__ import annotations

import pandas as pd
import numpy as np


class EntryCondition3Pct:
    def __init__(self, params: dict):
        self.open_breakout_pct = params.get("open_breakout_pct", 3.0)
        self.rsi_14_min = params.get("rsi_14_min", 60)
        self.rsi_2_min = params.get("rsi_2_min", 80)
        self.rsi_50_min = params.get("rsi_50_min", 55)
        self.st_max_bars = params.get("st_max_bars", 5)
        self.amount_threshold = params.get("amount_threshold", 200000000)

    def check(
        self,
        df: pd.DataFrame,
        i: int,
        st_break_idx: int | None,
        _jma_up_idx: int | None = None,
    ) -> tuple[bool, str]:
        row = df.iloc[i]
        prev = df.iloc[i - 1]

        open_target = row["day_open"] * (1 + self.open_breakout_pct / 100)
        siga_break = prev["close"] <= open_target and row["close"] > open_target
        if not siga_break:
            return False, ""

        if st_break_idx is None:
            return False, ""
        bars_since = i - st_break_idx
        if bars_since < 0 or bars_since > self.st_max_bars:
            return False, ""

        rsi_ok = (
            row["rsi_14"] > self.rsi_14_min
            and row["rsi_2"] > self.rsi_2_min
            and row["rsi_50"] > self.rsi_50_min
        )
        if not rsi_ok:
            return False, ""

        amount_ok = (
            not pd.isna(row["amount_ma5"])
            and not pd.isna(row["amount_ma20"])
            and row["amount_ma5"] > row["amount_ma20"]
            and row["amount"] > self.amount_threshold
        )
        if not amount_ok:
            return False, ""

        return True, "3pct_breakout"


class ExitCondition3Pct:
    def __init__(self, params: dict):
        self.vi_pct = params.get("vi_pct", 10.0)
        self.target_pct = params.get("target_pct", 8.0)
        self.stop_pct = params.get("stop_pct", -3.0)
        self.close_time = params.get("close_time", 1515)

    def check(
        self,
        df: pd.DataFrame,
        i: int,
        entry_price: float,
        _entry_atr: float | None = None,
        _jma_down_turn: bool = False,
    ) -> tuple[bool, str]:
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        pnl = (row["close"] - entry_price) / entry_price * 100

        vi_level = row["day_open"] * (1 + self.vi_pct / 100)
        if row["high"] >= vi_level * 0.98:
            return True, f"VI_NEAR({pnl:+.1f}%)"
        if pnl >= self.target_pct:
            return True, f"TARGET({pnl:+.1f}%)"
        if pnl <= self.stop_pct:
            return True, f"STOP({pnl:+.1f}%)"

        hhmm = row["datetime"].hour * 100 + row["datetime"].minute
        if hhmm >= self.close_time:
            return True, f"TIME_CLOSE({pnl:+.1f}%)"
        if row["st_direction"] == -1 and prev["st_direction"] == 1:
            return True, f"ST_DOWN({pnl:+.1f}%)"
        return False, ""


class EntryCondition3PctSupertrend:
    """Kiwoom-like 3% + supertrend entry condition."""

    def __init__(self, params: dict):
        self.open_breakout_pct = float(params.get("open_breakout_pct", 3.0))
        self.rsi_14_min = float(params.get("rsi_14_min", 60))
        self.rsi_2_min = float(params.get("rsi_2_min", 80))
        self.rsi_50_min = float(params.get("rsi_50_min", 55))
        self.amount_threshold = float(params.get("amount_threshold", 200000000))
        self.super_post_rise_min = float(params.get("super_post_rise_min", 1.0))
        self.st_cross_bars_max = int(params.get("st_cross_bars_max", 10))

    def check(
        self,
        df: pd.DataFrame,
        i: int,
        st_break_idx: int | None,
        _jma_up_idx: int | None = None,
    ) -> tuple[bool, str]:
        ok, reason, _fail = self.diagnose(df, i, st_break_idx, _jma_up_idx)
        return ok, reason

    def diagnose(
        self,
        df: pd.DataFrame,
        i: int,
        st_break_idx: int | None,
        _jma_up_idx: int | None = None,
    ) -> tuple[bool, str, str]:
        row = df.iloc[i]
        prev = df.iloc[i - 1]

        open_target = row["day_open"] * (1 + self.open_breakout_pct / 100.0)
        siga_break = prev["close"] < open_target and row["close"] > open_target
        if not siga_break:
            return False, "", "NO_OPEN_BREAK"

        rsi_ok = (
            row["rsi_14"] > self.rsi_14_min
            and row["rsi_2"] > self.rsi_2_min
            and row["rsi_50"] > self.rsi_50_min
        )
        if not rsi_ok:
            fail = (
                f"RSI_WEAK(14:{row['rsi_14']:.1f}/{self.rsi_14_min:.0f},"
                f"2:{row['rsi_2']:.1f}/{self.rsi_2_min:.0f},"
                f"50:{row['rsi_50']:.1f}/{self.rsi_50_min:.0f})"
            )
            return False, "", fail

        amount_ok = (
            not pd.isna(row.get("close_amount_ma5"))
            and not pd.isna(row.get("close_amount_ma20"))
            and row.get("close_amount_ma5", 0.0) > row.get("close_amount_ma20", 0.0)
            and row.get("close_amount", 0.0) > self.amount_threshold
        )
        if not amount_ok:
            fail = (
                f"AMT_WEAK(amt:{row.get('close_amount', 0.0):.0f},"
                f"ma5:{row.get('close_amount_ma5', 0.0):.0f},"
                f"ma20:{row.get('close_amount_ma20', 0.0):.0f},"
                f"th:{self.amount_threshold:.0f})"
            )
            return False, "", fail

        super_post_rise = float(row.get("super_post_rise_pct", float("nan")))
        if pd.isna(super_post_rise) or super_post_rise <= self.super_post_rise_min:
            fail = f"SUPER_RISE_LOW({super_post_rise:+.2f}%/{self.super_post_rise_min:.2f}%)"
            return False, "", fail

        if st_break_idx is None:
            return False, "", "NO_ST_CROSS"
        bars_since = i - st_break_idx
        if bars_since < 0 or bars_since >= self.st_cross_bars_max:
            return False, "", f"ST_WINDOW({bars_since}/{self.st_cross_bars_max})"

        reason = (
            "3pct+st "
            f"RSI14:{row['rsi_14']:.1f}/{self.rsi_14_min:.0f} "
            f"RSI2:{row['rsi_2']:.1f}/{self.rsi_2_min:.0f} "
            f"RSI50:{row['rsi_50']:.1f}/{self.rsi_50_min:.0f} "
            f"AMT:{row.get('close_amount', 0.0):.0f} "
            f"MA5>{'Y' if row.get('close_amount_ma5', 0.0) > row.get('close_amount_ma20', 0.0) else 'N'} "
            f"SPR:{super_post_rise:+.2f}% "
            f"BARS:{bars_since}/{self.st_cross_bars_max}"
        )
        return True, reason, ""


class ExitCondition3PctSupertrend:
    """Sell near first VI while ST up, or on ST down transition."""

    def __init__(self, params: dict):
        self.vi_pct = float(params.get("vi_pct", 10.0))
        self.vi_near_ratio = float(params.get("vi_near_ratio", 0.98))
        self.close_time = int(params.get("close_time", 1515))

    def check(
        self,
        df: pd.DataFrame,
        i: int,
        entry_price: float,
        _entry_atr: float | None = None,
        _jma_down_turn: bool = False,
    ) -> tuple[bool, str]:
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        pnl = (row["close"] - entry_price) / entry_price * 100

        if row["st_direction"] == 1:
            vi_level = row["day_open"] * (1 + self.vi_pct / 100.0)
            if row["high"] >= vi_level * self.vi_near_ratio:
                return True, f"VI_NEAR({pnl:+.1f}%)"

        if row["st_direction"] == -1 and prev["st_direction"] == 1:
            return True, f"ST_DOWN({pnl:+.1f}%)"

        hhmm = row["datetime"].hour * 100 + row["datetime"].minute
        if hhmm >= self.close_time:
            return True, f"TIME_CLOSE({pnl:+.1f}%)"
        return False, ""


class EntryConditionSupertrend:
    def __init__(self, params: dict):
        self.rsi_stack_min = float(params.get("rsi_stack_min", 55.0))
        self.st_entry_window_bars = int(params.get("st_entry_window_bars", 20))
        self.minute_amount_min = float(params.get("minute_amount_min", 200000000))

    def check(
        self,
        df: pd.DataFrame,
        i: int,
        st_break_idx: int | None,
        _jma_up_idx: int | None = None,
    ) -> tuple[bool, str]:
        row = df.iloc[i]
        if st_break_idx is None:
            return False, ""
        bars_since = i - st_break_idx
        if bars_since < 0 or bars_since > self.st_entry_window_bars:
            return False, ""
        if row["st_direction"] != 1:
            return False, ""

        rsi_ok = (
            row["rsi_2"] >= row["rsi_14"] >= row["rsi_50"]
            and row["rsi_2"] >= self.rsi_stack_min
            and row["rsi_14"] >= self.rsi_stack_min
            and row["rsi_50"] >= self.rsi_stack_min
        )
        if not rsi_ok:
            return False, ""

        amount_ok = (
            "amount" in row.index
            and not pd.isna(row["amount"])
            and row["amount"] >= self.minute_amount_min
        )
        if not amount_ok:
            return False, ""

        return True, f"supertrend_breakout(+{bars_since}b,amt={row['amount']:.0f})"


class ExitConditionSupertrend:
    def __init__(self, params: dict):
        self.atr_take_profit_mult = float(params.get("atr_take_profit_mult", 2.0))
        self.close_time = int(params.get("close_time", 1515))
        self.exit_mode = str(params.get("supertrend_exit_mode", "trend_only")).lower()

    def check(
        self,
        df: pd.DataFrame,
        i: int,
        entry_price: float,
        entry_atr: float | None = None,
        _jma_down_turn: bool = False,
    ) -> tuple[bool, str]:
        row = df.iloc[i]
        pnl = (row["close"] - entry_price) / entry_price * 100

        if self.exit_mode != "trend_only" and entry_atr is not None and entry_price > 0:
            target_pct = (entry_atr * self.atr_take_profit_mult / entry_price) * 100
            if pnl >= target_pct:
                return True, f"ATR_TP({pnl:+.1f}%/{target_pct:.1f}%)"

        if row["close"] < row["supertrend"] or row["st_direction"] == -1:
            return True, f"ST_BREAKDOWN({pnl:+.1f}%)"

        hhmm = row["datetime"].hour * 100 + row["datetime"].minute
        if hhmm >= self.close_time:
            return True, f"TIME_CLOSE({pnl:+.1f}%)"
        return False, ""


class EntryConditionSupertrendJMA:
    """Entry when JMA turned up first, then Supertrend turns up."""

    def __init__(self, params: dict):
        self.minute_amount_min = float(params.get("minute_amount_min", 200000000))
        self.jma_st_link_bars = int(params.get("jma_st_link_bars", 60))
        self.jma_bull_slope_min = float(params.get("jma_bull_slope_min", 0.15))

    def check(
        self,
        df: pd.DataFrame,
        i: int,
        st_break_idx: int | None,
        jma_up_idx: int | None = None,
    ) -> tuple[bool, str]:
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        if int(row.get("st_direction", -1)) != 1:
            return False, ""

        curr_jma_slope = float(row.get("jma_slope", 0.0))
        prev_jma_slope = float(prev.get("jma_slope", 0.0))
        jma_up_turn = prev_jma_slope <= 0 < curr_jma_slope
        st_up_turn = int(prev.get("st_direction", -1)) == -1 and int(row.get("st_direction", -1)) == 1

        # Amount gate: strict absolute threshold OR relative strong turnover.
        amount_ok = False
        if "amount" in row.index and not pd.isna(row["amount"]):
            if row["amount"] >= self.minute_amount_min:
                amount_ok = True
            elif "amount_ma5" in row.index and not pd.isna(row["amount_ma5"]):
                amount_ok = row["amount"] >= row["amount_ma5"] and curr_jma_slope >= self.jma_bull_slope_min
        if not amount_ok:
            return False, ""

        # A) Canonical: JMA up first, then ST turns up.
        if st_up_turn and jma_up_idx is not None and jma_up_idx <= i and (i - jma_up_idx) <= self.jma_st_link_bars:
            return True, f"supertrend_jma_entry(seq,jma+{i-jma_up_idx}b)"

        # B) During ST-up, JMA re-upturn is also a valid strong re-entry.
        if jma_up_turn:
            return True, "supertrend_jma_entry(jma_turn_up)"

        # C) Strong continuation: ST-up + positive JMA slope + close above JMA + bullish close.
        if (
            curr_jma_slope >= self.jma_bull_slope_min
            and float(row.get("close", 0.0)) >= float(row.get("jma", row.get("close", 0.0)))
            and float(row.get("close", 0.0)) > float(prev.get("close", 0.0))
        ):
            return True, f"supertrend_jma_entry(momentum,{curr_jma_slope:.2f})"

        return False, ""


class ExitConditionSupertrendJMA:
    def __init__(self, params: dict):
        self.atr_take_profit_mult = float(params.get("atr_take_profit_mult", 2.0))
        self.close_time = int(params.get("close_time", 1515))

    def check(
        self,
        df: pd.DataFrame,
        i: int,
        entry_price: float,
        entry_atr: float | None = None,
        jma_down_turn: bool = False,
    ) -> tuple[bool, str]:
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        pnl = (row["close"] - entry_price) / entry_price * 100

        # Force exit on ST down transition.
        if row["st_direction"] == -1 and prev["st_direction"] == 1:
            return True, f"ST_REV_DOWN({pnl:+.1f}%)"

        # Optional profit protection when JMA turns down above ATR target.
        if entry_atr is not None and entry_price > 0 and jma_down_turn:
            target_pct = (entry_atr * self.atr_take_profit_mult / entry_price) * 100
            if pnl >= target_pct:
                return True, f"JMA_DOWN_ATR_TP({pnl:+.1f}%/{target_pct:.1f}%)"

        hhmm = row["datetime"].hour * 100 + row["datetime"].minute
        if hhmm >= self.close_time:
            return True, f"TIME_CLOSE({pnl:+.1f}%)"
        return False, ""


class EntryConditionSupertrendJMATickflow:
    """supertrend+jma entry with tick-intensity gating and early trigger path."""

    def __init__(self, params: dict):
        self.jma_bull_slope_min = float(params.get("jma_bull_slope_min", 0.15))
        self.tick_abs_min = float(params.get("tick_strength_abs_min", 8.0))
        self.tick_rel_min = float(params.get("tick_strength_rel_min", 1.20))
        self.tick_early_rel_min = float(params.get("tick_strength_early_rel_min", 1.60))
        self.tick_ma5_mult = float(params.get("tick_strength_ma5_mult", 1.00))

    @staticmethod
    def _safe(v: float, default: float = 0.0) -> float:
        if pd.isna(v):
            return default
        return float(v)

    def check(
        self,
        df: pd.DataFrame,
        i: int,
        _st_break_idx: int | None,
        _jma_up_idx: int | None = None,
    ) -> tuple[bool, str]:
        row = df.iloc[i]
        prev = df.iloc[i - 1]

        tick_cnt = self._safe(row.get("tick30_count", 0.0))
        tick_ma5 = max(self._safe(row.get("tick30_ma5", 0.0), 1.0), 1.0)
        tick_ma20 = max(self._safe(row.get("tick30_ma20", 0.0), 1.0), 1.0)
        tick_rel = tick_cnt / tick_ma20
        tick_ok = (
            tick_cnt >= self.tick_abs_min
            and tick_rel >= self.tick_rel_min
            and tick_cnt >= tick_ma5 * self.tick_ma5_mult
        )
        if not tick_ok:
            return False, ""

        curr_jma_slope = self._safe(row.get("jma_slope", 0.0))
        prev_jma_slope = self._safe(prev.get("jma_slope", 0.0))
        jma_up_turn = prev_jma_slope <= 0 < curr_jma_slope
        jma_ok = (
            curr_jma_slope >= self.jma_bull_slope_min
            and self._safe(row.get("close", 0.0)) >= self._safe(row.get("jma", row.get("close", 0.0)))
        )
        if not (jma_up_turn or jma_ok):
            return False, ""

        st_up = int(row.get("st_direction", -1)) == 1
        st_cross_up = (
            self._safe(prev.get("close", 0.0)) <= self._safe(prev.get("supertrend", np.nan))
            and self._safe(row.get("close", 0.0)) > self._safe(row.get("supertrend", np.nan))
        )

        # A) Normal path: ST already up.
        if st_up:
            return True, (
                f"stjma_tick(st_up,t={tick_cnt:.1f},rel={tick_rel:.2f},"
                f"slope={curr_jma_slope:.2f})"
            )

        # B) Early path: just crossed ST with stronger tick-intensity.
        if st_cross_up and tick_rel >= self.tick_early_rel_min:
            return True, (
                f"stjma_tick(early,t={tick_cnt:.1f},rel={tick_rel:.2f},"
                f"slope={curr_jma_slope:.2f})"
            )

        return False, ""


class EntryConditionSupertrendJMATickflowHard:
    """Hard exclusion version: blocks entry when tick-intensity is shrinking."""

    def __init__(self, params: dict):
        self.base = EntryConditionSupertrendJMATickflow(params)
        self.tick_abs_min = float(params.get("tick_hard_abs_min", 6.0))
        self.tick_rel_min = float(params.get("tick_hard_rel_min", 1.15))
        self.tick_down_bars_limit = int(params.get("tick_hard_down_bars_limit", 2))

    @staticmethod
    def _safe(v: float, default: float = 0.0) -> float:
        if pd.isna(v):
            return default
        return float(v)

    def _is_ma5_falling(self, df: pd.DataFrame, i: int) -> bool:
        if self.tick_down_bars_limit <= 0:
            return False
        if i <= self.tick_down_bars_limit:
            return False
        for k in range(self.tick_down_bars_limit):
            curr = self._safe(df.iloc[i - k].get("tick30_ma5", np.nan), np.nan)
            prev = self._safe(df.iloc[i - k - 1].get("tick30_ma5", np.nan), np.nan)
            if np.isnan(curr) or np.isnan(prev) or curr >= prev:
                return False
        return True

    def check(
        self,
        df: pd.DataFrame,
        i: int,
        st_break_idx: int | None,
        jma_up_idx: int | None = None,
    ) -> tuple[bool, str]:
        row = df.iloc[i]
        tick_cnt = self._safe(row.get("tick30_count", 0.0))
        tick_ma5 = max(self._safe(row.get("tick30_ma5", 0.0), 1.0), 1.0)
        tick_ma20 = max(self._safe(row.get("tick30_ma20", 0.0), 1.0), 1.0)
        tick_rel = tick_cnt / tick_ma20

        # Hard exclusions: weak/decaying tick activity should never be bought.
        if tick_cnt < self.tick_abs_min:
            return False, ""
        if tick_rel < self.tick_rel_min:
            return False, ""
        if tick_ma5 < tick_ma20:
            return False, ""
        if self._is_ma5_falling(df, i):
            return False, ""

        ok, reason = self.base.check(df, i, st_break_idx, jma_up_idx)
        if not ok:
            return False, ""
        return True, f"{reason},hard"


def build_conditions(params: dict):
    mode = str(params.get("strategy_mode", "3pct_breakout")).lower()
    if mode == "3pct_supertrend":
        return EntryCondition3PctSupertrend(params), ExitCondition3PctSupertrend(params)
    if mode == "supertrend_jma_tickflow":
        return EntryConditionSupertrendJMATickflow(params), ExitConditionSupertrendJMA(params)
    if mode == "supertrend_jma_tickflow_hard":
        return EntryConditionSupertrendJMATickflowHard(params), ExitConditionSupertrendJMA(params)
    if mode == "supertrend_jma":
        return EntryConditionSupertrendJMA(params), ExitConditionSupertrendJMA(params)
    if mode == "supertrend_breakout":
        return EntryConditionSupertrend(params), ExitConditionSupertrend(params)
    return EntryCondition3Pct(params), ExitCondition3Pct(params)
