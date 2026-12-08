# -*- coding: utf-8 -*-
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def apply(rel: str, pairs: list[tuple[str, str]]) -> None:
    p = ROOT / rel
    text = p.read_text(encoding="utf-8")
    n = 0
    for old, new in pairs:
        if old not in text:
            print(f"MISS {rel}: {old[:90]!r}")
            continue
        c = text.count(old)
        text = text.replace(old, new)
        n += c
    p.write_text(text, encoding="utf-8")
    print(f"OK {rel} ({n})")


apply("kaizen_analytics.py", [
    ('("kutish", "Кутиш (дам)", "⏳"),', '("kutish", "Ожидание (пауза)", "⏳"),'),
    ('("nosozlik", "Носозлик / шикоят", "⚠️"),', '("nosozlik", "Сбой / жалоба", "⚠️"),'),
    ('("nomuvozanat", "Номувозанат юк", "⚖️"),', '("nomuvozanat", "Дисбаланс нагрузки", "⚖️"),'),
    ('("qisman", "Қисман рол", "🧩"),', '("qisman", "Частичная роль", "🧩"),'),
    ('("pasayish", "Пасайиш (тренд)", "📉"),', '("pasayish", "Снижение (тренд)", "📉"),'),
    ('("standart", "Стандартдан чет", "📏"),', '("standart", "Отклонение от стандарта", "📏"),'),
    ('                        "title": "Омборга кутиш",', '                        "title": "Ожидание на приёме",'),
    ('                        "detail": f"{row[\'employee\']}: дам {_fmt_short(dam)}",',
     '                        "detail": f"{row[\'employee\']}: пауза {_fmt_short(dam)}",'),
    ('                    "detail": f"{row[\'employee\']} — бу кун юк жараёнида 0",',
     '                    "detail": f"{row[\'employee\']} — сегодня 0 в разгрузке",'),
    ('                    "title": "Ёрдамчи киритилмаган",',
     '                    "title": "Категории помощника не введены",'),
    ('                "title": "Ишхона шикоятлари",', '                "title": "Жалобы офиса",'),
    ('                "detail": f"Жами {ishxona_neg} очко",',
     '                "detail": f"Итого {ishxona_neg} очков",'),
    ('                    "title": "Юк концентрация",', '                    "title": "Концентрация нагрузки",'),
    ('                    "detail": f"{active[0][\'employee\']} — жамининг {int(top_share * 100)}%",',
     '                    "detail": f"{active[0][\'employee\']} — {int(top_share * 100)}% от итога",'),
    ('        check_note = "стабил"', '        check_note = "стабильно"'),
    ('        check_note = "пасайиш (кечагидан)"', '        check_note = "снижение (к вчера)"'),
    ('        "do": f"Бугун: +{team_total} очко · {len(active)} фаол",',
     '        "do": f"Сегодня: +{team_total} очков · активных {len(active)}",'),
    ('        return "Омборга дамни камайтириш — навбат / зоналар режаси"',
     '        return "Сократить паузы на приёме — очередь / план зон"'),
    ('    return "Жараён яхши — эртангги standart ni saqlang"',
     '    return "Процесс хороший — сохраните завтрашний стандарт"'),
    ('        add("A", f"⏳ Жами дам {_fmt_short(dam_sec)} — омборга navbat optimallashtirish")',
     '        add("A", f"⏳ Всего паузы {_fmt_short(dam_sec)} — оптимизировать очередь на приёме")'),
    ('        add("OK", "✅ Кун нормали — маълумотларни эртага солиштиринг")',
     '        add("OK", "✅ День в норме — сравните данные завтра")'),
    ('                notes.append(f"📈 Кечагидан +{diff} очко — yaxshi trend")',
     '                notes.append(f"📈 К вчерашнему +{diff} очков — хороший тренд")'),
    ('                notes.append(f"📉 Кечагидан {diff} очко — sabab tahlil")',
     '                notes.append(f"📉 К вчерашнему {diff} очков — разберите причину")'),
    ('            notes.append("Ёрдамчи категория киритилмаган — standart to\'ldirish")',
     '            notes.append("Категории помощника не введены — заполните по стандарту")'),
    ('                notes.append(f"⏳ Омборга дам {_fmt_short(dam)} — kutishni qisqartiring")',
     '                notes.append(f"⏳ Пауза на приёме {_fmt_short(dam)} — сократите ожидание")'),
    ('            notes.append(f"🛒 Юк: +{yuk[\'points\']} очко — jarayon qatnashgan")',
     '            notes.append(f"🛒 Разгрузка: +{yuk[\'points\']} очков — участвовали в процессе")'),
    ('            notes.append("🛒 Jamoa yukda ishladi — siz qatnashmadingiz")',
     '            notes.append("🛒 Команда работала на разгрузке — вы не участвовали")'),
    ('            notes.append("⚠️ Ishxona shikoyati — darhol bartaraf rejasi")',
     '            notes.append("⚠️ Жалоба офиса — сразу план устранения")'),
    ('                notes.append(f"📋 Sklad xato {m.group(1)} — qayta tekshiruv")',
     '                notes.append(f"📋 Ошибка склада {m.group(1)} — повторная проверка")'),
    ('            notes.append("🏆 Kun lideri — standartni hujjatlashtiring (yokoten)")',
     '            notes.append("🏆 Лидер дня — зафиксируйте стандарт (yokoten)")'),
])

