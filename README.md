# Morning Break Trading Simulator

키움 조건식으로 포착된 종목을 대상으로 시가돌파 + SuperTrend + RSI + 거래대금 
기반 매매 시뮬레이션을 수행합니다.

## 설치

```bash
pip install -r requirements.txt
cp config.ini.example config.ini
# config.ini에 MySQL 비밀번호, 서버 주소 등 실제 값 입력
```

## 실행

```bash
python main.py
```

## 사용법
1. 키움 성과검증 화면에서 종목 리스트를 복사 (Ctrl+C)
2. 프로그램에서 "클립보드에서 가져오기" 클릭
3. "종목코드 조회" 클릭
4. 종목 더블클릭 → 개별 차트 + 시뮬레이션
5. "전체 시뮬레이션" → 배치 분석

## 파일 구조

| 파일 | 역할 | 수정 빈도 |
|------|------|-----------|
| `strategy.py` | 매수/매도 조건 정의 | 자주 수정 |
| `simulator.py` | 시뮬레이션 엔진 | 자주 수정 |
| `indicators.py` | 기술적 지표 계산 | 가끔 |
| 나머지 | 인프라 | 거의 안함 |
