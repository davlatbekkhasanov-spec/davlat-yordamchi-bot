# Дарс: DMBoard табло → ёрдамчи бот

Оддий тилда: **1С таблога заказ юборади**, бизнинг бот **таблони ўқийди** ва омбор гуруҳига Telegram хабар юборади.

Биз 1Снинг ичига кирмаймиз. Табло — 1С билан бот ўртасидаги кўприк.

```
1С (globuskans-prod)
    │  ҳар ~1 дақиқа заказ ҳолатини юборади
    ▼
DMBoard  https://dmboard.globuskans.uz
    │  3 устун: В очереди / В работе / Завершено
    ▼
ёрдамчи бот  (ҳар 8 сонияда таблони ўқийди)
    ▼
Telegram гуруҳ  (GROUP_ID)
```

---

## 1. Таблода нима бор

Сайт: `https://dmboard.globuskans.uz`

Кириш: логин `sklad` (пароль Railway’да `DMBOARD_PASSWORD`, кодга ёзмаганмиз).

Таблода фақат **ТСД сбор** ва **перемещение**:

| Устун | 1С ҳолати | Биздаги ном |
|--------|-----------|-------------|
| В очереди | ҳали олинмаган | `queue` |
| В работе | ходим олган | `inProgress` |
| Завершено за смену | териб бўлган | `completed` |

Шаблонлар: `Счет+Расход. (МХ)2`, `Перемещ. товаров (МХ)`.

**Йўқ:** товар қолдиғи, приход суммаси, номенклатура рўйхати. Шу сабаб қолдиқни табло орқали ололмаймиз.

Сайтнинг ўзи ҳам ҳар **7 сонияда** `/fragments/board` ни янгилайди. Биз шунинг ўзини ўқиймиз.

---

## 2. Нима қилдик (1-қадам)

Сиз айтган эдингиз:

1. Заказни **ким олган** ва **қанча вақтда олган** (очередда кутиш).
2. Териб бўлгач — **сборка завершена**, комментарий жойида **места**.
3. Хабар **ёрдамчи ботдан** гуруҳга борсин.

Шу икки хабар ишлайди. Приход ва қолдиқ — қилинмади.

---

## 3. Қайси файллар

Ҳаммаси репо: `davlat-yordamchi-bot`

| Файл | Вазифаси |
|------|----------|
| `dmboard_parse.py` | HTML’ни ўқиш (карточка, ходим, вақт, комментарий) |
| `dmboard_watch.py` | Кириш, ҳар 8 с сўраш, янги ҳолатда Telegram |
| `bot.py` | Бот ёнилганда кузатувчини ишга тушириш |
| `employee_registry.py` | 1С номи → расмий исм (`Ибодуллоев Шохжахон` → `Ibodullaev Shoxijaxon`) |
| `tests/test_dmboard_parse.py` | HTML парсер тести |
| `tests/test_dmboard_watch.py` | «аввал эслатиш / кейин хабар» тести |

Парол кодда **йўқ**. Railway ўзгарувчилари:

- `DMBOARD_BASE` = `https://dmboard.globuskans.uz`
- `DMBOARD_LOGIN` = `sklad`
- `DMBOARD_PASSWORD` = (фақат Railway)
- `DMBOARD_POLL_SEC` = `8`
- `DMBOARD_ENABLED` = `1`

---

## 4. Қандай уландик (кириш)

Оддий браузер каби:

1. `GET /login` — форма ва яширин `csrf_token`.
2. `POST /login` — логин + пароль + csrf.
3. Cookie сақланади (`aiohttp` сессия).
4. Кейин `GET /fragments/board` ва `GET /tasks/{uid}`.

```69:89:C:\Users\E-MaxPCShop\Documents\GitHub\davlat-yordamchi-bot\dmboard_watch.py
    async def ensure_login(self) -> None:
        s = self._sess()
        async with s.get(f"{self.base}/login") as resp:
            html_text = await resp.text()
        if 'name="password"' not in html_text and "csrf_token" not in html_text:
            return
        fields = parse_login_fields(html_text)
        payload = dict(fields)
        payload["login"] = self.login
        payload["username"] = self.login
        payload["password"] = self.password
        async with s.post(
            f"{self.base}/login",
            data=payload,
            allow_redirects=True,
        ) as resp:
            ...
```

Агар сессия ўчса (401), яна `ensure_login` чақирилади.

---

## 5. Табло HTML’ни қандай ўқиймиз

Табло JSON эмас, **HTML**. Масалан карточка:

```html
<section data-status="inProgress">
  <a class="task" href="/tasks/45700be4-...">
    <span class="task-number">00-00009346</span>
    <span class="task-line">Центральный склад · Счет+Расход. (МХ)2</span>
    <span class="task-meta">
      <span>13 стр.</span>
      <span>ТСД И Шохжахон</span>
      <span>Ибодуллоев Шохжахон</span>
      <span>Дяд Алик Микрарайон</span>
    </span>
  </a>
</section>
```

