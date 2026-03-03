"""Strategy profile manager dialog and storage helpers."""

from __future__ import annotations

import json
import threading
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk, scrolledtext

PROFILE_PATH = Path(__file__).resolve().parent / "strategy_profiles.json"

PROFILE_KEYS = [
    "st_period",
    "st_multiplier",
    "open_breakout_pct",
    "rsi_14_min",
    "rsi_2_min",
    "rsi_50_min",
    "rsi_stack_min",
    "volume_ma5_mult",
    "minute_amount_min",
    "st_entry_window_bars",
    "atr_period",
    "atr_take_profit_mult",
    "dynamic_rr_min",
    "jma_period",
    "jma_phase",
    "jma_power",
    "jma_st_link_bars",
    "jma_max_round_trips",
    "jma_bull_slope_min",
    "st_max_bars",
    "amount_threshold",
    "super_post_rise_min",
    "st_cross_bars_max",
    "tick_strength_abs_min",
    "tick_strength_rel_min",
    "tick_strength_early_rel_min",
    "tick_strength_ma5_mult",
    "tick_hard_abs_min",
    "tick_hard_rel_min",
    "tick_hard_down_bars_limit",
    "vi_pct",
    "vi_near_ratio",
    "target_pct",
    "stop_pct",
    "entry_slippage_bps",
    "exit_slippage_bps",
]


def _logic_text(mode: str, params: dict) -> str:
    if mode == "supertrend_jma_tickflow":
        return (
            "supertrend_jma_tickflow\n"
            "- tick intensity gate: tick30_count >= tick_strength_abs_min\n"
            "- relative strength: tick30_count / tick30_ma20 >= tick_strength_rel_min\n"
            "- jma up-turn or slope >= jma_bull_slope_min\n"
            "- normal entry when ST up, early entry on ST cross with stronger tick rel\n"
            "- exit same as supertrend_jma (ST down or JMA-down over ATR target)"
        )
    if mode == "supertrend_jma_tickflow_hard":
        return (
            "supertrend_jma_tickflow_hard\n"
            "- hard exclude when tick30_count < tick_hard_abs_min\n"
            "- hard exclude when tick30_count/tick30_ma20 < tick_hard_rel_min\n"
            "- hard exclude when tick30_ma5 < tick30_ma20 or ma5 falling for N bars\n"
            "- then apply supertrend_jma_tickflow entry"
        )
    if mode == "3pct_supertrend":
        return (
            "3pct_supertrend\n"
            "- close crosses above day_open * (1 + open_breakout_pct)\n"
            "- rsi14/rsi2/rsi50 strong thresholds\n"
            "- close_amount_ma5 > close_amount_ma20 and close_amount > amount_threshold\n"
            "- super_post_rise_pct > super_post_rise_min and bars since ST cross < st_cross_bars_max\n"
            "- exit near VI while ST up, or on ST down transition"
        )
    if mode == "supertrend_breakout":
        return (
            "supertrend_breakout\n"
            "- close crosses above supertrend (within st_entry_window_bars)\n"
            "- rsi2 >= rsi14 >= rsi50 and each >= rsi_stack_min\n"
            "- volume >= volume_ma5 * volume_ma5_mult\n"
            "- exit when ATR TP hit OR close below supertrend\n"
            f"- atr_take_profit_mult={params.get('atr_take_profit_mult', 2.0)}"
        )
    return (
        "3pct_breakout\n"
        "- close crosses above day_open * (1 + open_breakout_pct)\n"
        "- recent supertrend cross within st_max_bars\n"
        "- rsi14/rsi2/rsi50 thresholds\n"
        "- amount filter and fixed exit rules(target/stop/time/ST down)"
    )


