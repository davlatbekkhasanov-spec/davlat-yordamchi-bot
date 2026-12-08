# -*- coding: utf-8 -*-
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def apply(rel: str, pairs: list[tuple[str, str]]) -> None:
    p = ROOT / rel
    text = p.read_text(encoding="utf-8")
    n = 0
    for old, new in pairs:
        if old == new:
            continue
        if old not in text:
            print(f"MISS {rel}: {old[:90]!r}")
            continue
        c = text.count(old)
        text = text.replace(old, new)
        n += c
    p.write_text(text, encoding="utf-8")
    print(f"OK {rel} ({n})")


# --- dual-parse restore in bot.py ---
apply(
    "bot.py",
    [
        (
            'CANCEL_TEXTS = frozenset({BTN_CANCEL, "❌ Отмена"})',
            'CANCEL_TEXTS = frozenset({BTN_CANCEL, "❌ Бекор қилиш"})',
        ),
        (
            'MORE_CAT_TEXTS = frozenset({BTN_MORE_CAT, "➕ Ещё категория"})',
            'MORE_CAT_TEXTS = frozenset({BTN_MORE_CAT, "➕ Яна категория"})',
        ),
        (
            'DONE_TEXTS = frozenset({BTN_DONE, "✅ Завершить"})',
            'DONE_TEXTS = frozenset({BTN_DONE, "✅ Якунлаш"})',
        ),
        (
            'UNDO_TEXTS = frozenset({BTN_UNDO, "↩️ Отменить"})',
            'UNDO_TEXTS = frozenset({BTN_UNDO, "↩️ Ундо"})',
        ),
        (
            '{BTN_TODAY, BTN_YDAY, BTN_OTHER_DATE, "📌 Сегодня", "📌 Вчера", "🗓 Другая дата"}',
            '{BTN_TODAY, BTN_YDAY, BTN_OTHER_DATE, "📌 Бугун", "📌 Кеча", "🗓 Бошқа сана"}',
        ),
        (
            'ALL_EMP_TEXTS = frozenset({BTN_ALL_EMP, "✅ Все сотрудники"})',
            'ALL_EMP_TEXTS = frozenset({BTN_ALL_EMP, "✅ Ҳамма ходим"})',
        ),
        (
            'ALL_CAT_TEXTS = frozenset({BTN_ALL_CAT, "✅ Все категории"})',
            'ALL_CAT_TEXTS = frozenset({BTN_ALL_CAT, "✅ Ҳамма категория"})',
        ),
        (
            'DEL_CONFIRM_TEXTS = frozenset({BTN_DEL_CONFIRM, "🗑 Подтвердить удаление"})',
            'DEL_CONFIRM_TEXTS = frozenset({BTN_DEL_CONFIRM, "🗑 Ўчиришни тасдиқлайман"})',
        ),
        (
            '        "❌ Отмена",\n        BTN_TODAY,\n        BTN_YDAY,\n        BTN_OTHER_DATE,\n        "📌 Сегодня",\n        "📌 Вчера",\n        "🗓 Другая дата",\n        BTN_DEL_CONFIRM,\n        "🗑 Подтвердить удаление",',
            '        "❌ Бекор қилиш",\n        BTN_TODAY,\n        BTN_YDAY,\n        BTN_OTHER_DATE,\n        "📌 Бугун",\n        "📌 Кеча",\n        "🗓 Бошқа сана",\n        BTN_DEL_CONFIRM,\n        "🗑 Ўчиришни тасдиқлайман",',
        ),
        (
            '        "✅ Подтвердить",\n        "✅ Все сотрудники",\n        "✅ Все категории",\n        "✅ Завершить",\n        "↩️ Отменить",\n        "➕ Ещё категория",',
            '        "✅ Тасдиқлаш",\n        "✅ Ҳамма ходим",\n        "✅ Ҳамма категория",\n        "✅ Якунлаш",\n        "↩️ Ундо",\n        "➕ Яна категория",\n        "➕ Бонус очко",\n        "➖ Жарима очко",',
        ),
        (
            'm.text in {BTN_ADJ_CONFIRM, "✅ Подтвердить"}',
            'm.text in {BTN_ADJ_CONFIRM, "✅ Тасдиқлаш"}',
        ),
        (
            'm.text in {BTN_BONUS, "➕ Бонусные баллы"}',
            'm.text in {BTN_BONUS, "➕ Бонус очко"}',
        ),
        (
            'm.text in {BTN_PENALTY, "➖ Штрафные баллы"}',
            'm.text in {BTN_PENALTY, "➖ Жарима очко"}',
        ),
    ],
)