apply("report_html.py", [
    ('    "omborga": "ОМБОРГА КИРИТИШ",', '    "omborga": "ПРИЁМ НА СКЛАД",'),
    ('    "ombor": "ОМБОР ХИЗМАТ",', '    "ombor": "СКЛАД — СЕРВИС",'),
    ('    "yuk": "ЮК ЖАРАЁНИ",', '    "yuk": "РАЗГРУЗКА",'),
    ('    "sklad": "СКЛАД НАЗОРАТ",', '    "sklad": "СКЛАД-КОНТРОЛЬ",'),
    ('    "navbatchi": "НАВБАТЧИЛИК",', '    "navbatchi": "ДЕЖУРСТВО",'),
    ('    "ishxona": "ИШХОНА НАЗОРАТ",', '    "ishxona": "ОФИС-КОНТРОЛЬ",'),
    ('    "faceid": "FACE ID DAVOMAT",', '    "faceid": "FACE ID",'),
    ('    "holat": "Ҳолат",', '    "holat": "Статус",'),
    ('    "dam": "Дам",', '    "dam": "Перерыв",'),
    ('    "son": "Сония",', '    "son": "Сек",'),
    ('    "ma\'lumot": "Маълумот",', '    "ma\'lumot": "Данные",'),
    ('    "shikoyat": "Шикоят",', '    "shikoyat": "Жалоба",'),
    ('    "info": "Маълумот",', '    "info": "Данные",'),
    ('        bits.append(f"Иш: {_fmt_work_duration(_parse_omborga_time(ish.group(1)))}")',
     '        bits.append(f"Работа: {_fmt_work_duration(_parse_omborga_time(ish.group(1)))}")'),
    ('        bits.append(f"Дам: {_fmt_work_duration(_parse_omborga_time(dam.group(1)))}")',
     '        bits.append(f"Пауза: {_fmt_work_duration(_parse_omborga_time(dam.group(1)))}")'),
    ('        bits.append(f"Иш: {fmt_duration(sec)}")',
     '        bits.append(f"Работа: {fmt_duration(sec)}")'),
    ('        bits.append(f"Келди: {keldi.group(1)}")',
     '        bits.append(f"Пришёл: {keldi.group(1)}")'),
    ('        bits.append(f"Кетди: {ketdi.group(1)}")',
     '        bits.append(f"Ушёл: {ketdi.group(1)}")'),
    ('        bits.append(f"Иш: {ish_daq.group(1)} daq")',
     '        bits.append(f"Работа: {ish_daq.group(1)} мин")'),
    ('        body, empty = _format_hub_time_body(summary, count_label="та")',
     '        body, empty = _format_hub_time_body(summary, count_label="шт.")'),
])

apply("adj_announcement_card.py", [
    ('        extra_line = f"Қўшимча бонус: {sign}{points} очко (рейтинг)"',
     '        extra_line = f"Доп. бонус: {sign}{points} очков (рейтинг)"'),
    ('        extra_line = f"Жарима: {sign}{points} очко (рейтинг)"',
     '        extra_line = f"Штраф: {sign}{points} очков (рейтинг)"'),
    ('        "ribbon_title": "ТАНТАНАВИЙ БОНУС" if is_bonus else "ЖАРИМА ОЧКО",',
     '        "ribbon_title": "ТОРЖЕСТВЕННЫЙ БОНУС" if is_bonus else "ШТРАФНЫЕ ОЧКИ",'),
    ('        "ribbon_sub": "Рейтинг жадвалида кўтарилди" if is_bonus else "Рейтингдан айирилди",',
     '        "ribbon_sub": "Поднялся в рейтинге" if is_bonus else "Снят с рейтинга",'),
    ('        "score_label": "БОНУС ОЧКО" if is_bonus else "ЖАРИМА",',
     '        "score_label": "БОНУСНЫЕ ОЧКИ" if is_bonus else "ШТРАФ",'),
    ('            "Жамоа фахрланади! Чемпионлик йўли — очиқ!"',
     '            "Команда гордится! Путь чемпиона открыт!"'),
    ('            else "Диққат: қайта такрорланмасин — жамоа сиздан яхшироқни кутмоқда."',
     '            else "Внимание: не повторять — команда ждёт от вас лучшего."'),
    ('''_UZ_MONTHS = (
    "",
    "январ",
    "феврал",
    "март",
    "апрел",
    "май",
    "июн",
    "июл",
    "август",
    "сентябр",
    "октябр",
    "ноябр",
    "декабр",
)''',
     '''_UZ_MONTHS = (
    "",
    "января",
    "февраля",
    "марта",
    "апреля",
    "мая",
    "июня",
    "июля",
    "августа",
    "сентября",
    "октября",
    "ноября",
    "декабря",
)'''),
    ('''_UZ_WEEKDAYS = (
    "душанба",
    "сешанба",
    "чорашанба",
    "пайшанба",
    "жума",
    "шанба",
    "якшанба",
)''',
     '''_UZ_WEEKDAYS = (
    "понедельник",
    "вторник",
    "среда",
    "четверг",
    "пятница",
    "суббота",
    "воскресенье",
)'''),
])

