"""진입점"""

import matplotlib
matplotlib.use('TkAgg')
import matplotlib.pyplot as plt
import tkinter as tk

from config_loader import (
    load_config, get_mysql_config, get_server_config,
    get_candle_config, get_strategy_params, get_exit_params,
    get_execution_params,
)
from db_manager import DBManager
from candle_client import CandleClient
from gui_app import SimulatorApp


def main():
    # 한글 폰트
    plt.rcParams['font.family'] = 'Malgun Gothic'
    plt.rcParams['axes.unicode_minus'] = False

    # 설정 로드
    cfg = load_config()

    db = DBManager(get_mysql_config(cfg))
    candle = CandleClient(**get_server_config(cfg))

    # 전략+청산 파라미터 병합
    params = {**get_candle_config(cfg),
              **get_strategy_params(cfg),
              **get_exit_params(cfg),
              **get_execution_params(cfg)}

    # GUI 실행
    root = tk.Tk()
    SimulatorApp(root, db, candle, params)
    root.mainloop()


if __name__ == '__main__':
    main()
