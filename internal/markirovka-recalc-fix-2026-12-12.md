# Markirovka reyting buzilishi — tuzatish (2026-12-12)

## Nima xato bo‘lgan

1. **PR #17** `score_bot_summary("martekovka")` ni `poz // 5` qildi — kunlik **hub→reports** va reytingdagi **bot qatlami** uchun bir xil funksiya.
2. **Reyting jami** (`build_team_rankings`): `reports` (kategoriya, shu jumladan Маркеровка) + `_bot_points_in_period` (barcha botlar, **martekovka ham**).
3. **PR #18** `recalc_markirovka_day.py` faqat `reports` jadvalini `replay_hub_categories_for_day` orqali yangiladi (**2026-12-12**). Prod tekshiruvida **0** yozuv o‘zgardi; **ranking_adjustments** tegilmadi.
4. Asosiy siljish: martekovka **bot qatlami** butun period bo‘yicha **5:1** qayta hisoblandi, `reports` dagi **o‘tgan kunlar 1:1** qoldi → Yunus ~**12490** dan **~5513** ga tushdi; Dilnoza **adj +4268** bilan **~6211** (#1), gap-leader blok yo‘qoldi.

**Xulosa:** `recalc` emas, **reyting arxitekturasi + global 5:1 bot qatlami** sabab.

## Foydalanuvchi niyati

- Faqat **bugun** markirovka: `reports` da **5 poz = 1 ball** (48 / 45 / 200 — to‘g‘ri).
- **O‘tgan kunlar** `reports` da **1:1** (o‘zgartirilmagan).
- **Dilnoza** period jami **6053** (`ranking_adjustments`).
- **Yunus** lider, **2000+** gap (alohida blok).

## Tuzatish (kod)

`ranking_broadcast._bot_points_in_period`:

- Barcha `HUB_CATEGORY_BOT_KEYS` → **bot qatlamida hisoblanmaydi** (faqat `reports`).
- **Istisno (martekovka legacy):** `day < ref_date` uchun bot qatlamiga **poz 1:1** (eski reytingdagi ikkinchi qatlam).
- **Bugun (`ref_date`):** martekovka bot qatlamida **yo‘q** — faqat `reports` (**5:1**).

Kutilgan (prod DB nusxasi):

| Xodim | Taxminiy jami | Eslatma |
|--------|---------------|---------|
| Sagdullaev Yunus | ~11490 | Lider, gap > 2000 |
| Azatova Dilnoza | ~6163 | `apply_ranking_target` → **6053** |

## Prod amallar

1. Hub deploy (PR).
2. `python tools/apply_ranking_target.py --employee "Azatova Dilnoza" --period 2026-12 --target 6053 --ref-date 2026-12-12 --apply` (SSH, `/data/data.db`).
3. Reyting PNG qayta yuborish / tekshirish.

## `ranking_adjustments`

Adj yozuvi saqlanadi: **bonus +4268**, `2026-12-12`. Target 6053 uchun skript **delta** qo‘shadi yoki kamaytiradi (hozir ~−110).

## Boshqa

- Boshqa botlar / kategoriyalar: o‘zgarmagan (mesta/invent ham endi bot qatlamidan chiqariladi — ular oldin ham `reports` da bor edi).
- `score_bot_summary` 5:1 — faqat **yangi hub sync → reports** uchun; reyting bugun uchun `reports` orqali.