apply("forward_import.py", [
    ('        "⚠️ Bu forward tanilmadi.",', '        "⚠️ Этот forward не распознан.",'),
    ('        f"<i>Matn: {preview or \'(boʻsh)\'}…</i>",',
     '        f"<i>Текст: {preview or \'(пусто)\'}…</i>",'),
    ('            "📅 Sana topilmadi — xabarda sana yoki forward sanasi bo‘lishi kerak."',
     '            "📅 Дата не найдена — в сообщении нужна дата или дата forward."'),
    ('            "✅ Ishlaydi: <b>tugagan</b> xabarlar (Yakunlandi, REYTING, Текширув, шикоят).",',
     '            "✅ Работает: <b>завершённые</b> сообщения (Yakunlandi, REYTING, Текширув, шикоят).",'),
    ('            "❌ Ishlamaydi: faqat rasm/video (matn/caption yo‘q), LIVE yangilanishlar.",',
     '            "❌ Не работает: только фото/видео (без текста/подписи), LIVE-обновления.",'),
    ('            "Kategoriya: /import",', '            "Категория: /import",'),
])

apply("startup_health.py", [
    ('        "🚀 <b>Bot ishga tushdi</b>",', '        "🚀 <b>Бот запущен</b>",'),
    ('        f"📊 Hisobotlar: <b>{stats.get(\'reports\', 0)}</b>",',
     '        f"📊 Отчёты: <b>{stats.get(\'reports\', 0)}</b>",'),
    ('        f"🔗 Hub yozuvlar: <b>{stats.get(\'hub_events\', 0)}</b>",',
     '        f"🔗 Записи Hub: <b>{stats.get(\'hub_events\', 0)}</b>",'),
    ('        f"👥 Ulangan xodimlar: <b>{stats.get(\'links\', 0)}</b>",',
     '        f"👥 Привязанные сотрудники: <b>{stats.get(\'links\', 0)}</b>",'),
    ('            f"♻️ Baseline tiklandi: {br.get(\'before\', 0)} → {br.get(\'after\', 0)} hisobot"',
     '            f"♻️ Baseline восстановлен: {br.get(\'before\', 0)} → {br.get(\'after\', 0)} отчётов"'),
    ('        lines.append(f"🧹 Hub purge: {hp} ta noto\'g\'ri yozuv o\'chirildi")',
     '        lines.append(f"🧹 Hub purge: удалено неверных записей {hp}")'),
    ('        lines.append(f"♻️ Hub restore: {hres} ta yozuv tiklandi")',
     '        lines.append(f"♻️ Hub restore: восстановлено записей {hres}")'),
    ('            f"🧹 Minus tozalash: hub {rmr.get(\'hub_events\', 0)}, "',
     '            f"🧹 Очистка минусов: hub {rmr.get(\'hub_events\', 0)}, "'),
    ('        lines.append(f"🔧 Hub repair: {hr} ta guruh tuzatildi")',
     '        lines.append(f"🔧 Hub repair: исправлено групп {hr}")'),
    ('                "⚠️ <b>DB hali kam</b> — backup JSON yuboring yoki /repairhub",',
     '                "⚠️ <b>БД пока мало</b> — отправьте backup JSON или /repairhub",'),
    ('                "✅ Ma\'lumotlar joyida. Deploydan keyin saqlanadi.",',
     '                "✅ Данные на месте. После деплоя сохранятся.",'),
    ('                "⚠️ Volume yo\'q — /data mount qiling!",',
     '                "⚠️ Нет Volume — смонтируйте /data!",'),
    ('        "📐 Kunlik ochko jadvali asosiy hisobot PNG ichida (bitta xabar)."',
     '        "📐 Таблица дневных очков внутри основного PNG-отчёта (одно сообщение)."'),
])

apply("analytics_extensions.py", [
    ('            alerts.append({"severity": "low", "employee": emp, "text": "Bugun faoliyat yo\'q"})',
     '            alerts.append({"severity": "low", "employee": emp, "text": "Сегодня нет активности"})'),
])

print("phase3 py done")
