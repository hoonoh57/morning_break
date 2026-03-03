"""MySQL 종목정보 조회 모듈"""

import mysql.connector


class DBManager:
    def __init__(self, config: dict):
        self._config = config

    def _connect(self):
        return mysql.connector.connect(**self._config)

    def lookup_stock_codes(self, names: list[str]) -> dict:
        """
        종목명 리스트 → {종목명: {code, name, market, market_cap, sector, per, pbr}}
        """
        if not names:
            return {}

        conn = self._connect()
        cursor = conn.cursor(dictionary=True)

        placeholders = ','.join(['%s'] * len(names))
        query = f"""
            SELECT code, name, market, market_cap, sector, per, pbr
            FROM stock_base_info
            WHERE name IN ({placeholders})
              AND is_excluded = 0
        """
        cursor.execute(query, names)
        rows = cursor.fetchall()
        cursor.close()
        conn.close()

        return {row['name']: row for row in rows}

    def get_stock_by_code(self, code: str) -> dict | None:
        """종목코드로 단건 조회"""
        conn = self._connect()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT * FROM stock_base_info WHERE code = %s", (code,)
        )
        row = cursor.fetchone()
        cursor.close()
        conn.close()
        return row
