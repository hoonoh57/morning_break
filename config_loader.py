"""설정 파일 로더"""

import configparser
import os
import sys


def load_config(path: str = None) -> configparser.ConfigParser:
    """config.ini 로드. 없으면 example에서 복사 안내"""
    if path is None:
        base = os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(base, "config.ini")

    if not os.path.exists(path):
        print(f"[ERROR] {path} 파일이 없습니다.")
        print("  → config.ini.example을 config.ini로 복사 후 설정하세요.")
        sys.exit(1)

    cfg = configparser.ConfigParser()
    cfg.read(path, encoding="utf-8")
    return cfg


def get_mysql_config(cfg: configparser.ConfigParser) -> dict:
    return {
        "host": cfg.get("mysql", "host", fallback="localhost"),
        "port": cfg.getint("mysql", "port", fallback=3306),
        "user": cfg.get("mysql", "user", fallback="root"),
        "password": cfg.get("mysql", "password", fallback=""),
        "database": cfg.get("mysql", "database", fallback="stock_information"),
        "charset": cfg.get("mysql", "charset", fallback="utf8mb4"),
    }


def get_server_config(cfg: configparser.ConfigParser) -> dict:
    return {
        "base_url": cfg.get("server", "base_url", fallback="http://localhost:8082"),
        "timeout": cfg.getint("server", "timeout", fallback=30),
    }


def get_candle_config(cfg: configparser.ConfigParser) -> dict:
    return {
        "tick": cfg.getint("candle", "tick", fallback=1),
        "tick_strength_tick": cfg.getint("candle", "tick_strength_tick", fallback=30),
    }


def get_strategy_params(cfg: configparser.ConfigParser) -> dict:
    return {
        "strategy_mode": cfg.get("strategy", "strategy_mode", fallback="3pct_breakout"),
        "st_period": cfg.getint("strategy", "st_period", fallback=14),
        "st_multiplier": cfg.getfloat("strategy", "st_multiplier", fallback=3.0),
        "open_breakout_pct": cfg.getfloat("strategy", "open_breakout_pct", fallback=3.0),
        "rsi_14_min": cfg.getfloat("strategy", "rsi_14_min", fallback=60),
        "rsi_2_min": cfg.getfloat("strategy", "rsi_2_min", fallback=80),
        "rsi_50_min": cfg.getfloat("strategy", "rsi_50_min", fallback=55),
        "rsi_stack_min": cfg.getfloat("strategy", "rsi_stack_min", fallback=55),
        "volume_ma5_mult": cfg.getfloat("strategy", "volume_ma5_mult", fallback=2.0),
        "minute_amount_min": cfg.getfloat("strategy", "minute_amount_min", fallback=200000000),
        "st_entry_window_bars": cfg.getint("strategy", "st_entry_window_bars", fallback=20),
        "atr_period": cfg.getint("strategy", "atr_period", fallback=14),
        "atr_take_profit_mult": cfg.getfloat("strategy", "atr_take_profit_mult", fallback=2.0),
        "supertrend_exit_mode": cfg.get("strategy", "supertrend_exit_mode", fallback="trend_only"),
        "dynamic_rr_min": cfg.getfloat("strategy", "dynamic_rr_min", fallback=1.2),
        "jma_period": cfg.getint("strategy", "jma_period", fallback=20),
        "jma_phase": cfg.getint("strategy", "jma_phase", fallback=50),
        "jma_power": cfg.getint("strategy", "jma_power", fallback=2),
        "jma_st_link_bars": cfg.getint("strategy", "jma_st_link_bars", fallback=60),
        "jma_max_round_trips": cfg.getint("strategy", "jma_max_round_trips", fallback=2),
        "jma_bull_slope_min": cfg.getfloat("strategy", "jma_bull_slope_min", fallback=0.15),
        "st_max_bars": cfg.getint("strategy", "st_max_bars", fallback=5),
        "amount_threshold": cfg.getfloat("strategy", "amount_threshold", fallback=200000000),
        "super_post_rise_min": cfg.getfloat("strategy", "super_post_rise_min", fallback=1.0),
        "st_cross_bars_max": cfg.getint("strategy", "st_cross_bars_max", fallback=10),
        "tick_strength_abs_min": cfg.getfloat("strategy", "tick_strength_abs_min", fallback=8.0),
        "tick_strength_rel_min": cfg.getfloat("strategy", "tick_strength_rel_min", fallback=1.20),
        "tick_strength_early_rel_min": cfg.getfloat("strategy", "tick_strength_early_rel_min", fallback=1.60),
        "tick_strength_ma5_mult": cfg.getfloat("strategy", "tick_strength_ma5_mult", fallback=1.00),
        "tick_hard_abs_min": cfg.getfloat("strategy", "tick_hard_abs_min", fallback=6.0),
        "tick_hard_rel_min": cfg.getfloat("strategy", "tick_hard_rel_min", fallback=1.15),
        "tick_hard_down_bars_limit": cfg.getint("strategy", "tick_hard_down_bars_limit", fallback=2),
    }


def get_exit_params(cfg: configparser.ConfigParser) -> dict:
    return {
        "vi_pct": cfg.getfloat("exit", "vi_pct", fallback=10.0),
        "vi_reentry_ban_ratio": cfg.getfloat("exit", "vi_reentry_ban_ratio", fallback=0.98),
        "target_pct": cfg.getfloat("exit", "target_pct", fallback=8.0),
        "stop_pct": cfg.getfloat("exit", "stop_pct", fallback=-3.0),
        "close_time": cfg.getint("exit", "close_time", fallback=1515),
        "vi_near_ratio": cfg.getfloat("exit", "vi_near_ratio", fallback=0.98),
    }


def get_execution_params(cfg: configparser.ConfigParser) -> dict:
    return {
        "fill_next_bar": cfg.getboolean("execution", "fill_next_bar", fallback=True),
        "entry_order_type": cfg.get("execution", "entry_order_type", fallback="stop_limit"),
        "exit_order_type": cfg.get("execution", "exit_order_type", fallback="midpoint"),
        "stop_limit_buffer_pct": cfg.getfloat("execution", "stop_limit_buffer_pct", fallback=0.25),
        "entry_slippage_bps": cfg.getfloat("execution", "entry_slippage_bps", fallback=3.0),
        "exit_slippage_bps": cfg.getfloat("execution", "exit_slippage_bps", fallback=2.0),
        "broker_fee_buy_rate": cfg.getfloat("execution", "broker_fee_buy_rate", fallback=0.00015),
        "broker_fee_sell_rate": cfg.getfloat("execution", "broker_fee_sell_rate", fallback=0.00015),
        "sell_tax_kospi_rate": cfg.getfloat("execution", "sell_tax_kospi_rate", fallback=0.0015),
        "sell_tax_kosdaq_rate": cfg.getfloat("execution", "sell_tax_kosdaq_rate", fallback=0.0015),
        "sell_tax_default_rate": cfg.getfloat("execution", "sell_tax_default_rate", fallback=0.0015),
    }
