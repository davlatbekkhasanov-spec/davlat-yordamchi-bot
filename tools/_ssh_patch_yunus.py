import json
import sqlite3

Y = 6991673998
S = 2053863653
C = "2026-12-08"
CY = "Sagdullaev Yunus"
CS = "Shodiboev Shuxrat"

conn = sqlite3.connect("/data/data.db")
cur = conn.cursor()
before = {
    "ce_shux_before": cur.execute(
        "SELECT COUNT(*) FROM cross_bot_events WHERE tg_id=? AND day<?", (S, C)
    ).fetchone()[0],
    "ce_shux_dec": cur.execute(
        "SELECT COUNT(*) FROM cross_bot_events WHERE tg_id=? AND day LIKE '2026-12%'", (S,)
    ).fetchone()[0],
    "ce_yunus_dec": cur.execute(
        "SELECT COUNT(*) FROM cross_bot_events WHERE tg_id=? AND day LIKE '2026-12%'", (Y,)
    ).fetchone()[0],
    "rep_shux_tg": cur.execute("SELECT COUNT(*) FROM reports WHERE tg_id=?", (S,)).fetchone()[0],
    "rep_shux_name_dec": cur.execute(
        "SELECT COUNT(*) FROM reports WHERE employee=? AND day LIKE '2026-12%'", (CS,)
    ).fetchone()[0],
}
moved = {}
moved["cross_bot_events"] = cur.execute(
    "UPDATE cross_bot_events SET tg_id=? WHERE tg_id=? AND day<?", (Y, S, C)
).rowcount
moved["reports_tg_yunus_name"] = cur.execute(
    "UPDATE reports SET tg_id=? WHERE tg_id=? AND employee LIKE 'Sagdullaev%Yunus%'", (Y, S)
).rowcount
moved["reports_before"] = cur.execute(
    "UPDATE reports SET tg_id=?, employee=? WHERE tg_id=? AND day<?",
    (Y, CY, S, C),
).rowcount
moved["reports_shuxrat_name_before"] = cur.execute(
    "UPDATE reports SET tg_id=?, employee=? WHERE employee=? AND day<?",
    (Y, CY, CS, C),
).rowcount
cur.execute(
    "INSERT OR REPLACE INTO employee_links(tg_id, employee) VALUES (?, ?)", (Y, CY)
)
cur.execute(
    "INSERT OR REPLACE INTO employee_links(tg_id, employee) VALUES (?, ?)", (S, CS)
)
conn.commit()
conn.close()
print(json.dumps({"before": before, "moved": moved}, ensure_ascii=False))