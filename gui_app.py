"""GUI 애플리케이션 모듈"""

import pandas as pd
import threading
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext

from clipboard_parser import parse_clipboard_text
from db_manager import DBManager
from candle_client import CandleClient
from simulator import TradeSimulator
from chart_painter import plot_simulation
from strategy_manager import StrategyManagerDialog, profile_to_params

STRATEGY_LABEL_TO_KEY = {
    "3%_돌파": "3pct_breakout",
    "3%+supertrend": "3pct_supertrend",
    "supertrend_돌파": "supertrend_breakout",
    "supertrend+jma": "supertrend_jma",
    "supertrend+jma+틱강도": "supertrend_jma_tickflow",
    "supertrend+jma+틱강도(hard)": "supertrend_jma_tickflow_hard",
}
STRATEGY_KEY_TO_LABEL = {v: k for k, v in STRATEGY_LABEL_TO_KEY.items()}


def get_last_business_day(target_date) -> object:
    import datetime as dt_mod
    """기준일의 직전 영업일 반환 (주말 및 공휴일 제외)"""
    holidays = [
        dt_mod.date(target_date.year, 1, 1),    # 신정
        dt_mod.date(target_date.year, 3, 1),    # 3.1절
        dt_mod.date(target_date.year, 3, 2),    # 3.2 대체공휴일
        dt_mod.date(target_date.year, 5, 1),    # 근로자의 날
        dt_mod.date(target_date.year, 5, 5),    # 어린이날
        dt_mod.date(target_date.year, 5, 6),    # 대체공휴일
        dt_mod.date(target_date.year, 6, 6),    # 현충일
        dt_mod.date(target_date.year, 9, 16),   # 추석
        dt_mod.date(target_date.year, 9, 17),   # 추석
        dt_mod.date(target_date.year, 9, 18),   # 추석
        dt_mod.date(target_date.year, 10, 1),   # 국군의날
        dt_mod.date(target_date.year, 10, 3),   # 개천절
        dt_mod.date(target_date.year, 10, 9),   # 한글날
        dt_mod.date(target_date.year, 12, 25),  # 성탄절
    ]
    
    current_day = target_date - dt_mod.timedelta(days=1)
    
    # 5: 토요일, 6: 일요일
    while current_day.weekday() >= 5 or current_day in holidays:
        current_day -= dt_mod.timedelta(days=1)
        
    return current_day


