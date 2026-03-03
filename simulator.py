"""Simulation engine with strategy switch, execution model, and cost model."""

from __future__ import annotations

import numpy as np
import pandas as pd

from indicators import atr, supertrend, rsi, add_day_open, add_amount, add_jma
from strategy import build_conditions


class TradeSimulator:
    """Single symbol trading simulator."""

    def __init__(self, df: pd.DataFrame, params: dict):
        self.raw_df = df.copy()
        self.params = params
        self.df: pd.DataFrame = pd.DataFrame()
        self.trades: list[dict] = []
        self.signals: list[dict] = []
        self.lock_ranges: list[dict] = []
        self.entry_rejections: list[dict] = []

    def prepare(self) -> pd.DataFrame:
        df = self.raw_df.copy()

        st_period = int(self.params.get("st_period", 14))
        st_mult = float(self.params.get("st_multiplier", 3.0))
        df = supertrend(df, st_period, st_mult)

        df["rsi_14"] = rsi(df["close"], 14)
        df["rsi_2"] = rsi(df["close"], 2)
        df["rsi_50"] = rsi(df["close"], 50)

        atr_period = int(self.params.get("atr_period", 14))
        df["atr"] = atr(df, atr_period)
        jma_period = int(self.params.get("jma_period", 20))
        jma_phase = int(self.params.get("jma_phase", 50))
        jma_power = int(self.params.get("jma_power", 2))
        df = add_jma(df, period=jma_period, phase=jma_phase, power=jma_power)

        df = add_day_open(df)
        df = add_amount(df)
        df = self._add_kiwoom_3pct_supertrend_columns(df)

        self.df = df
        return df

    @staticmethod
    def _crossup(a: pd.Series, b: pd.Series) -> pd.Series:
        prev_a = a.shift(1)
        prev_b = b.shift(1)
        return (prev_a < prev_b) & (a > b)

    @staticmethod
    def _barssince(condition: pd.Series) -> pd.Series:
        out = np.full(len(condition), np.nan, dtype=float)
        last = np.nan
        cond = condition.fillna(False).to_numpy(dtype=bool)
        for i, ok in enumerate(cond):
            if ok:
                last = 0.0
            elif not np.isnan(last):
                last += 1.0
            out[i] = last
        return pd.Series(out, index=condition.index)

    def _add_kiwoom_3pct_supertrend_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        c = pd.to_numeric(df["close"], errors="coerce")
        v = pd.to_numeric(df["volume"], errors="coerce")
        st = pd.to_numeric(df["supertrend"], errors="coerce")

        open_breakout_pct = float(self.params.get("open_breakout_pct", 3.0))
        open_target = pd.to_numeric(df["day_open"], errors="coerce") * (1.0 + open_breakout_pct / 100.0)
        df["sig_open_break"] = self._crossup(c, open_target)

        close_amount = c * v
        df["close_amount"] = close_amount
        df["close_amount_ma5"] = close_amount.rolling(5, min_periods=5).mean()
        df["close_amount_ma20"] = close_amount.rolling(20, min_periods=20).mean()

        st_shift1 = st.shift(1)
        super_cross_prev_st = self._crossup(c, st_shift1)
        super_break_price = c.where(super_cross_prev_st).ffill()
        df["super_break_price"] = super_break_price
        df["super_post_rise_pct"] = (c / super_break_price - 1.0) * 100.0

        super_cross_curr_st = self._crossup(c, st)
        df["bars_since_st_cross"] = self._barssince(super_cross_curr_st)
        return df

    def run(self) -> dict:
        df = self.prepare()
        entry_cond, exit_cond = build_conditions(self.params)
        self.entry_rejections = []

        mode = str(self.params.get("strategy_mode", "3pct_breakout")).lower()
        fill_next_bar = bool(self.params.get("fill_next_bar", True))
        max_jma_round_trips = int(self.params.get("jma_max_round_trips", 2))

        position: dict | None = None
        st_break_idx: int | None = None
        jma_up_idx: int | None = None
        completed_round_trips = 0
        min_start = 50

        pending_entry: dict | None = None
        pending_exit: dict | None = None

        uptrend_id = 0
        blocked_uptrend_id: int | None = None
        lock_start_idx: int | None = None

        for i in range(1, len(df)):
            if i < min_start:
                continue
            if pd.isna(df.iloc[i]["supertrend"]):
                continue

            if pending_entry is not None and pending_entry["exec_idx"] == i and position is None:
                filled = self._execute_entry(df, i, pending_entry)
                pending_entry = None
                if filled is not None:
                    position = filled

            if pending_exit is not None and pending_exit["exec_idx"] == i and position is not None:
                if self._execute_exit(df, i, pending_exit, position):
                    if mode == "supertrend_breakout":
                        blocked_uptrend_id = int(position.get("uptrend_id", uptrend_id))
                        lock_start_idx = i
                    if mode in ("supertrend_jma", "supertrend_jma_tickflow"):
                        completed_round_trips += 1
                    position = None
                pending_exit = None

            prev_c = df.iloc[i - 1]["close"]
            prev_st = df.iloc[i - 1]["supertrend"]
            curr_c = df.iloc[i]["close"]
            curr_st = df.iloc[i]["supertrend"]
            prev_jma_slope = float(df.iloc[i - 1].get("jma_slope", np.nan))
            curr_jma_slope = float(df.iloc[i].get("jma_slope", np.nan))
            if not np.isnan(curr_jma_slope):
                if np.isnan(prev_jma_slope):
                    if curr_jma_slope > 0:
                        jma_up_idx = i
                elif prev_jma_slope <= 0 < curr_jma_slope:
                    jma_up_idx = i
            jma_down_turn = (
                (not np.isnan(prev_jma_slope))
                and (not np.isnan(curr_jma_slope))
                and prev_jma_slope >= 0 > curr_jma_slope
            )

            is_st_cross_up = (not pd.isna(prev_st) and prev_c <= prev_st and curr_c > curr_st)
            if is_st_cross_up:
                if mode == "supertrend_breakout" and lock_start_idx is not None:
                    self.lock_ranges.append(
                        {
                            "start_idx": lock_start_idx,
                            "end_idx": max(lock_start_idx, i - 1),
                            "reason": "reentry_lock",
                        }
                    )
                    lock_start_idx = None
                st_break_idx = i
                uptrend_id += 1

            if position is None and pending_entry is None:
                # Global safety gate: no re-entry near VI after at least one closed trade.
                if self._is_vi_reentry_banned(df, i):
                    continue
                if mode == "supertrend_breakout" and blocked_uptrend_id == uptrend_id:
                    continue
                if mode in ("supertrend_jma", "supertrend_jma_tickflow") and completed_round_trips >= max_jma_round_trips:
                    continue

                ok = False
                reason = ""
                if mode == "3pct_supertrend" and hasattr(entry_cond, "diagnose"):
                    ok, reason, fail_reason = entry_cond.diagnose(df, i, st_break_idx, jma_up_idx)
                    # Log only meaningful candidates to avoid noisy full-bar dumps.
                    if (not ok) and (df.iloc[i].get("sig_open_break", False) or df.iloc[i].get("st_direction", -1) == 1):
                        self.entry_rejections.append(
                            {
                                "idx": i,
                                "time": df.iloc[i]["datetime"],
                                "reason": fail_reason,
                                "close": float(df.iloc[i]["close"]),
                            }
                        )
                        if len(self.entry_rejections) > 200:
                            self.entry_rejections = self.entry_rejections[-200:]
                else:
                    ok, reason = entry_cond.check(df, i, st_break_idx, jma_up_idx)
                if ok:
                    exec_idx = i + 1 if fill_next_bar else i
                    if exec_idx < len(df):
                        trigger = self._entry_trigger_price(df, i, mode)
                        pending_entry = {
                            "signal_idx": i,
                            "exec_idx": exec_idx,
                            "reason": reason,
                            "trigger_price": trigger,
                            "uptrend_id": uptrend_id,
                        }

            elif position is not None and pending_exit is None:
                ok, reason = exit_cond.check(
                    df,
                    i,
                    position["entry_price"],
                    position.get("entry_atr"),
                    jma_down_turn,
                )
                if ok:
                    exec_idx = i + 1 if fill_next_bar else i
                    if exec_idx < len(df):
                        pending_exit = {
                            "signal_idx": i,
                            "exec_idx": exec_idx,
                            "reason": reason,
                            "trigger_price": float(df.iloc[i]["close"]),
                        }

        if position is not None:
            self._close_position(position, len(df) - 1, "FORCED_CLOSE_END")

        if mode == "supertrend_breakout" and lock_start_idx is not None:
            self.lock_ranges.append(
                {
                    "start_idx": lock_start_idx,
                    "end_idx": len(df) - 1,
                    "reason": "reentry_lock",
                }
            )

        return self._summary()

    def _is_vi_reentry_banned(self, df: pd.DataFrame, i: int) -> bool:
        """Block re-entry near VI once any prior trade has been closed."""
        if not self.trades:
            return False
        row = df.iloc[i]
        vi_pct = float(self.params.get("vi_pct", 10.0))
        ban_ratio = float(self.params.get("vi_reentry_ban_ratio", self.params.get("vi_near_ratio", 0.98)))
        vi_level = float(row["day_open"]) * (1.0 + vi_pct / 100.0)
        return float(row["high"]) >= vi_level * ban_ratio

    def _entry_trigger_price(self, df: pd.DataFrame, i: int, mode: str) -> float:
        if mode in ("3pct_breakout", "3pct_supertrend"):
            open_breakout_pct = float(self.params.get("open_breakout_pct", 3.0))
            return float(df.iloc[i]["day_open"] * (1.0 + open_breakout_pct / 100.0))
        return float(df.iloc[i]["close"])

    def _execute_entry(self, df: pd.DataFrame, exec_idx: int, pending: dict) -> dict | None:
        row = df.iloc[exec_idx]
        order_type = str(self.params.get("entry_order_type", "stop_limit")).lower()
        slippage_bps = float(self.params.get("entry_slippage_bps", 3.0))
        stop_limit_buffer_pct = float(self.params.get("stop_limit_buffer_pct", 0.25))

        if order_type == "midpoint":
            fill_price = self._midpoint_price(row)
        elif order_type == "stop_limit":
            fill_price = self._entry_stop_limit_fill(
                row, pending["trigger_price"], stop_limit_buffer_pct
            )
        else:
            fill_price = float(row["open"])

        if fill_price is None:
            return None

        fill_price = self._apply_slippage(fill_price, "BUY", slippage_bps)
        self.signals.append(
            {
                "idx": exec_idx,
                "type": "BUY",
                "price": fill_price,
                "time": row["datetime"],
                "reason": pending["reason"],
            }
        )
        return {
            "entry_idx": exec_idx,
            "entry_price": fill_price,
            "entry_time": row["datetime"],
            "entry_signal_idx": pending["signal_idx"],
            "entry_reason": pending.get("reason", ""),
            "entry_atr": float(row["atr"]) if "atr" in row.index and not pd.isna(row["atr"]) else None,
            "atr_target_price": self._atr_target_price(fill_price, row),
            "uptrend_id": pending.get("uptrend_id"),
            "entry_tick30": float(row["tick30_count"]) if "tick30_count" in row.index and not pd.isna(row["tick30_count"]) else None,
            "entry_tick30_ma20": float(row["tick30_ma20"]) if "tick30_ma20" in row.index and not pd.isna(row["tick30_ma20"]) else None,
            "entry_jma_slope": float(row["jma_slope"]) if "jma_slope" in row.index and not pd.isna(row["jma_slope"]) else None,
            "entry_st_dir": int(row["st_direction"]) if "st_direction" in row.index and not pd.isna(row["st_direction"]) else None,
        }

    def _execute_exit(self, df: pd.DataFrame, exec_idx: int, pending: dict, position: dict) -> bool:
        row = df.iloc[exec_idx]
        order_type = str(self.params.get("exit_order_type", "midpoint")).lower()
        slippage_bps = float(self.params.get("exit_slippage_bps", 2.0))
        stop_limit_buffer_pct = float(self.params.get("stop_limit_buffer_pct", 0.25))

        if order_type == "midpoint":
            fill_price = self._midpoint_price(row)
        elif order_type == "stop_limit":
            fill_price = self._exit_stop_limit_fill(
                row, pending["trigger_price"], stop_limit_buffer_pct
            )
        else:
            fill_price = float(row["open"])

        if fill_price is None:
            return False

        fill_price = self._apply_slippage(fill_price, "SELL", slippage_bps)
        self._close_position(position, exec_idx, pending["reason"], exit_price=fill_price)
        return True

    @staticmethod
    def _midpoint_price(row: pd.Series) -> float:
        return float((row["high"] + row["low"]) / 2.0)

    @staticmethod
    def _apply_slippage(price: float, side: str, slippage_bps: float) -> float:
        slip = slippage_bps / 10000.0
        if side == "BUY":
            return price * (1.0 + slip)
        return price * (1.0 - slip)

    @staticmethod
    def _entry_stop_limit_fill(row: pd.Series, trigger_price: float, buffer_pct: float) -> float | None:
        high = float(row["high"])
        low = float(row["low"])
        open_ = float(row["open"])
        limit = trigger_price * (1.0 + buffer_pct / 100.0)

        if high < trigger_price:
            return None
        if open_ > limit:
            if low <= limit:
                return limit
            return None
        return max(open_, trigger_price)

    @staticmethod
    def _exit_stop_limit_fill(row: pd.Series, trigger_price: float, buffer_pct: float) -> float | None:
        high = float(row["high"])
        low = float(row["low"])
        open_ = float(row["open"])
        limit = trigger_price * (1.0 - buffer_pct / 100.0)

        if low > trigger_price:
            return None
        if open_ < limit:
            if high >= limit:
                return limit
            return None
        return min(open_, trigger_price)

    def _close_position(
        self,
        position: dict,
        exit_idx: int,
        reason: str,
        exit_price: float | None = None,
    ):
        exit_row = self.df.iloc[exit_idx]
        raw_exit_price = float(exit_row["close"]) if exit_price is None else float(exit_price)
        gross_pct, net_pct, total_cost_pct = self._calc_pnl_pct(
            position["entry_price"], raw_exit_price
        )

        self.trades.append(
            {
                "entry_idx": position["entry_idx"],
                "entry_price": position["entry_price"],
                "entry_time": position["entry_time"],
                "entry_reason": position.get("entry_reason", ""),
                "exit_idx": exit_idx,
                "exit_price": raw_exit_price,
                "exit_time": exit_row["datetime"],
                "gross_pnl_pct": gross_pct,
                "cost_pct": total_cost_pct,
                "pnl_pct": net_pct,
                "reason": reason,
                "atr_target_price": position.get("atr_target_price"),
                "entry_tick30": position.get("entry_tick30"),
                "entry_tick30_ma20": position.get("entry_tick30_ma20"),
                "entry_jma_slope": position.get("entry_jma_slope"),
                "entry_st_dir": position.get("entry_st_dir"),
                "holding_bars": int(exit_idx - int(position["entry_idx"])),
            }
        )
        self.signals.append(
            {
                "idx": exit_idx,
                "type": "SELL",
                "price": raw_exit_price,
                "time": exit_row["datetime"],
                "reason": reason,
            }
        )

    def _calc_pnl_pct(self, entry_price: float, exit_price: float) -> tuple[float, float, float]:
        fee_buy = float(self.params.get("broker_fee_buy_rate", 0.00015))
        fee_sell = float(self.params.get("broker_fee_sell_rate", 0.00015))
        sell_tax = self._sell_tax_rate()

        gross = exit_price / entry_price - 1.0
        net = (exit_price * (1.0 - fee_sell - sell_tax)) / (entry_price * (1.0 + fee_buy)) - 1.0
        cost = gross - net
        return gross * 100.0, net * 100.0, cost * 100.0

    def _atr_target_price(self, entry_price: float, row: pd.Series) -> float | None:
        if "atr" not in row.index or pd.isna(row["atr"]):
            return None
        mult = float(self.params.get("atr_take_profit_mult", 2.0))
        return float(entry_price + float(row["atr"]) * mult)

    def _sell_tax_rate(self) -> float:
        market = str(self.params.get("market", "")).upper().strip()
        if "KOSPI" in market:
            return float(self.params.get("sell_tax_kospi_rate", 0.0015))
        if "KOSDAQ" in market:
            return float(self.params.get("sell_tax_kosdaq_rate", 0.0015))
        return float(self.params.get("sell_tax_default_rate", 0.0015))

    def _summary(self) -> dict:
        if not self.trades:
            return {
                "total_trades": 0,
                "win_rate": 0,
                "avg_pnl": 0,
                "total_pnl": 0,
                "max_profit": 0,
                "max_loss": 0,
                "avg_gross_pnl": 0,
                "total_gross_pnl": 0,
                "avg_cost_pct": 0,
                "total_cost_pct": 0,
                "trades": [],
            }

        net_pnls = [t["pnl_pct"] for t in self.trades]
        gross_pnls = [t["gross_pnl_pct"] for t in self.trades]
        costs = [t["cost_pct"] for t in self.trades]
        wins = [p for p in net_pnls if p > 0]

        return {
            "total_trades": len(self.trades),
            "win_rate": len(wins) / len(self.trades) * 100,
            "avg_pnl": float(np.mean(net_pnls)),
            "total_pnl": float(np.sum(net_pnls)),
            "max_profit": float(max(net_pnls)),
            "max_loss": float(min(net_pnls)),
            "avg_gross_pnl": float(np.mean(gross_pnls)),
            "total_gross_pnl": float(np.sum(gross_pnls)),
            "avg_cost_pct": float(np.mean(costs)),
            "total_cost_pct": float(np.sum(costs)),
            "trades": self.trades,
        }
