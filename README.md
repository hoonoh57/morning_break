# Morning Break Trading Simulator

키움 조건식으로 포착된 종목을 대상으로, 전략별(3%/SuperTrend/JMA/틱강도) 매매 시뮬레이션과 차트 검증을 수행하는 도구입니다.

## 1. 설치

```bash
pip install -r requirements.txt
```

Windows PowerShell:

```powershell
Copy-Item config.ini.example config.ini
```

`config.ini`에 DB/서버/수수료/세금/전략 파라미터를 설정하세요.

## 2. 실행

```bash
python main.py
```

## 3. 기본 사용 흐름

1. 키움 성과검증 화면에서 종목 리스트 복사 (`Ctrl+C`)
2. 프로그램에서 `클립보드 가져오기`
3. `코드 조회`
4. 종목 더블클릭: 개별 차트 + 선택 전략 시뮬레이션
5. `전체 시뮬레이션`: 포착 종목 일괄 검증

## 4. 전략 모드(현재 코드 기준)

- `3%_돌파` (`3pct_breakout`)
  - 기본 3% 돌파 기반 전략
- `3%+supertrend` (`3pct_supertrend`)
  - 키움식 3%/RSI/대금/SuperTrend 결합 조건
- `supertrend_돌파` (`supertrend_breakout`)
  - SuperTrend 상향 돌파 진입, 하향 전환/조건 이탈 청산
- `supertrend+jma` (`supertrend_jma`)
  - JMA 선행/동행 조건과 SuperTrend 결합
- `supertrend+jma+틱강도` (`supertrend_jma_tickflow`)
  - JMA+ST에 틱강도 필터를 추가한 조기/강세 진입 모드
- `supertrend+jma+틱강도(hard)` (`supertrend_jma_tickflow_hard`)
  - 틱강도 필터를 더 엄격하게 적용한 모드

## 5. 전략 프로필(버전 관리)

- UI의 `전략관리자`에서 프로필을 생성/복제/적용할 수 있습니다.
- 저장 파일: `strategy_profiles.json` (런타임 데이터, git 추적 제외 권장)
- 기존 성공 전략은 보존하고, 변형은 신규 프로필로 등록해 비교 테스트하세요.

## 6. 결과표 해석 핵심

- `총순익%`: 거래별 손익 합(전략 성능의 1차 지표)
- `총총순익%`: 비용(수수료/세금/슬리피지) 반영 후 손익
- `기준순익%`: 비교 기준 전략 손익(모드에 따라 채워짐)
- `비교Δ%`: 현재 전략 - 기준 전략 차이
- `최대+`, `최대-`: 개별 종목 내 최대 상승/하락 방향의 체감 리스크 참고치

실전 관점에서는 `총총순익%`와 `최대-`를 함께 보며 전략을 평가하세요.

## 7. 현재 주요 파일

| 파일 | 역할 |
|------|------|
| `main.py` | 앱 시작점, 설정 로드 |
| `gui_app.py` | UI, 전략 선택/실행/결과표 |
| `simulator.py` | 시뮬레이션 엔진 |
| `strategy.py` | 전략별 진입/청산 조건 |
| `strategy_manager.py` | 전략 프로필 관리 다이얼로그 |
| `chart_painter.py` | 차트 렌더링 |
| `indicators.py` | 지표 계산 (ATR, ST, RSI, JMA, 틱강도 등) |
