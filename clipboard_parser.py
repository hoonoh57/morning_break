"""클립보드 텍스트 파싱 모듈"""


def parse_clipboard_text(text: str) -> list[dict]:
    """
    키움 성과검증 화면에서 복사한 탭 구분 텍스트를 파싱.
    반환: [{"name", "pct_1m", "pct_3m", "pct_7h", "max_pct", "volume"}, ...]
    """
    lines = text.strip().split('\n')
    results = []

    for line in lines:
        cols = line.split('\t')
        if len(cols) < 7:
            continue

        name = cols[1].strip() if len(cols) > 1 else ""
        if not name or name == "종목명":
            continue

        pct_test = cols[2].strip().replace('"', '').replace('%', '').replace('+', '')
        if not pct_test or pct_test in ('1분간', '3분간', ''):
            continue

        results.append({
            "name": name,
            "pct_1m": _parse_pct(cols[2]),
            "pct_3m": _parse_pct(cols[3]),
            "pct_7h": _parse_pct(cols[4]),
            "max_pct": _parse_pct(cols[5]),
            "volume": _parse_int(cols[6]),
        })

    return results


def _parse_pct(s: str) -> float:
    s = s.strip().replace('"', '').replace('%', '').replace('+', '').replace(',', '')
    try:
        return float(s)
    except ValueError:
        return 0.0


def _parse_int(s: str) -> int:
    s = s.strip().replace('"', '').replace(',', '')
    try:
        return int(s)
    except ValueError:
        return 0
