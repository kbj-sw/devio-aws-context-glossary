"""検証用の顧客・注文データを Parquet で作る。"""

import random
from datetime import date, timedelta
from pathlib import Path

import duckdb

random.seed(20261201)
OUT = Path(__file__).parent / "data"
OUT.mkdir(exist_ok=True)

REGIONS = ["関東", "関西", "中部", "九州"]
customers = []
for i in range(1, 41):
    ctype = "corp" if i <= 12 else "individual" if i <= 36 else "employee"
    signup = date(2024, 1, 1) + timedelta(days=random.randint(0, 600))
    customers.append((f"C{i:03d}", f"顧客{i:03d}", REGIONS[i % 4], ctype, signup))

orders = []
start = date(2025, 10, 1)
span = (date(2026, 11, 30) - start).days
for cid, _, _, ctype, _ in customers:
    n = random.randint(5, 25)
    # 5の倍数の顧客は 2026-06-01 以降の注文が無い（休眠顧客の候補）
    last_day = span if int(cid[1:]) % 5 else (date(2026, 5, 31) - start).days
    for _ in range(n):
        d = start + timedelta(days=random.randint(0, last_day))
        amount = random.choice([3000, 5000, 8000, 12000, 20000, 50000]) * (3 if ctype == "corp" else 1)
        discount = random.choice([0, 0, 0, 500, 1000]) if ctype != "employee" else amount // 5
        status = random.choices(["completed", "cancelled", "returned"], weights=[85, 10, 5])[0]
        channel = random.choices(["web", "store", "test"], weights=[60, 35, 5])[0]
        orders.append((f"O{len(orders) + 1:05d}", cid, d, amount, discount, status, channel))

con = duckdb.connect()
schemas = {
    "customers": "customer_id VARCHAR, customer_name VARCHAR, region VARCHAR, customer_type VARCHAR, signup_date DATE",
    "orders": "order_id VARCHAR, customer_id VARCHAR, order_date DATE, amount BIGINT, discount_amount BIGINT,"
    " order_status VARCHAR, sales_channel VARCHAR",
}
for (t, schema), rows in zip(schemas.items(), [customers, orders], strict=True):
    con.execute(f"CREATE TABLE {t} ({schema})")
    con.executemany(f"INSERT INTO {t} VALUES ({', '.join('?' * len(rows[0]))})", rows)
    (OUT / t).mkdir(exist_ok=True)
    con.execute(f"COPY {t} TO '{OUT / t / (t + '.parquet')}' (FORMAT parquet)")
    print(t, con.execute(f"SELECT count(*) FROM {t}").fetchone()[0])
