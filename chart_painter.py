"""Chart visualization with interactive controls and crosshair readout."""

from __future__ import annotations

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.widgets import Button, RadioButtons, TextBox
import threading
import time

from simulator import TradeSimulator

MODE_LABEL_TO_KEY = {
    "3%_돌파": "3pct_breakout",
    "3%+supertrend": "3pct_supertrend",
    "supertrend_돌파": "supertrend_breakout",
    "supertrend+jma": "supertrend_jma",
    "supertrend+jma+틱강도": "supertrend_jma_tickflow",
    "supertrend+jma+틱강도(hard)": "supertrend_jma_tickflow_hard",
}
MODE_KEY_TO_LABEL = {v: k for k, v in MODE_LABEL_TO_KEY.items()}
_WIDGET_HOLD = []


def _compact_reason(text: str, limit: int = 56) -> str:
    s = (text or "").strip()
    if len(s) <= limit:
        return s
    return s[: limit - 1] + "…"


def _draw_chart(
    axes,
    df: pd.DataFrame,
    signals: list,
    trades: list,
    stock_name: str,
    stock_code: str,
    strategy_mode: str,
    lock_ranges: list | None,
    result: dict,
):
    ax_price, ax_vol, ax_rsi = axes
    ax_price.clear()
    ax_vol.clear()
    ax_rsi.clear()
    x = np.arange(len(df))

    for i in range(len(df)):
        o = df["open"].iloc[i]
        c = df["close"].iloc[i]
        h = df["high"].iloc[i]
        l = df["low"].iloc[i]
        color = "#ef5350" if c >= o else "#1976d2"
        ax_price.plot([i, i], [l, h], color=color, linewidth=0.7)
        body = abs(c - o) or 0.5
        ax_price.bar(i, body, bottom=min(o, c), width=0.6, color=color, edgecolor=color, linewidth=0.5)

    if "supertrend" in df.columns:
        st = df["supertrend"].values
        d = df["st_direction"].values
        for i in range(1, len(df)):
            if np.isnan(st[i]):
                continue
            color = "#4caf50" if d[i] == 1 else "#f44336"
            ax_price.plot([i - 1, i], [st[i - 1], st[i]], color=color, linewidth=1.5, alpha=0.8)
    if "jma" in df.columns:
        if "jma_slope" in df.columns:
            jma_up = df["jma"].where(df["jma_slope"] >= 0)
            jma_down = df["jma"].where(df["jma_slope"] < 0)
            ax_price.plot(x, jma_up, color="#2e7d32", linewidth=1.1, alpha=0.9, label="JMA↑")
            ax_price.plot(x, jma_down, color="#7b1fa2", linewidth=1.1, alpha=0.9, label="JMA↓")
        else:
            ax_price.plot(x, df["jma"], color="#7b1fa2", linewidth=1.1, alpha=0.9, label="JMA")

    if "day_open" in df.columns and len(df) > 0:
        day_open = df["day_open"].iloc[0]
        ax_price.axhline(day_open, color="yellow", lw=0.8, ls="--", alpha=0.5, label=f"시가 {day_open:,.0f}")
        ax_price.axhline(day_open * 1.03, color="orange", lw=0.8, ls="--", alpha=0.5, label=f"+3% {day_open * 1.03:,.0f}")
        ax_price.axhline(day_open * 1.10, color="red", lw=0.8, ls="-.", alpha=0.5, label=f"VI {day_open * 1.10:,.0f}")

    for sig in signals:
        idx = sig["idx"]
        if sig["type"] == "BUY":
            reason_txt = _compact_reason(sig.get("reason", ""))
            label = "BUY" if not reason_txt else f"BUY\n{reason_txt}"
            ax_price.annotate(
                label,
                xy=(idx, sig["price"]),
                fontsize=8,
                fontweight="bold",
                color="#ff5722",
                ha="center",
                va="top",
                xytext=(0, -24),
                textcoords="offset points",
                arrowprops=dict(arrowstyle="->", color="#ff5722", lw=1.5),
            )
        else:
            ax_price.annotate(
                "SELL",
                xy=(idx, sig["price"]),
                fontsize=9,
                fontweight="bold",
                color="#2196f3",
                ha="center",
                va="bottom",
                xytext=(0, 20),
                textcoords="offset points",
                arrowprops=dict(arrowstyle="->", color="#2196f3", lw=1.5),
            )

    for t in trades:
        color = "#ff5722" if t["pnl_pct"] >= 0 else "#2196f3"
        ax_price.axvspan(t["entry_idx"], t["exit_idx"], alpha=0.12, color=color)

    if strategy_mode == "supertrend_breakout":
        for t in trades:
            atr_target = t.get("atr_target_price")
            if atr_target is None:
                continue
            ax_price.hlines(
                y=atr_target,
                xmin=t["entry_idx"],
                xmax=t["exit_idx"],
                colors="#8e24aa",
                linestyles="--",
                linewidth=1.0,
                alpha=0.8,
            )
        if lock_ranges:
            for lock in lock_ranges:
                s = int(lock.get("start_idx", 0))
                e = int(lock.get("end_idx", s))
                ax_price.axvspan(s, e, alpha=0.10, color="#607d8b")

    # Force price axis range from actual price/ST data to prevent unintended zero-baseline compression.
    y_candidates = []
    for col in ["open", "high", "low", "close", "supertrend"]:
        if col in df.columns:
            vals = pd.to_numeric(df[col], errors="coerce").to_numpy(dtype=float)
            vals = vals[np.isfinite(vals)]
            if len(vals):
                y_candidates.append(vals)
    if y_candidates:
        merged = np.concatenate(y_candidates)
        ymin = float(np.nanmin(merged))
        ymax = float(np.nanmax(merged))
        if np.isfinite(ymin) and np.isfinite(ymax):
            if ymax <= ymin:
                pad = max(abs(ymax) * 0.01, 1.0)
            else:
                pad = (ymax - ymin) * 0.05
            ax_price.set_ylim(ymin - pad, ymax + pad)

    summary = (
        f"전략: {strategy_mode}\n"
        f"거래수: {result.get('total_trades', 0)}  승률: {result.get('win_rate', 0):.1f}%\n"
        f"총손익: {result.get('total_pnl', 0):+.2f}%  평균: {result.get('avg_pnl', 0):+.2f}%\n"
        f"평균비용: {result.get('avg_cost_pct', 0):.3f}%"
    )
    ax_price.text(
        0.72,
        0.99,
        summary,
        transform=ax_price.transAxes,
        va="top",
        ha="left",
        fontsize=9,
        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#666", alpha=0.85),
    )

    ax_price.set_title(f"{stock_name} ({stock_code}) 매매 시뮬레이션", fontsize=14, fontweight="bold")
    ax_price.set_ylabel("가격")
    ax_price.legend(loc="upper left", bbox_to_anchor=(0.0, 1.0), fontsize=8)
    ax_price.grid(True, alpha=0.2)

    ax_vol.set_ylabel("틱강도")
    if "tick30_count" in df.columns:
        ax_vol.plot(x, df["tick30_count"], color="#00bcd4", linewidth=1.0, alpha=0.95, label="틱강도(30틱)")
        if "tick30_ma5" in df.columns:
            ax_vol.plot(x, df["tick30_ma5"], color="#26a69a", linewidth=1.0, alpha=0.95, label="틱강도MA5")
        if "tick30_ma20" in df.columns:
            ax_vol.plot(x, df["tick30_ma20"], color="#00838f", linewidth=1.0, alpha=0.95, label="틱강도MA20")
    else:
        ax_vol.text(0.5, 0.5, "틱강도 데이터 없음", transform=ax_vol.transAxes, ha="center", va="center", fontsize=9)
    ax_vol.legend(loc="upper left", fontsize=8)
    ax_vol.grid(True, alpha=0.2)

    for col, color, label in [
        ("rsi_14", "#ff9800", "RSI(14)"),
        ("rsi_2", "#4caf50", "RSI(2)"),
        ("rsi_50", "#9c27b0", "RSI(50)"),
    ]:
        if col in df.columns:
            ax_rsi.plot(x, df[col], color=color, linewidth=0.8, alpha=0.8, label=label)
    ax_rsi.axhline(80, color="red", lw=0.5, ls="--", alpha=0.4)
    ax_rsi.axhline(60, color="orange", lw=0.5, ls="--", alpha=0.4)
    ax_rsi.axhline(55, color="purple", lw=0.5, ls="--", alpha=0.4)
    ax_rsi.set_ylabel("RSI")
    ax_rsi.set_ylim(0, 100)
    ax_rsi.legend(loc="upper left", fontsize=8)
    ax_rsi.grid(True, alpha=0.2)

    dt = df["datetime"]
    step = max(1, len(df) // 20)
    ax_rsi.set_xticks(x[::step])
    ax_rsi.set_xticklabels([dt.iloc[j].strftime("%H:%M") for j in range(0, len(df), step)], rotation=45, fontsize=8)


def _attach_crosshair(fig, axes, df: pd.DataFrame):
    if len(df) == 0:
        return None

    ax_price, ax_vol, ax_rsi = axes
    vlines = []
    hlines = []
    ytexts = []
    for ax in axes:
        vline = ax.axvline(0, color="#616161", lw=0.8, ls="--", alpha=0.8, visible=False)
        hline = ax.axhline(0, color="#616161", lw=0.8, ls="--", alpha=0.8, visible=False)
        ytxt = ax.text(
            1.003,
            0,
            "",
            transform=ax.get_yaxis_transform(),
            va="center",
            ha="left",
            fontsize=8,
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="#777", alpha=0.85),
            visible=False,
        )
        vlines.append(vline)
        hlines.append(hline)
        ytexts.append(ytxt)

    x_text = ax_rsi.text(
        0,
        -0.16,
        "",
        transform=ax_rsi.get_xaxis_transform(),
        ha="center",
        va="top",
        fontsize=8,
        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="#777", alpha=0.85),
        visible=False,
    )

    rsi_info = ax_rsi.text(
        0.995,
        0.02,
        "",
        transform=ax_rsi.transAxes,
        ha="right",
        va="bottom",
        fontsize=8,
        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="#777", alpha=0.85),
        visible=False,
    )

    close_arr = pd.to_numeric(df.get("close"), errors="coerce").to_numpy(dtype=float)
    amount_src = df["amount"] if "amount" in df.columns else df.get("volume")
    vol_arr = pd.to_numeric(amount_src, errors="coerce").to_numpy(dtype=float)
    rsi14_arr = pd.to_numeric(df.get("rsi_14"), errors="coerce").to_numpy(dtype=float)
    rsi2_arr = pd.to_numeric(df.get("rsi_2"), errors="coerce").to_numpy(dtype=float)
    rsi50_arr = pd.to_numeric(df.get("rsi_50"), errors="coerce").to_numpy(dtype=float)
    dt_arr = pd.to_datetime(df.get("datetime")).to_numpy()

    def _interp(arr: np.ndarray, x: float) -> float:
        if len(arr) == 0:
            return float("nan")
        x = float(np.clip(x, 0, len(arr) - 1))
        i0 = int(np.floor(x))
        i1 = min(i0 + 1, len(arr) - 1)
        w = x - i0
        v0 = arr[i0]
        v1 = arr[i1]
        if np.isnan(v0):
            return float(v1)
        if np.isnan(v1):
            return float(v0)
        return float(v0 * (1.0 - w) + v1 * w)

    state = {"last_x": None, "last_t": 0.0}
    canvas = fig.canvas
    backgrounds = [None, None, None]

    for obj in [*vlines, *hlines, *ytexts, x_text, rsi_info]:
        obj.set_animated(True)

    def _cache_background(_event=None):
        for i, ax in enumerate(axes):
            backgrounds[i] = canvas.copy_from_bbox(ax.bbox)

    def _on_move(event):
        if event.inaxes not in axes or event.xdata is None:
            return
        x = float(np.clip(event.xdata, 0, len(df) - 1))
        now = time.monotonic()
        if state["last_x"] is not None and abs(x - state["last_x"]) < 0.05:
            return
        if (now - state["last_t"]) < 0.012:
            return
        state["last_x"] = x
        state["last_t"] = now

        if backgrounds[0] is None:
            _cache_background()
            if backgrounds[0] is None:
                return

        price_y = _interp(close_arr, x)
        vol_y = _interp(vol_arr, x)
        rsi14 = _interp(rsi14_arr, x)
        rsi2 = _interp(rsi2_arr, x)
        rsi50 = _interp(rsi50_arr, x)
        rsi_y = rsi14 if not np.isnan(rsi14) else 50.0

        vals = [price_y, vol_y, rsi_y]
        labels = [f"{price_y:,.0f}", f"{vol_y:,.0f}", f"{rsi_y:.2f}"]
        for i, _ax in enumerate(axes):
            vlines[i].set_xdata([x, x])
            vlines[i].set_visible(True)
            hlines[i].set_ydata([vals[i], vals[i]])
            hlines[i].set_visible(True)
            ytexts[i].set_y(vals[i])
            ytexts[i].set_text(labels[i])
            ytexts[i].set_visible(True)

        i_dt = int(np.clip(round(x), 0, len(dt_arr) - 1))
        dt = pd.Timestamp(dt_arr[i_dt])
        x_text.set_x(x)
        x_text.set_text(dt.strftime("%Y-%m-%d %H:%M"))
        x_text.set_visible(True)

        rsi_info.set_text(f"RSI2:{rsi2:.1f}  RSI14:{rsi14:.1f}  RSI50:{rsi50:.1f}")
        rsi_info.set_visible(True)

        for i, ax in enumerate(axes):
            canvas.restore_region(backgrounds[i])
            ax.draw_artist(vlines[i])
            ax.draw_artist(hlines[i])
            ax.draw_artist(ytexts[i])
        ax_rsi.draw_artist(x_text)
        ax_rsi.draw_artist(rsi_info)
        for ax in axes:
            canvas.blit(ax.bbox)

    cid_move = fig.canvas.mpl_connect("motion_notify_event", _on_move)
    cid_draw = fig.canvas.mpl_connect("draw_event", _cache_background)
    _cache_background()
    return (cid_move, cid_draw)


