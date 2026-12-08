# Employee uniform photo edit (2026-12-08)

## Method
- **Primary:** Cursor `GenerateImage` with dual references (source portrait + uniform sample from chat/media cache).
- **Fallback not needed:** All three generations succeeded on first attempt.
- **Post-process:** PIL resize/thumbnail max 960px, JPEG quality 92.

## Uniform reference
- Store path (coordinator): `media/uniform-reference.png`
- Local mirror: `internal/uniform-edit-work/uniform-reference.png` (from Cursor molten `blob-10acc5e4660cdb2269c060b3854d79c44337cc55837cb7421da505dcc6fe7c41.png`)

## Before → after
| Employee | tg_id | Before | After (work) | Repo assets |
|----------|-------|--------|----------------|-------------|
| Davronov Davrbek | 6510829704 | `Desktop\Даврбек.jpg` | `internal/uniform-edit-work/davrbek-after.jpg` | `Davronov Davrbek.jpg`, `6510829704.jpg` |
| Rajabov Asadbek | 2051507685 | `Desktop\Асадбек.jpg` | `internal/uniform-edit-work/asadbek-after.jpg` | `Rajabov Asadbek.jpg`, `2051507685.jpg` |
| Shodiboev Shuxrat | 2053863653 | `Desktop\Шухрат.jpg` | `internal/uniform-edit-work/shuxrat-after.jpg` | `Shodiboev Shuxrat.jpg`, `2053863653.jpg` |

## DB seed
`seed_bundled_employee_photos` on deploy maps bundled files → `employee_photos` + `employee_photos_by_name` (see `employee_photos.py`).

Local verify (data.db):
- 6510829704 → 145601 bytes @ 2026-12-08T20:33:38
- 2051507685 → 146425 bytes
- 2053863653 → 148342 bytes

## Daily report card
Sample PNG: `internal/uniform-edit-work/davrbek-daily-card-sample.png` — avatar shows woodland camo jacket.

## Railway (innovative-youthfulness / production)
- Service: `davlat-yordamchi-bot` — redeployed; hub **Online** after DB recovery.
- Pre-existing volume DB was **malformed** on restart; restored from `/data/backups/startup_20261208_200917.db`, then `seed_bundled_employee_photos` (24 rows).
- Production verify (`tools/verify_uniform_photos.py` via SSH): all three tg_ids **OK** with expected byte sizes @ `2026-12-08T20:45:30` (Asia/Tashkent).
- Optional admin broadcast not sent (would push live ranking to Telegram).