def _default_profiles(base_params: dict) -> list[dict]:
    profiles = []
    for mode, base_id in [
        ("3pct_breakout", "3pct_breakout"),
        ("3pct_supertrend", "3pct_supertrend"),
        ("supertrend_breakout", "supertrend_breakout"),
        ("supertrend_jma_tickflow", "supertrend_jma_tickflow"),
        ("supertrend_jma_tickflow_hard", "supertrend_jma_tickflow_hard"),
    ]:
        params = {k: base_params.get(k) for k in PROFILE_KEYS if k in base_params}
        profiles.append(
            {
                "id": f"{base_id}_v1",
                "base_id": base_id,
                "version": 1,
                "strategy_mode": mode,
                "params": params,
                "logic_text": _logic_text(mode, params),
            }
        )
    return profiles


def load_profiles(base_params: dict) -> list[dict]:
    if PROFILE_PATH.exists():
        try:
            data = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list) and data:
                return data
        except Exception:
            pass
    profiles = _default_profiles(base_params)
    save_profiles(profiles)
    return profiles


def save_profiles(profiles: list[dict]):
    PROFILE_PATH.write_text(json.dumps(profiles, ensure_ascii=False, indent=2), encoding="utf-8")


def profile_to_params(profile: dict, base_params: dict) -> dict:
    p = dict(base_params)
    p.update(profile.get("params", {}))
    p["strategy_mode"] = profile.get("strategy_mode", p.get("strategy_mode", "3pct_breakout"))
    return p


class StrategyManagerDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("전략 관리자")
        self.geometry("980x640")
        self.configure(bg="#1f1f1f")
        self.profiles = load_profiles(app.params)

        self._build_ui()
        self._refresh_list()

    def _build_ui(self):
        root = ttk.Frame(self)
        root.pack(fill="both", expand=True, padx=8, pady=8)

        left = ttk.Frame(root)
        left.pack(side="left", fill="y")
        right = ttk.Frame(root)
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))

        ttk.Label(left, text="저장 전략 목록").pack(anchor="w")
        self.listbox = tk.Listbox(left, width=32, height=32)
        self.listbox.pack(fill="y", expand=False)
        self.listbox.bind("<<ListboxSelect>>", self._on_select)

        ttk.Button(left, text="목록 새로고침", command=self._refresh_list).pack(fill="x", pady=4)
        ttk.Button(left, text="적용", command=self._apply_selected).pack(fill="x", pady=4)
        ttk.Button(left, text="신규버전 등록(복제)", command=self._clone_new_version).pack(fill="x", pady=4)
        ttk.Button(left, text="검증 실행", command=self._validate_selected).pack(fill="x", pady=4)

        frm = ttk.Frame(right)
        frm.pack(fill="x")
        ttk.Label(frm, text="base_id").grid(row=0, column=0, sticky="e", padx=4, pady=3)
        self.base_id_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.base_id_var, width=24).grid(row=0, column=1, sticky="w", padx=4, pady=3)

        ttk.Label(frm, text="mode").grid(row=0, column=2, sticky="e", padx=4, pady=3)
        self.mode_var = tk.StringVar(value="3pct_breakout")
        self.mode_combo = ttk.Combobox(
            frm,
            textvariable=self.mode_var,
            values=["3pct_breakout", "3pct_supertrend", "supertrend_breakout", "supertrend_jma", "supertrend_jma_tickflow", "supertrend_jma_tickflow_hard"],
            width=20,
            state="readonly",
        )
        self.mode_combo.grid(row=0, column=3, sticky="w", padx=4, pady=3)

        ttk.Label(frm, text="logic").grid(row=1, column=0, sticky="ne", padx=4, pady=3)
        self.logic_text = scrolledtext.ScrolledText(frm, width=70, height=7)
        self.logic_text.grid(row=1, column=1, columnspan=3, sticky="nsew", padx=4, pady=3)

        ttk.Label(frm, text="params(json)").grid(row=2, column=0, sticky="ne", padx=4, pady=3)
        self.params_text = scrolledtext.ScrolledText(frm, width=70, height=14)
        self.params_text.grid(row=2, column=1, columnspan=3, sticky="nsew", padx=4, pady=3)

        ttk.Label(frm, text="검증 결과").grid(row=3, column=0, sticky="ne", padx=4, pady=3)
        self.result_text = scrolledtext.ScrolledText(frm, width=70, height=8)
        self.result_text.grid(row=3, column=1, columnspan=3, sticky="nsew", padx=4, pady=3)

    def _refresh_list(self):
        self.profiles = load_profiles(self.app.params)
        self.listbox.delete(0, "end")
        for p in self.profiles:
            self.listbox.insert("end", p["id"])

    def _selected_profile(self) -> dict | None:
        sel = self.listbox.curselection()
        if not sel:
            return None
        idx = int(sel[0])
        if idx < 0 or idx >= len(self.profiles):
            return None
        return self.profiles[idx]

    def _on_select(self, _event=None):
        p = self._selected_profile()
        if p is None:
            return
        self.base_id_var.set(str(p.get("base_id", "")))
        self.mode_var.set(str(p.get("strategy_mode", "3pct_breakout")))
        self.logic_text.delete("1.0", "end")
        self.logic_text.insert("1.0", p.get("logic_text", _logic_text(self.mode_var.get(), p.get("params", {}))))
        self.params_text.delete("1.0", "end")
        self.params_text.insert("1.0", json.dumps(p.get("params", {}), ensure_ascii=False, indent=2))

    def _profile_from_form(self) -> dict | None:
        try:
            params = json.loads(self.params_text.get("1.0", "end").strip() or "{}")
        except Exception as e:
            messagebox.showerror("오류", f"params JSON 파싱 실패: {e}", parent=self)
            return None
        base_id = self.base_id_var.get().strip()
        if not base_id:
            messagebox.showwarning("경고", "base_id를 입력하세요.", parent=self)
            return None
        mode = self.mode_var.get().strip() or "3pct_breakout"
        logic = self.logic_text.get("1.0", "end").strip() or _logic_text(mode, params)
        return {
            "base_id": base_id,
            "strategy_mode": mode,
            "params": params,
            "logic_text": logic,
        }

    def _clone_new_version(self):
        form = self._profile_from_form()
        if form is None:
            return
        versions = [int(p.get("version", 0)) for p in self.profiles if p.get("base_id") == form["base_id"]]
        next_ver = max(versions) + 1 if versions else 1
        new_profile = {
            "id": f"{form['base_id']}_v{next_ver}",
            "base_id": form["base_id"],
            "version": next_ver,
            "strategy_mode": form["strategy_mode"],
            "params": form["params"],
            "logic_text": form["logic_text"],
        }
        self.profiles.append(new_profile)
        save_profiles(self.profiles)
        self._refresh_list()
        for i, p in enumerate(self.profiles):
            if p["id"] == new_profile["id"]:
                self.listbox.selection_clear(0, "end")
                self.listbox.selection_set(i)
                self.listbox.activate(i)
                self._on_select()
                break
        messagebox.showinfo("완료", f"{new_profile['id']} 등록 완료", parent=self)

    def _apply_selected(self):
        p = self._selected_profile()
        if p is None:
            messagebox.showwarning("경고", "전략을 선택하세요.", parent=self)
            return
        self.app.apply_strategy_profile(p)
        messagebox.showinfo("적용", f"{p['id']} 적용 완료", parent=self)

    def _validate_selected(self):
        p = self._selected_profile()
        if p is None:
            messagebox.showwarning("경고", "전략을 선택하세요.", parent=self)
            return
        self.result_text.delete("1.0", "end")
        self.result_text.insert("1.0", "검증 실행 중... 잠시만 기다리세요.\n")

        def _worker():
            text = self.app.validate_strategy_profile(p)
            self.after(0, lambda: self._set_validate_result(text))

        threading.Thread(target=_worker, daemon=True).start()

    def _set_validate_result(self, text: str):
        self.result_text.delete("1.0", "end")
        self.result_text.insert("1.0", text)