apply(
    "ranking_broadcast.py",
    [
        ('f"Период (2-sana): {period}", f"Holat: {ref_date.isoformat()}", ""',
         'f"Период (со 2-го числа): {period}", f"Состояние: {ref_date.isoformat()}", ""'),
        ('lines.append("🏆 REYTING:")', 'lines.append("🏆 РЕЙТИНГ:")'),
        ('lines.append(f"{medal} {row.name} — {row.score} ochko ({row.pct}%){wt}")',
         'lines.append(f"{medal} {row.name} — {row.score} очков ({row.pct}%){wt}")'),
        ('lines.append(f"Jami faol: {active} / {len(leaders)}")',
         'lines.append(f"Всего активных: {active} / {len(leaders)}")'),
        ('lines.append("Ochko = period kategoriya + yordamchi botlar (yig\'ilgan)")',
         'lines.append("Очки = категории периода + боты-помощники (накоплено)")'),
    ],
)

apply(
    "cross_bot_hub.py",
    [
        ('"omborga": "Omborga kiritish"', '"omborga": "Приём на склад"'),
        ('"ombor": "Ombor xizmat"', '"ombor": "Склад — сервис"'),
        ('"yuk": "Yuk jarayoni"', '"yuk": "Разгрузка"'),
        ('"sklad": "Sklad nazorat"', '"sklad": "Склад-контроль"'),
        ('"ishxona": "Ishxona nazorat"', '"ishxona": "Офис-контроль"'),
        ('"mesta": "Mesta"', '"mesta": "Места хр"'),
        ('"inventarizatsiya": "Inventarizatsiya"', '"inventarizatsiya": "Пересчет товаров"'),
        ('"navbatchi": "Navbatchi nazorat"', '"navbatchi": "Дежурство"'),
        ('"faceid": "Face ID davomat"', '"faceid": "Face ID"'),
        ('"martekovka": "Markirovka"', '"martekovka": "Маркировка"'),
        ('lines.append("• … (qisqartirildi)")', 'lines.append("• … (сокращено)")'),
    ],
)

apply(
    "report_format.py",
    [
        ('yesterday: str = "йўқ"', 'yesterday: str = "нет"'),
        ('        text = f"{m} daq"', '        text = f"{m} мин"'),
    ],
)

apply(
    "points_breakdown.py",
    [
        (
            '''RULES_FOOTER = (
    "📐 <b>Ҳисоблаш қоидалари:</b>\\n"
    "Ёрдамчи — 1 бирлик = 1 очко\\n"
    "Омборга — рейс×2 + иш вақти÷2\\n"
    "Омбор — иш вақти×1 · Юк — иш вақти÷2\\n"
    "Склад — саналди×2 · Mesta — poz alohida, faqat tejash bonusi (kaizen) ochko\\n"
    "Inventarizatsiya — poz alohida, faqat tejash bonusi (kaizen) ochko\\n"
    "Ишхона — очиқ шикоят −40"
)''',
            '''RULES_FOOTER = (
    "📐 <b>Правила расчёта:</b>\\n"
    "Помощник — 1 единица = 1 очко\\n"
    "Приём — рейс×2 + рабочее время÷2\\n"
    "Склад-сервис — время×1 · Разгрузка — время÷2\\n"
    "Склад-контроль — посчитано×2 · Места хр — poz отдельно, в очки только бонус tejash (kaizen)\\n"
    "Пересчет — poz отдельно, в очки только бонус tejash (kaizen)\\n"
    "Офис — открытая жалоба −40"
)''',
        ),
        ('"omborga": "Омборга киритиш"', '"omborga": "Приём на склад"'),
        ('"ombor": "Омбор хизмат"', '"ombor": "Склад — сервис"'),
        ('"yuk": "Юк жараёни"', '"yuk": "Разгрузка"'),
        ('"sklad": "Склад назорат"', '"sklad": "Склад-контроль"'),
        ('"navbatchi": "Navbatchi nazorat"', '"navbatchi": "Дежурство"'),
        ('"ishxona": "Ишхона шикоят"', '"ishxona": "Офис — жалобы"'),
        ('"faceid": "Face ID davomat"', '"faceid": "Face ID"'),
        ('    return f"{row.today} бирлик (1:1)"', '    return f"{row.today} ед. (1:1)"'),
        ('        f"{\'#\':>2} {\'Xodim\':13} "', '        f"{\'#\':>2} {\'Сотрудник\':13} "'),
        ('        "📊 <b>OCHKO JADVALI</b>",', '        "📊 <b>ТАБЛИЦА ОЧКОВ</b>",'),
        ('        f"{\'Manba\':<14} {\'Hisoblash\':<16} {\'Ochko\':>5}",',
         '        f"{\'Источник\':<14} {\'Расчёт\':<16} {\'Очки\':>5}",'),
        ('        lines.append("<i>Bugun ochko yo\'q</i>")', '        lines.append("<i>Сегодня очков нет</i>")'),
        ('            f"{\'JAMI\':<14} {\'yord+\' + str(card.cat_total) + \' bot+\' + str(card.bot_total):<16} "',
         '            f"{\'ИТОГО\':<14} {\'пом+\' + str(card.cat_total) + \' бот+\' + str(card.bot_total):<16} "'),
        ('                "source": "Қўшимча бонус",', '                "source": "Доп. бонус",'),
        ('                "formula": "админ бонус/жарима",', '                "formula": "админ бонус/штраф",'),
        (
            '''        "📊 <b>ОЧКО ЖАДВАЛИ</b>\\n"
        f"Период: {period} (2-санадан) · ҳолат: {ref_date.isoformat()}\\n"
        "<i>— = 0 очко · Жами = барча устунлар йиғиндиси</i>\\n"''',
            '''        "📊 <b>ТАБЛИЦА ОЧКОВ</b>\\n"
        f"Период: {period} (со 2-го числа) · состояние: {ref_date.isoformat()}\\n"
        "<i>— = 0 очков · Итого = сумма всех столбцов</i>\\n"''',
        ),
        ('        return [header + "\\n<i>Periodda ochko yo\'q</i>\\n\\n" + footer]',
         '        return [header + "\\n<i>За период очков нет</i>\\n\\n" + footer]'),
    ],
)