`parse_board()` устун (`queue` / `inProgress` / `completed`) ва карточкадан рақам, ходим, клиентни олиб қўяди.

Заказ олинганда ёки тугаганда қўшимча саҳифа: `/tasks/{uid}`

У ерда:

- **Ожидание в очереди** — қачон олган (масалан `2:33`)
- **Время сборки** — қачон териб бўлган
- **Комментарий** — агар 1С юборса, места шу ерда (ҳозир 1С бу майдонни таблога бермаяпти)

---

## 6. Қайта-қайта хабар кетмаслиги

Жадвал: `dmboard_watch` (SQLite, `/data/data.db`)

Ҳар бир заказ UID учун:

- `taken_sent` — «олди» хабари юборилганми
- `done_sent` — «териб бўлди» юборилганми

Бот **биринчи** ишга тушганда бугунги 34 та заказни эслайди, хабар **юбормайди** (flood бўлмасин). Фақат **шундан кейин** янги олиш/тугатиш кетади.

```225:236:C:\Users\E-MaxPCShop\Documents\GitHub\davlat-yordamchi-bot\dmboard_watch.py
    if not seeded:
        for card in cards:
            await _upsert(
                db_exec,
                card["uid"],
                ...
                1 if card["status"] in ("inProgress", "completed") else 0,
                1 if card["status"] == "completed" else 0,
            )
        log.info("DMBoard seed: %s tasks remembered, no backlog flood", len(cards))
        return True
```

Кейинги цикл:

- `queue` → `inProgress` → «взял заказ» + кутиш вақти
- `inProgress` → `completed` → «закончил сборку» + комментарий (места)

---

## 7. Telegram хабар қандай ёзилади

```125:172:C:\Users\E-MaxPCShop\Documents\GitHub\davlat-yordamchi-bot\dmboard_watch.py
def format_taken_message(...):
    ...
    verb = "взяла заказ" if female else "взял заказ"
    ...
    bits.append(f"⏱ Взял через <b>{wait}</b>")

def format_done_message(...):
    ...
    verb = "закончила сборку" if female else "закончил сборку"
    ...
    bits.append(f"💬 Комментарий (места): <b>{comment}</b>")
```

Мисол:

```
📥 Ibodullaev Shoxijaxon взял заказ
📄 00-00009346
🏷 Счет+Расход. (МХ)2
🏪 Дяд Алик Микрарайон
⏱ Взял через 2:33
📦 13 стр.
```

```
🏁 Ibodullaev Shoxijaxon закончил сборку
📄 00-00009345
...
💬 Комментарий (места): —
```

1С исми `Ибодуллоев Шохжахон` бўлса, `employee_registry` уни `Ibodullaev Shoxijaxon` қилади.

---

## 8. Ботга қандай уланган

Ёнилганда кузатувчи алоҳида вазифа бўлиб ишлайди (polling билан параллел):

```3446:3450:C:\Users\E-MaxPCShop\Documents\GitHub\davlat-yordamchi-bot\bot.py
    hub_runner = await start_ingest_server()
    dmboard_task = asyncio.create_task(
        start_dmboard_watcher(bot, db_exec, db_fetchone, GROUP_ID),
        name="dmboard-watch",
    )
```

Асосий цикл:

```298:317:C:\Users\E-MaxPCShop\Documents\GitHub\davlat-yordamchi-bot\dmboard_watch.py
        await client.ensure_login()
        while True:
            html_text = await client.fetch_board()
            cards = parse_board(html_text)
            seeded = await process_snapshot(...)
            await asyncio.sleep(POLL_SEC)
```

Хабар `GROUP_ID` га кетади (омбор гуруҳи, ёрдамчи бот).

---

## 9. Қисқача «ким нима қилди»

| Қадам | Ким | Нима |
|-------|-----|------|
| 1 | 1С | Заказ яратилди / олинди / ёпилди |
| 2 | 1С | Шуни DMBoard’га юборди (`globuskans-prod`) |
| 3 | Табло | 3 устунда кўрсатди |
| 4 | Бизнинг код | 8 сонияда HTML олди |
| 5 | Бизнинг код | Ҳолат ўзгарса Telegram |

Биз **ёзган** нарса: қадам 4–5. 1С ва табло дастури бизники эмас.

---

## 10. Ҳали қилинмаган

- Приход ёпилганда товар + сумма — таблода бу маълумот йўқ.
- Товар қолдиғи — таблода йўқ, 1Сда алоҳида HTTP керак; таблода кўринмаслиги учун қолдиқни таблога чиқармаймиз.

Логда ишлаётгани: `DMBoard login ok, poll every 8s` ва `DMBoard seed: 34 tasks remembered`.