class SimulatorApp:
    def __init__(self, root: tk.Tk, db: DBManager,
                 candle: CandleClient, params: dict):
        self.root = root
        self.db = db
        self.candle = candle
        self.params = params

        self.root.title("Morning Break Trading Simulator")
        self.root.geometry("1200x800")
        self.root.configure(bg='#1e1e1e')

        self.stocks: list[dict] = []
        self.stock_info: dict = {}
        current_mode = str(self.params.get('strategy_mode', '3pct_breakout'))
        current_label = STRATEGY_KEY_TO_LABEL.get(current_mode, '3%_돌파')
        self.strategy_var = tk.StringVar(value=current_label)

        self._build_ui()

    # ─── UI 구성 ───────────────────────────────
    def _build_ui(self):
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('Treeview', background='#2d2d2d', foreground='white',
                        fieldbackground='#2d2d2d', rowheight=24)
        style.configure('Treeview.Heading', background='#404040',
                        foreground='white', font=('맑은 고딕', 9, 'bold'))

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill='both', expand=True, padx=5, pady=5)

        # 탭1: 포착종목
        self._build_stocks_tab()
        # 탭2: 파라미터
        self._build_params_tab()
        # 탭3: 결과
        self._build_results_tab()
        # 로그
        self._build_log()

    def _build_stocks_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text='포착종목')

        btn = ttk.Frame(tab)
        btn.pack(fill='x', padx=5, pady=5)

        self.sim_date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        self.sim_time_var = tk.StringVar(value="09:00")

        ttk.Label(btn, text="기준일자:").pack(side='left', padx=(5, 2))
        ttk.Entry(btn, textvariable=self.sim_date_var, width=12).pack(side='left')
        ttk.Label(btn, text="시간:").pack(side='left', padx=(5, 2))
        ttk.Entry(btn, textvariable=self.sim_time_var, width=6).pack(side='left', padx=(0, 10))
        ttk.Label(btn, text="전략:").pack(side='left', padx=(2, 2))
        self.strategy_combo_top = ttk.Combobox(
            btn,
            textvariable=self.strategy_var,
            values=list(STRATEGY_LABEL_TO_KEY.keys()),
            state='readonly',
            width=16,
        )
        self.strategy_combo_top.pack(side='left', padx=(0, 10))

        ttk.Button(btn, text="📋 클립보드 가져오기",
                   command=self._load_clipboard).pack(side='left', padx=3)
        ttk.Button(btn, text="🔍 코드 조회",
                   command=self._lookup_codes).pack(side='left', padx=3)
        ttk.Button(btn, text="📊 전체 시뮬레이션",
                   command=self._run_all).pack(side='left', padx=3)
        ttk.Button(btn, text="전략관리자",
                   command=self._open_strategy_manager).pack(side='left', padx=3)

        cols = ('code', 'name', 'market', 'pct_1m', 'pct_3m',
                'pct_7h', 'max_pct', 'volume', 'sector')
        hdrs = {
            'code': ('코드', 70), 'name': ('종목명', 120),
            'market': ('시장', 60), 'pct_1m': ('1분%', 70),
            'pct_3m': ('3분%', 70), 'pct_7h': ('7시간%', 80),
            'max_pct': ('최고%', 70), 'volume': ('거래량', 100),
            'sector': ('섹터', 120),
        }

        frame = ttk.Frame(tab)
        frame.pack(fill='both', expand=True, padx=5, pady=5)
        self.tree = ttk.Treeview(frame, columns=cols, show='headings')
        for c, (t, w) in hdrs.items():
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor='center')

        sb = ttk.Scrollbar(frame, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        self.tree.pack(fill='both', expand=True)
        self.tree.bind('<Double-1>', self._on_stock_dblclick)

    def _build_params_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text='매매설정')

        frame = ttk.Frame(tab)
        frame.pack(fill='both', expand=True, padx=20, pady=20)

        ttk.Label(frame, text='전략 선택').grid(row=0, column=0,
                                               sticky='e', padx=10, pady=4)
        self.strategy_combo = ttk.Combobox(
            frame,
            textvariable=self.strategy_var,
            values=list(STRATEGY_LABEL_TO_KEY.keys()),
            state='readonly',
            width=18,
        )
        self.strategy_combo.grid(row=0, column=1, sticky='w', padx=10, pady=4)

        self.param_vars = {}
        layout = [
            ("SuperTrend 기간", 'st_period'),
            ("SuperTrend 승수", 'st_multiplier'),
            ("시가돌파 %", 'open_breakout_pct'),
            ("RSI(14) 최소", 'rsi_14_min'),
            ("RSI(2) 최소", 'rsi_2_min'),
            ("RSI(50) 최소", 'rsi_50_min'),
            ("RSI stack min", 'rsi_stack_min'),
            ("Volume/MA5 mult", 'volume_ma5_mult'),
            ("Minute amount min", 'minute_amount_min'),
            ("ST entry window", 'st_entry_window_bars'),
            ("ATR period", 'atr_period'),
            ("ATR TP mult", 'atr_take_profit_mult'),
            ("Dynamic RR min", 'dynamic_rr_min'),
            ("JMA period", 'jma_period'),
            ("JMA phase", 'jma_phase'),
            ("JMA power", 'jma_power'),
            ("JMA-ST link bars", 'jma_st_link_bars'),
            ("JMA max trades", 'jma_max_round_trips'),
            ("JMA bull slope", 'jma_bull_slope_min'),
            ("ST 경과봉 제한", 'st_max_bars'),
            ("거래대금 기준", 'amount_threshold'),
            ("ST post rise %", 'super_post_rise_min'),
            ("ST cross bars max", 'st_cross_bars_max'),
            ("Tick abs min", 'tick_strength_abs_min'),
            ("Tick rel min", 'tick_strength_rel_min'),
            ("Tick early rel", 'tick_strength_early_rel_min'),
            ("Tick/MA5 mult", 'tick_strength_ma5_mult'),
            ("Tick hard abs", 'tick_hard_abs_min'),
            ("Tick hard rel", 'tick_hard_rel_min'),
            ("Tick hard down bars", 'tick_hard_down_bars_limit'),
            ("VI 경고 %", 'vi_pct'),
            ("VI near ratio", 'vi_near_ratio'),
            ("목표수익 %", 'target_pct'),
            ("손절 %", 'stop_pct'),
        ]

        for i, (label, key) in enumerate(layout):
            ttk.Label(frame, text=label).grid(row=i + 1, column=0,
                                               sticky='e', padx=10, pady=4)
            var = tk.StringVar(value=str(self.params.get(key, '')))
            self.param_vars[key] = var
            ttk.Entry(frame, textvariable=var, width=15).grid(
                row=i + 1, column=1, sticky='w', padx=10, pady=4)

        ttk.Button(frame, text="적용",
                   command=self._apply_params).grid(
            row=len(layout) + 1, column=0, columnspan=2, pady=15)

    def _build_results_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text='시뮬결과')

        cols = (
            'name', 'code', 'mode', 'trades', 'win_rate',
            'avg_pnl', 'total_pnl', 'total_gross_pnl', 'avg_cost_pct',
            'base_total_pnl', 'delta_vs_base', 'max_profit', 'max_loss'
        )
        hdrs = {
            'name': ('종목명', 120), 'code': ('코드', 70),
            'mode': ('전략', 130),
            'trades': ('거래수', 60), 'win_rate': ('승률%', 70),
            'avg_pnl': ('평균%', 80), 'total_pnl': ('총손익%', 80),
            'total_gross_pnl': ('총총손익%', 90), 'avg_cost_pct': ('평균비용%', 90),
            'base_total_pnl': ('기준손익%', 90), 'delta_vs_base': ('비교Δ%', 80),
            'max_profit': ('최대+', 80), 'max_loss': ('최대-', 80),
        }
        self.result_tree = ttk.Treeview(tab, columns=cols, show='headings')
        for c, (t, w) in hdrs.items():
            self.result_tree.heading(c, text=t)
            self.result_tree.column(c, width=w, anchor='center')

        sb = ttk.Scrollbar(tab, orient='vertical',
                            command=self.result_tree.yview)
        self.result_tree.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        self.result_tree.pack(fill='both', expand=True, padx=5, pady=5)
        self.result_tree.bind('<Double-1>', self._on_result_dblclick)

    def _build_log(self):
        lf = ttk.LabelFrame(self.root, text="로그")
        lf.pack(fill='x', padx=5, pady=5)
        self.log = scrolledtext.ScrolledText(
            lf, height=6, bg='#1a1a1a', fg='#00ff00',
            font=('Consolas', 9))
        self.log.pack(fill='x', padx=3, pady=3)

    # ─── 로그 ──────────────────────────────────
    def _print(self, msg: str):
        if threading.current_thread() is threading.main_thread():
            self._append_log(msg)
            return
        self.root.after(0, lambda m=msg: self._append_log(m))

    def _append_log(self, msg: str):
        ts = datetime.now().strftime('%H:%M:%S')
        self.log.insert('end', f"[{ts}] {msg}\n")
        self.log.see('end')

    # ─── 액션 ──────────────────────────────────
    def _load_clipboard(self):
        try:
            text = self.root.clipboard_get()
        except Exception:
            messagebox.showwarning("경고", "클립보드 비어있음")
            return

        self.stocks = parse_clipboard_text(text)
        if not self.stocks:
            messagebox.showwarning("경고", "파싱 결과 없음")
            return

        self._print(f"클립보드 {len(self.stocks)}개 종목 파싱")
        self._refresh_tree()

    def _lookup_codes(self):
        if not self.stocks:
            messagebox.showwarning("경고", "먼저 클립보드 가져오기")
            return
        names = [s['name'] for s in self.stocks]
        try:
            self.stock_info = self.db.lookup_stock_codes(names)
        except Exception as e:
            messagebox.showerror("DB 오류", str(e))
            return
        self._print(f"코드 조회 {len(self.stock_info)}/{len(names)}")
        self._refresh_tree()

    def _refresh_tree(self):
        self.tree.delete(*self.tree.get_children())
        for s in self.stocks:
            info = self.stock_info.get(s['name'], {})
            self.tree.insert('', 'end', values=(
                info.get('code', '?'), s['name'],
                info.get('market', ''),
                f"{s['pct_1m']:+.2f}", f"{s['pct_3m']:+.2f}",
                f"{s['pct_7h']:+.2f}", f"{s['max_pct']:+.2f}",
                f"{s['volume']:,}", info.get('sector', ''),
            ))

    def _apply_params(self):
        self.params['strategy_mode'] = STRATEGY_LABEL_TO_KEY.get(
            self.strategy_var.get(), '3pct_breakout'
        )
        for key, var in self.param_vars.items():
            try:
                v = float(var.get())
                if key in ('st_period', 'st_max_bars', 'atr_period', 'st_entry_window_bars', 'jma_period', 'jma_phase', 'jma_power', 'jma_st_link_bars', 'jma_max_round_trips', 'st_cross_bars_max', 'tick_hard_down_bars_limit'):
                    v = int(v)
                elif key == 'amount_threshold':
                    v = int(v)
                self.params[key] = v
            except ValueError:
                pass
        self._print(f"파라미터 적용 완료")

    def _open_strategy_manager(self):
        StrategyManagerDialog(self)

    def apply_strategy_profile(self, profile: dict):
        merged = profile_to_params(profile, self.params)
        mode = str(merged.get("strategy_mode", "3pct_breakout"))
        self.strategy_var.set(STRATEGY_KEY_TO_LABEL.get(mode, "3%_돌파"))
        for key, var in self.param_vars.items():
            if key in merged:
                var.set(str(merged[key]))
        self._apply_params()
        self._print(f"전략 프로필 적용: {profile.get('id', 'unknown')}")

    def _selected_stock_triplet(self) -> tuple[str, str, str] | None:
        sel = self.tree.selection()
        if not sel:
            return None
        vals = self.tree.item(sel[0], "values")
        if not vals:
            return None
        code, name = vals[0], vals[1]
        if not code or code == "?":
            return None
        market = self.stock_info.get(name, {}).get("market", "")
        return code, name, market

    def _download_filtered_candles(self, code: str) -> pd.DataFrame:
        target_dt = pd.to_datetime(self.sim_date_var.get()).date()
        prev_dt = get_last_business_day(target_dt)
        stop_time_req = prev_dt.strftime("%Y%m%d140000")
        df = self.candle.download_minute(code, self.params.get("tick", 1), stop_time=stop_time_req)
        if df.empty:
            return df
        return self._filter_candle_data(df)

    def validate_strategy_profile(self, profile: dict) -> str:
        stock = self._selected_stock_triplet()
        if stock is None:
            return "검증 실패: 포착종목 탭에서 종목을 먼저 선택하세요."
        code, name, market = stock
        df = self._download_filtered_candles(code)
        if df.empty:
            return f"검증 실패: {name}({code}) 데이터가 없습니다."

        params = profile_to_params(profile, self.params)
        mode_req = str(params.get("strategy_mode", "3pct_breakout"))
        if mode_req == "supertrend_jma_tickflow":
            target_dt = pd.to_datetime(self.sim_date_var.get()).date()
            prev_dt = get_last_business_day(target_dt)
            stop_time_req = prev_dt.strftime("%Y%m%d140000")
            tick_size = int(params.get("tick_strength_tick", self.params.get("tick_strength_tick", 30)))
            df_tick = self.candle.download_tick(code, tick=tick_size, stop_time=stop_time_req)
            if not df_tick.empty:
                df_tick = self._filter_candle_data(df_tick)
            df = self._attach_tick_intensity(df, df_tick)
        sim = TradeSimulator(df, {**params, "market": market})
        result = sim.run()
        return (
            f"전략: {profile.get('id', 'unknown')}\n"
            f"종목: {name}({code})\n"
            f"거래수: {result['total_trades']}\n"
            f"승률: {result['win_rate']:.2f}%\n"
            f"총손익: {result['total_pnl']:+.2f}%\n"
            f"평균손익: {result['avg_pnl']:+.2f}%\n"
            f"최대이익: {result['max_profit']:+.2f}%\n"
            f"최대손실: {result['max_loss']:+.2f}%\n"
            f"평균비용: {result.get('avg_cost_pct', 0):.3f}%"
        )

    def _on_stock_dblclick(self, _event):
        self._apply_params()
        sel = self.tree.selection()
        if not sel:
            return
        vals = self.tree.item(sel[0], 'values')
        code, name = vals[0], vals[1]
        if not code or code == '?':
            messagebox.showwarning("경고", "코드 조회 먼저")
            return
        self._print(f"[{name}({code})] 시뮬레이션 시작...")
        threading.Thread(target=self._sim_one, args=(code, name, self.stock_info.get(name, {}).get('market', '')),
                        daemon=True).start()

    def _on_result_dblclick(self, _event):
        self._apply_params()
        sel = self.result_tree.selection()
        if not sel:
            return
        vals = self.result_tree.item(sel[0], 'values')
        code, name = vals[1], vals[0]
        if code:
            threading.Thread(target=self._sim_one, args=(code, name, self.stock_info.get(name, {}).get('market', '')),
                            daemon=True).start()

    def _filter_candle_data(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty or 'datetime' not in df.columns:
            return df
        
        target_date_str = self.sim_date_var.get().replace('-', '')
        try:
            target_dt = datetime.strptime(target_date_str, "%Y%m%d").date()
        except ValueError:
            return df
            
        dates = df['datetime'].dt.date.unique()
        dates = sorted([d for d in dates if d <= target_dt])
        
        if not dates:
            return pd.DataFrame()
            
        target_date = dates[-1]
        prev_date = dates[-2] if len(dates) >= 2 else target_date
        
        start_time = pd.to_datetime(f"{prev_date} 14:00:00")
        end_time = pd.to_datetime(f"{target_date} 15:20:00")
        
        mask = (df['datetime'] >= start_time) & (df['datetime'] <= end_time)
        return df[mask].copy().reset_index(drop=True)

    @staticmethod
    def _attach_tick_intensity(df_minute: pd.DataFrame, df_tick: pd.DataFrame) -> pd.DataFrame:
        """분봉 시간축에 틱캔들 발생 건수를 동기화하고 MA5/20을 계산한다."""
        out = df_minute.copy()
        out["tick30_count"] = 0.0
        out["tick30_ma5"] = 0.0
        out["tick30_ma20"] = 0.0
        if df_tick is None or df_tick.empty or "datetime" not in df_tick.columns:
            return out

        tdf = df_tick.copy()
        tdf["minute"] = tdf["datetime"].dt.floor("min")
        count_per_min = tdf.groupby("minute").size().rename("tick30_count")

        out["minute"] = out["datetime"].dt.floor("min")
        out = out.merge(count_per_min, on="minute", how="left", suffixes=("", "_new"))
        if "tick30_count_new" in out.columns:
            out["tick30_count"] = pd.to_numeric(out["tick30_count_new"], errors="coerce").fillna(0.0)
            out = out.drop(columns=["tick30_count_new"])
        else:
            out["tick30_count"] = pd.to_numeric(out["tick30_count"], errors="coerce").fillna(0.0)

        out["tick30_ma5"] = out["tick30_count"].rolling(5, min_periods=1).mean()
        out["tick30_ma20"] = out["tick30_count"].rolling(20, min_periods=1).mean()
        return out.drop(columns=["minute"])

    def _loss_suggestion(self, trade: dict) -> tuple[str, str]:
        """Return (root_cause, suggestion) for a losing trade."""
        pnl = float(trade.get("pnl_pct", 0.0))
        exit_reason = str(trade.get("reason", ""))
        entry_reason = str(trade.get("entry_reason", ""))
        hold = int(trade.get("holding_bars", 0))
        tick = trade.get("entry_tick30")
        tick_ma20 = trade.get("entry_tick30_ma20")
        slope = trade.get("entry_jma_slope")

        if "ST_REV_DOWN" in exit_reason or "ST_BREAKDOWN" in exit_reason:
            if hold <= 5:
                return (
                    "진입 직후 추세 반전",
                    "ST 전환 직후 1봉 대기(confirm) 또는 tick_hard_rel_min 상향으로 초기 페이크 진입 축소",
                )
            return (
                "상승 지속성 부족",
                "tick_hard_down_bars_limit 상향(2→3)으로 틱 둔화 구간 진입 차단",
            )
        if "STOP" in exit_reason:
            return ("손절 트리거", "VI 근접/급등 후 눌림 진입 차단 강화, st_window 축소 검토")
        if "TIME_CLOSE" in exit_reason:
            return ("장마감 청산", "수익요인과 직접 연관 낮음: 시간청산 규칙 영향(개선 우선순위 낮음)")

        if tick is not None and tick_ma20 not in (None, 0):
            rel = float(tick) / float(tick_ma20)
            if rel < float(self.params.get("tick_hard_rel_min", 1.15)):
                return ("약한 틱강도 진입", "tick_hard_rel_min 상향 또는 tick_hard_abs_min 상향")
        if slope is not None and float(slope) < float(self.params.get("jma_bull_slope_min", 0.15)):
            return ("JMA 기울기 약함", "jma_bull_slope_min 상향으로 약한 반등 진입 배제")
        if pnl > -0.3:
            return ("미세 손실/비용 구간", "수익요인과 직접 연관 낮음: 슬리피지/비용 최적화 검토")
        return ("기타", f"entry={entry_reason[:80]} / exit={exit_reason[:40]} 기반 규칙 재검토")

    def _sim_one(self, code: str, name: str, market: str = ""):
        try:
            target_dt = pd.to_datetime(self.sim_date_var.get()).date()
            prev_dt = get_last_business_day(target_dt)
            stop_time_req = prev_dt.strftime("%Y%m%d140000")
            
            df = self.candle.download_minute(code, self.params.get('tick', 1), stop_time=stop_time_req)
            if df.empty:
                self._print(f"[{name}] 데이터 없음")
                return

            df = self._filter_candle_data(df)
            if df.empty:
                self._print(f"[{name}] 조건에 맞는 시간대 데이터 없음")
                return

            tick_size = int(self.params.get("tick_strength_tick", 30))
            df_tick = self.candle.download_tick(code, tick=tick_size, stop_time=stop_time_req)
            if not df_tick.empty:
                df_tick = self._filter_candle_data(df_tick)
                self._print(f"[{name}] {tick_size}틱 {len(df_tick)}봉 수집")
            else:
                self._print(f"[{name}] {tick_size}틱 데이터 없음(서버 미지원/무응답)")
            df_plot = self._attach_tick_intensity(df, df_tick)

            self._print(f"[{name}] {len(df)}봉 추출, 시뮬 시작")
            mode_req = str(self.params.get("strategy_mode", "3pct_breakout"))
            sim_input_df = df_plot if mode_req in ("supertrend_jma_tickflow", "supertrend_jma_tickflow_hard") else df
            sim = TradeSimulator(sim_input_df, {**self.params, 'market': market})
            self._print(f"[{name}] 전략={sim.params.get('strategy_mode', '3pct_breakout')}")
            result = sim.run()
            if not sim.df.empty:
                sync_cols = ["datetime", "tick30_count", "tick30_ma5", "tick30_ma20"]
                # Avoid duplicate-column merge errors in tickflow mode.
                if "tick30_count" not in sim.df.columns:
                    sim.df = sim.df.merge(df_plot[sync_cols], on="datetime", how="left")
                for c in ("tick30_count", "tick30_ma5", "tick30_ma20"):
                    if c in sim.df.columns:
                        sim.df[c] = pd.to_numeric(sim.df[c], errors="coerce").fillna(0.0)
            mode_now = str(sim.params.get("strategy_mode", "3pct_breakout"))
            if mode_now in ("supertrend_jma_tickflow", "supertrend_jma_tickflow_hard"):
                base_params = {**self.params, "market": market, "strategy_mode": "supertrend_jma"}
                base_sim = TradeSimulator(df_plot.copy(), base_params)
                base_result = base_sim.run()
                result["base_total_pnl"] = float(base_result.get("total_pnl", 0.0))
                result["delta_vs_base"] = float(result.get("total_pnl", 0.0) - result["base_total_pnl"])
                self._print(
                    f"[{name}] 비교(supertrend_jma): {result['base_total_pnl']:+.2f}% "
                    f"Δ {result['delta_vs_base']:+.2f}%"
                )
            else:
                result["base_total_pnl"] = float("nan")
                result["delta_vs_base"] = float("nan")

            self._print(f"[{name}] 거래:{result['total_trades']}건 "
                        f"승률:{result['win_rate']:.1f}% "
                        f"순:{result['total_pnl']:+.2f}% "
                        f"총:{result.get('total_gross_pnl', 0.0):+.2f}% "
                        f"비용평균:{result.get('avg_cost_pct', 0.0):.3f}%")

            for t in result['trades']:
                self._print(
                    f"  {t['entry_time'].strftime('%H:%M')} "
                    f"{t['entry_price']:,.0f} → "
                    f"{t['exit_time'].strftime('%H:%M')} "
                    f"{t['exit_price']:,.0f} "
                    f"({t['pnl_pct']:+.2f}%) [{t['reason']}]")

            self.root.after(0, lambda: plot_simulation(
                sim.df,
                sim.signals,
                sim.trades,
                name,
                code,
                strategy_mode=str(sim.params.get('strategy_mode', '3pct_breakout')),
                lock_ranges=sim.lock_ranges,
                rejection_logs=getattr(sim, "entry_rejections", []),
                raw_df=df,
                base_params={**sim.params},
                enable_live_controls=False,
            ))

        except Exception as e:
            self._print(f"[{name}] 오류: {e}")

    def _run_all(self):
        if not self.stock_info:
            messagebox.showwarning("경고", "코드 조회 먼저")
            return
        self._apply_params()
        self.result_tree.delete(*self.result_tree.get_children())
        self._print("=== 전체 시뮬레이션 ===")
        threading.Thread(target=self._batch, daemon=True).start()

    def _batch(self):
        results = []
        losing_cases = []
        for s in self.stocks:
            info = self.stock_info.get(s['name'])
            if not info:
                continue
            code, name = info['code'], s['name']
            try:
                target_dt = pd.to_datetime(self.sim_date_var.get()).date()
                prev_dt = get_last_business_day(target_dt)
                stop_time_req = prev_dt.strftime("%Y%m%d140000")
                
                df = self.candle.download_minute(
                    code, self.params.get('tick', 1), stop_time=stop_time_req)
                if df.empty:
                    continue
                
                df = self._filter_candle_data(df)
                if df.empty:
                    continue

                mode_now = str(self.params.get("strategy_mode", "3pct_breakout"))
                need_tick = mode_now in ("supertrend_jma_tickflow", "supertrend_jma_tickflow_hard")
                if need_tick:
                    tick_size = int(self.params.get("tick_strength_tick", 30))
                    df_tick = self.candle.download_tick(code, tick=tick_size, stop_time=stop_time_req)
                    if not df_tick.empty:
                        df_tick = self._filter_candle_data(df_tick)
                    df_sim = self._attach_tick_intensity(df, df_tick)
                else:
                    df_sim = df

                sim = TradeSimulator(df_sim, {**self.params, 'market': info.get('market', '')})
                r = sim.run()
                r['name'] = name
                r['code'] = code
                r['mode'] = mode_now
                if mode_now in ("supertrend_jma_tickflow", "supertrend_jma_tickflow_hard"):
                    base_sim = TradeSimulator(
                        df_sim.copy(),
                        {**self.params, 'market': info.get('market', ''), "strategy_mode": "supertrend_jma"},
                    )
                    base_r = base_sim.run()
                    r["base_total_pnl"] = float(base_r.get("total_pnl", 0.0))
                    r["delta_vs_base"] = float(r.get("total_pnl", 0.0) - r["base_total_pnl"])
                else:
                    r["base_total_pnl"] = float("nan")
                    r["delta_vs_base"] = float("nan")
                results.append(r)
                for t in r.get("trades", []):
                    if float(t.get("pnl_pct", 0.0)) < 0:
                        cause, suggestion = self._loss_suggestion(t)
                        losing_cases.append(
                            {
                                "name": name,
                                "code": code,
                                "pnl": float(t.get("pnl_pct", 0.0)),
                                "cause": cause,
                                "suggestion": suggestion,
                                "entry_reason": str(t.get("entry_reason", "")),
                                "exit_reason": str(t.get("reason", "")),
                            }
                        )

                self._print(f"[{name}] {r['total_trades']}건 "
                            f"{r['total_pnl']:+.2f}%")

                self.root.after(0, lambda r=r: self.result_tree.insert(
                    '', 'end', values=(
                        r['name'], r['code'], r.get('mode', ''),
                        r['total_trades'],
                        f"{r['win_rate']:.1f}", f"{r['avg_pnl']:+.2f}",
                        f"{r['total_pnl']:+.2f}", f"{r.get('total_gross_pnl', 0.0):+.2f}",
                        f"{r.get('avg_cost_pct', 0.0):.3f}",
                        (f"{r['base_total_pnl']:+.2f}" if pd.notna(r.get('base_total_pnl')) else "-"),
                        (f"{r['delta_vs_base']:+.2f}" if pd.notna(r.get('delta_vs_base')) else "-"),
                        f"{r['max_profit']:+.2f}",
                        f"{r['max_loss']:+.2f}")))
            except Exception as e:
                self._print(f"[{name}] 오류: {e}")

        if results:
            tp = sum(r['total_pnl'] for r in results)
            tgp = sum(r.get('total_gross_pnl', 0.0) for r in results)
            tt = sum(r['total_trades'] for r in results)
            w = sum(1 for r in results if r['total_pnl'] > 0)
            avg_cost = float(pd.Series([r.get("avg_cost_pct", 0.0) for r in results]).mean())
            self._print(
                f"\n=== 종합: {len(results)}종목, {tt}거래, "
                f"종목승률 {w}/{len(results)}, 순손익합 {tp:+.2f}% / 총손익합 {tgp:+.2f}% / 평균비용 {avg_cost:.3f}% ===")

            # Summary row in result table for quick strategy-level comparison.
            self.root.after(0, lambda: self.result_tree.insert(
                '', 'end', values=(
                    "===TOTAL===",
                    "-",
                    str(self.params.get("strategy_mode", "")),
                    tt,
                    f"{(w / len(results) * 100.0):.1f}",
                    f"{(tp / max(tt, 1)):+.2f}",
                    f"{tp:+.2f}",
                    f"{tgp:+.2f}",
                    f"{avg_cost:.3f}",
                    "-",
                    "-",
                    "-",
                    "-",
                )))

            if losing_cases:
                losing_cases = sorted(losing_cases, key=lambda x: x["pnl"])
                self._print("=== 손실 거래 원인/방지 제안(상위 5) ===")
                for lc in losing_cases[:5]:
                    self._print(
                        f"[{lc['name']}({lc['code']}) {lc['pnl']:+.2f}%] "
                        f"원인: {lc['cause']} | 제안: {lc['suggestion']} | "
                        f"entry={lc['entry_reason']} / exit={lc['exit_reason']}"
                    )