def plot_simulation(
    df: pd.DataFrame,
    signals: list,
    trades: list,
    stock_name: str,
    stock_code: str,
    strategy_mode: str = "3pct_breakout",
    lock_ranges: list | None = None,
    rejection_logs: list | None = None,
    raw_df: pd.DataFrame | None = None,
    base_params: dict | None = None,
    enable_live_controls: bool = False,
):
    fig, axes = plt.subplots(
        3,
        1,
        figsize=(18, 10),
        gridspec_kw={"height_ratios": [5, 1.5, 1.5]},
        sharex=True,
    )
    fig.subplots_adjust(right=0.80)

    state = {
        "df": df,
        "signals": signals,
        "trades": trades,
        "strategy_mode": strategy_mode,
        "lock_ranges": lock_ranges or [],
        "result": {
            "total_trades": len(trades),
            "win_rate": (sum(1 for t in trades if t.get("pnl_pct", 0) > 0) / len(trades) * 100) if trades else 0.0,
            "avg_pnl": float(np.mean([t.get("pnl_pct", 0.0) for t in trades])) if trades else 0.0,
            "total_pnl": float(np.sum([t.get("pnl_pct", 0.0) for t in trades])) if trades else 0.0,
            "avg_cost_pct": float(np.mean([t.get("cost_pct", 0.0) for t in trades])) if trades else 0.0,
        },
        "crosshair_cid": None,
        "rejections": rejection_logs or [],
    }

    _draw_chart(axes, state["df"], state["signals"], state["trades"], stock_name, stock_code, state["strategy_mode"], state["lock_ranges"], state["result"])
    state["crosshair_cid"] = _attach_crosshair(fig, axes, state["df"])

    # Experimental controls are opt-in only. Default chart mode is read-only and stable.
    if enable_live_controls and raw_df is not None and base_params is not None:
        ctrl_title = fig.add_axes([0.82, 0.92, 0.17, 0.05])
        ctrl_title.axis("off")
        ctrl_title.text(0, 0.5, "차트 즉시 재시뮬", fontsize=10, fontweight="bold")

        ax_mode = fig.add_axes([0.82, 0.74, 0.17, 0.16])
        ax_mode.set_navigate(False)
        radio_labels = ["3%_돌파", "3%+supertrend", "supertrend_돌파", "supertrend+jma"]
        radio = RadioButtons(ax_mode, radio_labels, active=0)
        selected = MODE_KEY_TO_LABEL.get(strategy_mode, "3%_돌파")
        if selected in radio_labels:
            radio.set_active(radio_labels.index(selected))
        # Keep widget live and force redraw on click in backends where radio updates can be dropped.
        def _on_mode_change(_label):
            fig.canvas.draw_idle()
        radio.on_clicked(_on_mode_change)

        def _tb(rect, label, initial):
            ax = fig.add_axes(rect)
            ax.set_navigate(False)
            return TextBox(ax, label, initial=str(initial))

        p = dict(base_params)
        tb_rsi = _tb([0.82, 0.68, 0.17, 0.045], "rsi_min", p.get("rsi_stack_min", 55))
        tb_amt = _tb([0.82, 0.63, 0.17, 0.045], "amt_min", p.get("minute_amount_min", 200000000))
        tb_vol = _tb([0.82, 0.58, 0.17, 0.045], "vol_x_ma5", p.get("volume_ma5_mult", 2.0))
        tb_win = _tb([0.82, 0.53, 0.17, 0.045], "st_win", p.get("st_entry_window_bars", 9999))
        tb_atr = _tb([0.82, 0.48, 0.17, 0.045], "atr_tp_mult", p.get("atr_take_profit_mult", 2.0))
        tb_sin = _tb([0.82, 0.43, 0.17, 0.045], "slip_in_bps", p.get("entry_slippage_bps", 3.0))
        tb_sout = _tb([0.82, 0.38, 0.17, 0.045], "slip_out_bps", p.get("exit_slippage_bps", 2.0))
        tb_jslope = _tb([0.82, 0.33, 0.17, 0.045], "jma_slope", p.get("jma_bull_slope_min", 0.15))

        btn = Button(fig.add_axes([0.84, 0.24, 0.13, 0.06]), "적용 / 재시뮬")
        btn.ax.set_navigate(False)
        ax_rej = fig.add_axes([0.82, 0.02, 0.17, 0.20])
        ax_rej.set_xticks([])
        ax_rej.set_yticks([])
        ax_rej.set_title("미체결 사유(최근)", fontsize=9)
        rej_text = ax_rej.text(
            0.02,
            0.98,
            "",
            va="top",
            ha="left",
            fontsize=8,
            transform=ax_rej.transAxes,
        )

        seq = {"id": 0}

        def _render_rejections():
            items = state.get("rejections", [])[-8:]
            if not items:
                rej_text.set_text("-")
                return
            lines = []
            for item in items:
                ts = pd.Timestamp(item.get("time")).strftime("%H:%M")
                px = float(item.get("close", 0.0))
                rs = str(item.get("reason", ""))
                lines.append(f"{ts} {px:,.0f} | {rs}")
            rej_text.set_text("\n".join(lines))

        _render_rejections()

        def _apply_result(sim: TradeSimulator, result: dict):
            state["df"] = sim.df
            state["signals"] = sim.signals
            state["trades"] = sim.trades
            state["strategy_mode"] = str(sim.params.get("strategy_mode", "3pct_breakout"))
            state["lock_ranges"] = sim.lock_ranges
            state["result"] = result
            state["rejections"] = list(getattr(sim, "entry_rejections", []))

            _draw_chart(
                axes,
                state["df"],
                state["signals"],
                state["trades"],
                stock_name,
                stock_code,
                state["strategy_mode"],
                state["lock_ranges"],
                state["result"],
            )
            if state["crosshair_cid"] is not None:
                if isinstance(state["crosshair_cid"], (tuple, list)):
                    for cid in state["crosshair_cid"]:
                        fig.canvas.mpl_disconnect(cid)
                else:
                    fig.canvas.mpl_disconnect(state["crosshair_cid"])
            state["crosshair_cid"] = _attach_crosshair(fig, axes, state["df"])
            _render_rejections()
            btn.label.set_text("적용 / 재시뮬")
            fig.canvas.draw_idle()

        def _on_apply(_event):
            new_params = dict(base_params)
            new_params["strategy_mode"] = MODE_LABEL_TO_KEY[radio.value_selected]
            try:
                new_params["rsi_stack_min"] = float(tb_rsi.text)
                new_params["minute_amount_min"] = float(tb_amt.text)
                new_params["volume_ma5_mult"] = float(tb_vol.text)
                new_params["st_entry_window_bars"] = int(float(tb_win.text))
                new_params["atr_take_profit_mult"] = float(tb_atr.text)
                new_params["entry_slippage_bps"] = float(tb_sin.text)
                new_params["exit_slippage_bps"] = float(tb_sout.text)
                new_params["jma_bull_slope_min"] = float(tb_jslope.text)
            except ValueError:
                return

            seq["id"] += 1
            req_id = seq["id"]
            btn.label.set_text("재시뮬 중...")
            fig.canvas.draw_idle()

            def _worker():
                sim = TradeSimulator(raw_df.copy(), new_params)
                result = sim.run()

                def _deliver():
                    if req_id != seq["id"]:
                        return
                    _apply_result(sim, result)

                timer = fig.canvas.new_timer(interval=1)
                timer.single_shot = True
                timer.add_callback(_deliver)
                timer.start()

            threading.Thread(target=_worker, daemon=True).start()

        btn.on_clicked(_on_apply)
        # Prevent widget GC after function returns (matplotlib widget best practice).
        fig._mb_widgets = {
            "radio": radio,
            "btn": btn,
            "tb_rsi": tb_rsi,
            "tb_amt": tb_amt,
            "tb_vol": tb_vol,
            "tb_win": tb_win,
            "tb_atr": tb_atr,
            "tb_sin": tb_sin,
            "tb_sout": tb_sout,
            "tb_jslope": tb_jslope,
        }
        _WIDGET_HOLD.append(fig._mb_widgets)

    # Non-blocking show keeps the Tk main window responsive.
    plt.show(block=False)
    plt.pause(0.001)
