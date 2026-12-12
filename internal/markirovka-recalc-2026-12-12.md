# Markirovka qayta hisob — 2026-12-12 (Toshkent)

## Qoida

- **Eski (tarixiy):** `ball = poz` (1:1)
- **Yangi:** `ball = poz // 5` (`martekovka-bot/storage.calc_points`, hub `score_bot_summary("martekovka")`)

## Prod tekshiruv (hub `/data/data.db`)

| Xodim | Hub `poz` (bugun) | Reports **Маркеровка** (old=new) | `poz // 5` |
|-------|-------------------|----------------------------------|------------|
| Azatova Dilnoza | 243 | 48 | 48 |
| Ravshanov Oxunjon | 225 | 45 | 45 |
| Sagdullaev Yunus | 1000 | 200 | 200 |

**3** ta xodim, **0** ta yozuv o‘zgardi — `reports` allaqachon yangi formulaga mos (ehtimol PR #17 dan keyin `hub→reports` sync).

`replay_hub_categories_for_day("2026-12-12")`: **8** xodim hub kategoriya sync (barcha hub botlar; faqat Маркеровка qiymatlari yuqoridagi uchta).

## Skript

`tools/recalc_markirovka_day.py` — `--dry-run` / `--apply`, kun default Toshkent `today`.

## Tegilmagan

- `ranking_adjustments` (Dilnoza bonus)
- Boshqa kategoriyalar