apply(
    "daily_report_card.py",
    [
        ('        ytxt = "йўқ"', '        ytxt = "нет"'),
        ('    draw.text((M + 28, M + 18), "КУНЛИК ҲИСОБОТ (ЯКУН)", fill=WHITE, font=f_title)',
         '    draw.text((M + 28, M + 18), "ЕЖЕДНЕВНЫЙ ОТЧЁТ (ИТОГ)", fill=WHITE, font=f_title)'),
        ('    draw.text((M + 28, M + 80), f"🗓  Период (2-сана): {data.period}", fill=(220, 240, 255), font=f_small)',
         '    draw.text((M + 28, M + 80), f"🗓  Период (со 2-го): {data.period}", fill=(220, 240, 255), font=f_small)'),
        ('    draw.text((lx + 16, y + 12), "📊  ФАОЛИЯТ ВА КЎРСАТКИЧЛАР", fill=ACCENT, font=f_head)',
         '    draw.text((lx + 16, y + 12), "📊  АКТИВНОСТЬ И ПОКАЗАТЕЛИ", fill=ACCENT, font=f_head)'),
        ('    for i, h in enumerate(("ФАОЛИЯТ", "ОЧКО", "БУГУН", "ПЕРИОД", "НОРМА")):',
         '    for i, h in enumerate(("АКТИВНОСТЬ", "ОЧКИ", "СЕГОДНЯ", "ПЕРИОД", "НОРМА")):'),
        ('    draw.text((c2x + 14, y + 12), "📋  ОЧКО ҲИСОБЛАШ", fill=ACCENT, font=f_head)',
         '    draw.text((c2x + 14, y + 12), "📋  РАСЧЁТ ОЧКОВ", fill=ACCENT, font=f_head)'),
        ('        "• To\'liq va sifatli ish — +5",', '        "• Полная качественная работа — +5",'),
        ('        "• TSD faol — +6",', '        "• Активный ТСД — +6",'),
        ('        "• Xato/kamchilik — minus",', '        "• Ошибка/недочёт — минус",'),
        ('        "• Boshqa botlar — vaqt/reys",', '        "• Другие боты — время/рейс",'),
        ('    draw.text((c2x + 14, ry), f"Yordamchi: +{data.cat_total}", fill=GREEN, font=f_bold)',
         '    draw.text((c2x + 14, ry), f"Помощник: +{data.cat_total}", fill=GREEN, font=f_bold)'),
        ('    draw.text((c2x + 14, ry), f"Boshqa botlar: +{data.bot_total}", fill=GREEN, font=f_bold)',
         '    draw.text((c2x + 14, ry), f"Другие боты: +{data.bot_total}", fill=GREEN, font=f_bold)'),
        ('    draw.text((c3x + 18, y + 16), "ЖАМИ ОЧКО", fill=MUTED, font=f_body)',
         '    draw.text((c3x + 18, y + 16), "ИТОГО ОЧКОВ", fill=MUTED, font=f_body)'),
        ('    draw.text((c3x + 18, y + 108), "БУГУН", fill=ACCENT, font=f_head)',
         '    draw.text((c3x + 18, y + 108), "СЕГОДНЯ", fill=ACCENT, font=f_head)'),
        ('    draw.text((c3x + 18, y + 160), f"⏱  Ish vaqti: {data.total_work}", fill=WHITE, font=f_small)',
         '    draw.text((c3x + 18, y + 160), f"⏱  Время работы: {data.total_work}", fill=WHITE, font=f_small)'),
        ('    draw.text((c3x + 18, y + 182), "⏸  Kechikish: yo\'q", fill=MUTED, font=f_small)',
         '    draw.text((c3x + 18, y + 182), "⏸  Опоздание: нет", fill=MUTED, font=f_small)'),
        ('        draw.text((c3x + 18, y + 210), f"🏆  {data.rank}-o\'rin ({data.rank_total} xodim)", fill=GOLD, font=f_bold)',
         '        draw.text((c3x + 18, y + 210), f"🏆  {data.rank}-е место ({data.rank_total} сотр.)", fill=GOLD, font=f_bold)'),
        ('    draw.text((c3x + 18, y + 238), f"Jami: +{data.grand_total}", fill=MUTED, font=f_small)',
         '    draw.text((c3x + 18, y + 238), f"Итого: +{data.grand_total}", fill=MUTED, font=f_small)'),
        ('    draw.text((lx + 16, y + 12), "🤖  БОШҚА БОТЛАР (БУГУН)", fill=ACCENT, font=f_head)',
         '    draw.text((lx + 16, y + 12), "🤖  ДРУГИЕ БОТЫ (СЕГОДНЯ)", fill=ACCENT, font=f_head)'),
        ('    draw.text((lx + 16, y + bot_sec_h - 32), f"📌  JAMI BOSHQ BOTLARDAN: +{data.bot_total}", fill=GOLD, font=f_head)',
         '    draw.text((lx + 16, y + bot_sec_h - 32), f"📌  ИТОГО С ДРУГИХ БОТОВ: +{data.bot_total}", fill=GOLD, font=f_head)'),
        ('    draw.text((lx + 16, y + 12), "📈  КУНЛИК ФОЙДАЛИЛИК РЕЙТИНГИ", fill=ACCENT, font=f_head)',
         '    draw.text((lx + 16, y + 12), "📈  РЕЙТИНГ ЭФФЕКТИВНОСТИ ЗА ДЕНЬ", fill=ACCENT, font=f_head)'),
        ('    draw.text((rx + 16, y + 12), "✅  БАЖАРИЛГАН ИШЛАР (БУГУН)", fill=ACCENT, font=f_head)',
         '    draw.text((rx + 16, y + 12), "✅  ВЫПОЛНЕННЫЕ РАБОТЫ (СЕГОДНЯ)", fill=ACCENT, font=f_head)'),
        ('    y = "йўқ"', '    y = "нет"'),
        ('        overall_text="Кеча маълумот йўқ. Бугун яхши старт! 💪",',
         '        overall_text="За вчера данных нет. Сегодня — хороший старт! 💪",'),
        ('            BotRow("ombor", "OMBOR", "#1 🙋 Хизмат сўрови: бajarilди, 54 soniya", 22, []),',
         '            BotRow("ombor", "OMBOR", "#1 🙋 Заявка сервиса: выполнено, 54 сек", 22, []),'),
        ('        return [("holat", "—")]', '        return [("Статус", "—")]'),
        ('            ("ish vaqti", _fmt_work_duration(ish_sec)),', '            ("Время работы", _fmt_work_duration(ish_sec)),'),
        ('        return [("ish vaqti", _fmt_hms(work_sec)), ("son", str(work_sec))]',
         '        return [("Время работы", _fmt_hms(work_sec)), ("сек", str(work_sec))]'),
        ('        return [("ish vaqti", _fmt_short(work_sec))]', '        return [("Время работы", _fmt_short(work_sec))]'),
        ('            ("ish vaqti", _fmt_work_duration(work_sec)),', '            ("Время работы", _fmt_work_duration(work_sec)),'),
    ],
)

print("phase1 done")
