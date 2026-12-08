import sqlite3

exp = {6510829704: 145601, 2051507685: 146425, 2053863653: 148342}
conn = sqlite3.connect("/data/data.db")
for tg, want in exp.items():
    row = conn.execute(
        "SELECT length(data), updated_at FROM employee_photos WHERE tg_id=?",
        (tg,),
    ).fetchone()
    ok = row and row[0] == want
    print(tg, row, "OK" if ok else "BAD")