# Hub DB recovery — 2026-12-12 ~21:14 (Toshkent)

## Simptom

`🏆 Reyting` → **`database disk image is malformed`**

## Sabab

1. **Jonli konteyner** `data.db` ochiq (WAL rejimi: `data.db-wal` ~4 MB, `data.db-shm`).
2. **`railway service files upload`** faqat `data.db` ni almashtirdi — **WAL/SHM eskirgan** qoldi → SQLite fayl + jurnal nomuvofiqligi → *malformed*.
3. Mahalliy nusxada ham `PRAGMA integrity_check` → `ranking_broadcasts` indeksi (uploaddan oldin ham bor edi); to‘liq *malformed* esa asosan **WAL**.

## Tiklash

1. `tools/recover_sqlite_dump.py` — `iterdump` (buzilgan indekslar CREATE INDEX siz) → `hub-recovered.db`, **`integrity_check: ok`**.
2. **Dilnoza** `ranking_adjustments` saqlangan: **+4268**, **+450** → net **4718** → period jami **5701** (kategoriya+bot o‘zgarmagan).
3. Prod: `rm -f /data/data.db-wal /data/data.db-shm`, upload tiklangan `data.db`, **redeploy**.

## Oldini olish

- DB upload **faqat** servis to‘xtaganda yoki kamida:
  - `PRAGMA wal_checkpoint(TRUNCATE)` (script/ssh),
  - **`-wal` va `-shm` ni o‘chirish** yoki butun `/data` snapshot.
- Afzal: `recover_sqlite_dump.py` / `repair_sqlite_db.py` bilan **integrity_check: ok** keyin upload.
- Avtomatik `backups/` CSV bor; `.db` backup satrovini muntazam saqlash tavsiya.

## Skriptlar

- `tools/repair_sqlite_db.py` — backup API + REINDEX
- `tools/recover_sqlite_dump.py` — dump qayta qurish (ishlatildi)