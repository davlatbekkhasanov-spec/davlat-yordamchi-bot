# one-shot i18n helper — deleted after run
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def sub(path: str, mapping: list[tuple[str, str]]) -> None:
    p = ROOT / path
    text = p.read_text(encoding="utf-8")
    orig = text
    for old, new in mapping:
        if old == new:
            continue
        if old not in text:
            print(f"MISS {path}: {old[:80]!r}")
            continue
        text = text.replace(old, new)
    if text != orig:
        p.write_text(text, encoding="utf-8")
        print(f"OK {path}")
    else:
        print(f"NOCHANGE {path}")


# ---------- button constants insertion in bot.py ----------
bot = (ROOT / "bot.py").read_text(encoding="utf-8")
MARKER = """    "Фасовка": "Автоматически после фото и «Завершить» в боте маркировки (старое имя).",
}
"""
INSERT = """    "Фасовка": "Автоматически после фото и «Завершить» в боте маркировки (старое имя).",
}

BTN_CANCEL = "❌ Отмена"
CANCEL_TEXTS = frozenset({BTN_CANCEL, "❌ Бекор қилиш"})
BTN_MORE_CAT = "➕ Ещё категория"
MORE_CAT_TEXTS = frozenset({BTN_MORE_CAT, "➕ Яна категория"})
BTN_DONE = "✅ Готово"
DONE_TEXTS = frozenset({BTN_DONE, "✅ Якунлаш"})
BTN_UNDO = "↩️ Отменить"
UNDO_TEXTS = frozenset({BTN_UNDO, "↩️ Ундо"})
BTN_TODAY = "📌 Сегодня"
BTN_YDAY = "📌 Вчера"
BTN_OTHER_DATE = "🗓 Другая дата"
DATE_PICK_TEXTS = frozenset(
    {BTN_TODAY, BTN_YDAY, BTN_OTHER_DATE, "📌 Бугун", "📌 Кеча", "🗓 Бошқа сана"}
)
BTN_ALL_EMP = "✅ Все сотрудники"
ALL_EMP_TEXTS = frozenset({BTN_ALL_EMP, "✅ Ҳамма ходим"})
BTN_ALL_CAT = "✅ Все категории"
ALL_CAT_TEXTS = frozenset({BTN_ALL_CAT, "✅ Ҳамма категория"})
BTN_DEL_CONFIRM = "🗑 Подтверждаю удаление"
DEL_CONFIRM_TEXTS = frozenset({BTN_DEL_CONFIRM, "🗑 Ўчиришни тасдиқлайман"})
"""
if MARKER not in bot:
    raise SystemExit("bot.py marker missing")
if "CANCEL_TEXTS" not in bot:
    bot = bot.replace(MARKER, INSERT, 1)

bot_map = [
    ('KeyboardButton(text="❌ Отмена")', "KeyboardButton(text=BTN_CANCEL)"),
    ('KeyboardButton(text="➕ Ещё категория")', "KeyboardButton(text=BTN_MORE_CAT)"),
    ('KeyboardButton(text="✅ Готово")', "KeyboardButton(text=BTN_DONE)"),
    ('KeyboardButton(text="↩️ Ундо")', "KeyboardButton(text=BTN_UNDO)"),
    ('KeyboardButton(text="📌 Бугун")', "KeyboardButton(text=BTN_TODAY)"),
    ('KeyboardButton(text="📌 Кеча")', "KeyboardButton(text=BTN_YDAY)"),
    ('KeyboardButton(text="🗓 Бошқа сана")', "KeyboardButton(text=BTN_OTHER_DATE)"),
    ('KeyboardButton(text="✅ Ҳамма ходим")', "KeyboardButton(text=BTN_ALL_EMP)"),
    ('KeyboardButton(text="✅ Ҳамма категория")', "KeyboardButton(text=BTN_ALL_CAT)"),
    ('KeyboardButton(text="🗑 Ўчиришни тасдиқлайман")', "KeyboardButton(text=BTN_DEL_CONFIRM)"),
    ('        "✅ Ҳамма ходим",\n        "✅ Ҳамма категория",\n        "➕ Ещё категория",\n        "✅ Готово",\n        "↩️ Ундо",\n        "❌ Отмена",\n        "📌 Бугун",\n        "📌 Кеча",\n        "🗓 Бошқа сана",\n        "🗑 Ўчиришни тасдиқлайман",',
     '        BTN_ALL_EMP,\n        BTN_ALL_CAT,\n        BTN_MORE_CAT,\n        BTN_DONE,\n        BTN_UNDO,\n        BTN_CANCEL,\n        "❌ Бекор қилиш",\n        BTN_TODAY,\n        BTN_YDAY,\n        BTN_OTHER_DATE,\n        "📌 Бугун",\n        "📌 Кеча",\n        "🗓 Бошқа сана",\n        BTN_DEL_CONFIRM,\n        "🗑 Ўчиришни тасдиқлайман",'),
    ('m.text == "❌ Отмена"', "m.text in CANCEL_TEXTS"),
    ('m.text == "➕ Ещё категория"', "m.text in MORE_CAT_TEXTS"),
    ('m.text == "✅ Готово"', "m.text in DONE_TEXTS"),
    ('m.text == "↩️ Ундо"', "m.text in UNDO_TEXTS"),
    ('m.text in {"📌 Бугун", "📌 Кеча", "🗓 Бошқа сана"}', "m.text in DATE_PICK_TEXTS"),
    ('m.text in (EMPLOYEES + [BTN_ALL_EMPLOYEES])', "m.text in (EMPLOYEES + list(ALL_EMP_TEXTS) + [BTN_ALL_EMPLOYEES])"),
    ('(m.text in EMPLOYEES or m.text == "✅ Ҳамма ходим")', "(m.text in EMPLOYEES or m.text in ALL_EMP_TEXTS)"),
    ('m.text == "✅ Ҳамма ходим"', "m.text in ALL_EMP_TEXTS"),
    ('canonical_category(m.text) in CATEGORIES or m.text == "✅ Ҳамма категория"', "canonical_category(m.text) in CATEGORIES or m.text in ALL_CAT_TEXTS"),
    ('m.text == "✅ Ҳамма категория"', "m.text in ALL_CAT_TEXTS"),
    ('m.text == "🗑 Ўчиришни тасдиқлайман"', "m.text in DEL_CONFIRM_TEXTS"),
    ('    if message.text == "📌 Бугун":', '    if message.text in {BTN_TODAY, "📌 Бугун"}:'),
    ('    elif message.text == "📌 Кеча":', '    elif message.text in {BTN_YDAY, "📌 Кеча"}:'),
    ('    ad["employee"] = None if message.text == "✅ Ҳамма ходим" else message.text', "    ad[\"employee\"] = None if message.text in ALL_EMP_TEXTS else message.text"),
    ('    ad["category"] = None if message.text == "✅ Ҳамма категория" else canonical_category(message.text)', "    ad[\"category\"] = None if message.text in ALL_CAT_TEXTS else canonical_category(message.text)"),
    ('m.text == BTN_ADJ_CONFIRM', "m.text in {BTN_ADJ_CONFIRM, \"✅ Тасдиқлаш\"}"),
    ('m.text == BTN_ADMIN_STATUS', "m.text in {BTN_ADMIN_STATUS, \"📊 Tizim holati\"}"),
    ('m.text == BTN_ANALYTICS', "m.text in {BTN_ANALYTICS, \"📈 Kaizen tahlil\"}"),
    ('m.text == BTN_RANKING', "m.text in {BTN_RANKING, \"🏆 Reyting\"}"),
    ('m.text == BTN_PREVIEW_REPORT', "m.text in {BTN_PREVIEW_REPORT, \"👁 Hisobot ko'rish\"}"),
    ('m.text == BTN_ADMIN_EMP_REPORT', "m.text in {BTN_ADMIN_EMP_REPORT, \"👥 Xodim hisoboti\"}"),
    ('m.text == BTN_ADMIN_PHOTO', "m.text in {BTN_ADMIN_PHOTO, \"📷 Xodim rasmi\"}"),
    ('m.text == BTN_BONUS', "m.text in {BTN_BONUS, \"➕ Бонус очко\"}"),
    ('m.text == BTN_PENALTY', "m.text in {BTN_PENALTY, \"➖ Жарима очко\"}"),
    ('    if text == BTN_ALL_EMPLOYEES:', "    if text in ALL_EMP_TEXTS or text == BTN_ALL_EMPLOYEES:"),
]
for old, new in bot_map:
    if old not in bot:
        print(f"MISS bot.py struct: {old[:90]!r}")
    else:
        bot = bot.replace(old, new)

# user-facing bot.py strings
bot_ui = [
    ('        return "🔥 Зўр! Бугун темп жуда баланд!"', '        return "🔥 Отлично! Сегодня темп очень высокий!"'),
    ('        return "👏 Жуда яхши! Кечагидан юқори!"', '        return "👏 Очень хорошо! Выше, чем вчера!"'),
    ('        return "💪 Барқарор! Озгина босим берсак, янада зўр бўлади!"', '        return "💪 Стабильно! Ещё чуть давления — и будет ещё лучше!"'),
    ('        return "🫶 Ҳеч гап йўқ. Бугун сал пастроқ, эртага қайтариб оламиз!"', '        return "🫶 Ничего страшного. Сегодня чуть ниже — завтра наверстаем!"'),
    ('    return "🙂 Бугун сал камроқ. Руҳни туширмаймиз — темпни яна ошириб кетамиз!"', '    return "🙂 Сегодня чуть меньше. Не сдаёмся — снова поднимем темп!"'),
    ('            caption=f"📊 Ochko jadvali · {period} · {ref.isoformat()}"', '            caption=f"📊 Таблица очков · {period} · {ref.isoformat()}"'),
    ('        await safe_ranking_send(box(lines, title="🏆 PERIOD REYTING"))', '        await safe_ranking_send(box(lines, title="🏆 РЕЙТИНГ ЗА ПЕРИОД"))'),
    ('        overall_text = "Кеча маълумот йўқ. Бугун яхши старт! 💪"', '        overall_text = "За вчера данных нет. Сегодня — хороший старт! 💪"'),
    ('        overall_text = f"Кечага нисбатан: {overall_delta:+d}. {motivational(overall_delta)}"', '        overall_text = f"К вчерашнему: {overall_delta:+d}. {motivational(overall_delta)}"'),
    ('        note = "📎 Namuna (demo). Haqiqiy hisobot — kategoriya kiritib 👁 bosing."', '        note = "📎 Образец (демо). Реальный отчёт — введите категорию и нажмите 👁."'),
    ('            await message.answer("Avval /link va /start bosing.")', '            await message.answer("Сначала выполните /link и /start.")'),
    ('            note = "⚠️ Hali ma\'lumot yo\'q — namuna ko\'rinishi. Kategoriya qo\'shing yoki /preview_demo"', '            note = "⚠️ Пока нет данных — показан образец. Добавьте категорию или /preview_demo"'),
    ('            note = f"👁 Preview · {emp} · +{card.grand_total} ochko (guruhga hali yuborilmadi)"', '            note = f"👁 Предпросмотр · {emp} · +{card.grand_total} очков (в группу ещё не отправлено)"'),
    ('        await message.answer(f"🌐 Brauzerda namuna: {url}/preview")', '        await message.answer(f"🌐 Образец в браузере: {url}/preview")'),
    ('        return ("—", "Ҳали маълумот йўқ.")', '        return ("—", "Пока нет данных.")'),
    ('        return ("A", "Яккасиз — яхши темп!")', '        return ("A", "Вы один — хороший темп!")'),
    ('        return ("D", "Бугун ҳали старт бўлмади. Бирта иш билан очиб кетамиз 💪")', '        return ("D", "Сегодня ещё нет старта. Откроем день хотя бы одной работой 💪")'),
    ('        return ("A+", "Лидер! Шу темпни ушлаб турсак, жуда катта натижа бўлади 🔥")', '        return ("A+", "Лидер! Если удержим темп — будет отличный результат 🔥")'),
    ('        return ("A", "Жуда яхши! Барқарорликни сақласак, лидерликка чиқасиз 👏")', '        return ("A", "Отлично! Сохраним стабильность — выйдете в лидеры 👏")'),
    ('        return ("B", "Нормал темп. Озгина босим — натижа яна юқори бўлади 💪")', '        return ("B", "Нормальный темп. Ещё чуть давления — результат будет выше 💪")'),
    ('        return ("C", "Ўртача. Ҳозирдан бир-икки йўналишни кучайтирсак, тез ўсиш бўлади 🙂")', '        return ("C", "Средне. Усилим пару направлений — рост будет быстрее 🙂")'),
    ('    return ("D", "Бугун пастроқ. Руҳни туширмаймиз — эртага қайтарамиз 🫶")', '    return ("D", "Сегодня ниже. Не сдаёмся — завтра наверстаем 🫶")'),
    ('        await message.answer("✅ Уланиш учун: <b>/link 1234</b>", parse_mode="HTML")', '        await message.answer("✅ Для привязки: <b>/link 1234</b>", parse_mode="HTML")'),
    ('        await message.answer("❌ PIN нотўғри. Админдан PIN сўранг.")', '        await message.answer("❌ Неверный PIN. Запросите PIN у администратора.")'),
    ('        await message.answer("❌ PIN eski xodimga bog\'langan. Admindan yangi PIN so\'rang.")', '        await message.answer("❌ PIN привязан к бывшему сотруднику. Запросите новый PIN у администратора.")'),
    ('    await message.answer(f"✅ Уланди: <b>{html.escape(employee)}</b>\\nЭнди /start босинг.", parse_mode="HTML")', '    await message.answer(f"✅ Привязано: <b>{html.escape(employee)}</b>\\nТеперь нажмите /start.", parse_mode="HTML")'),
    (
        '''                "Сиз админсиз. PIN bilan ham ulanishingiz mumkin: <b>/link 1234</b>\\n\\n"
                "Tizim holatini ko'rish uchun tugmani bosing 👇",''',
        '''                "Вы администратор. Можно также привязаться PIN: <b>/link 1234</b>\\n\\n"
                "Нажмите кнопку, чтобы посмотреть состояние системы 👇",''',
    ),
    (
        '''                "Сиз ҳали уланмагансиз.\\nАдмин берган PIN билан уланинг:\\n<b>/link 1234</b>",''',
        '''                "Вы ещё не привязаны.\\nПривяжитесь PIN, который дал администратор:\\n<b>/link 1234</b>",''',
    ),
    ('    await message.answer("Бекор қилинди. /start", reply_markup=ReplyKeyboardRemove())', '    await message.answer("Отменено. /start", reply_markup=ReplyKeyboardRemove())'),
    (
        '''        "👥 Qaysi xodimning <b>bugungi</b> hisobot kartochkasini ko'rmoqchisiz?\\n"
        "Faqat sizga yuboriladi (guruhga emas).",''',
        '''        "👥 Чью <b>сегодняшнюю</b> карточку отчёта показать?\\n"
        "Отправлю только вам (не в группу).",''',
    ),
    ('            f"⏳ {len(EMPLOYEES)} ta xodim hisoboti yuborilmoqda…",', '            f"⏳ Отправляю отчёты {len(EMPLOYEES)} сотрудников…",'),
    ('        await message.answer(f"✅ Tayyor: {sent}/{len(EMPLOYEES)} ta hisobot yuborildi.")', '        await message.answer(f"✅ Готово: отправлено {sent}/{len(EMPLOYEES)} отчётов.")'),
    ('    await message.answer("👇 Boshqa xodim uchun yana tanlang yoki tugmalardan foydalaning.", reply_markup=admin_status_kb())', '    await message.answer("👇 Выберите другого сотрудника или воспользуйтесь кнопками.", reply_markup=admin_status_kb())'),
    (
        '''            "Avval ro'yxatdan xodimni tanlang.\\n"
            "Ism bosilgach «Endi rasm yuboring» degan xabar chiqishi kerak."''',
        '''            "Сначала выберите сотрудника из списка.\\n"
            "После нажатия имени должно появиться «Теперь отправьте фото»."''',
    ),
    ('        await message.answer("📷 Endi rasm yuboring (foto file).")', '        await message.answer("📷 Теперь отправьте фото (файл изображения).")'),
    ('    await message.answer("Бекор қилинди.", reply_markup=kb)', '    await message.answer("Отменено.", reply_markup=kb)'),
    (
        '''        "Agar ish botida tugatgan bo'lsangiz, /start bosing — ma'lumot yangilanadi.\\n"''',
        '''        "Если уже завершили в рабочем боте, нажмите /start — данные обновятся.\\n"''',
    ),
    ('        await message.answer("Аввал /start босинг.")', '        await message.answer("Сначала нажмите /start.")'),
    ('    await message.answer("✍️ Рақам киритинг (фақат сон):", reply_markup=ReplyKeyboardRemove())', '    await message.answer("✍️ Введите число (только цифры):", reply_markup=ReplyKeyboardRemove())'),
    ('            "Маълумот иш ботларидан автоматик ҳисобга олинади.",', '            "Данные учитываются автоматически из рабочих ботов.",'),
    (
        '''                "⏳ Bazada vaqtincha bandlik. 5–10 soniya kutib, raqamni qayta yuboring.",''',
        '''                "⏳ База временно занята. Подождите 5–10 секунд и отправьте число снова.",''',
    ),
    ('        ytxt = f"Кечага: {delta:+d}"', '        ytxt = f"К вчерашнему: {delta:+d}"'),
    ('        ytxt = "Кеча: киритилмаган"', '        ytxt = "Вчера: не введено"'),
    ('        plan_txt = f"План: {period_sum}/{plan} ({pct}%) | Қолди: {left}"', '        plan_txt = f"План: {period_sum}/{plan} ({pct}%) | Осталось: {left}"'),
    ('        plan_txt = "План: қўйилмаган"', '        plan_txt = "План: не задан"'),
    (
        '''        f"✅ Сақланди.\\n"
        f"🧩 {cat}\\n"
        f"Бугун жами: <b>{today_sum}</b> ({ytxt})\\n"
        f"Период (2-сана): <b>{period_sum}</b>\\n"
        f"{plan_txt}\\n\\n"
        f"{motivational(mot_delta)}\\n"
        f"Энди нима қиламиз?",''',
        '''        f"✅ Сохранено.\\n"
        f"🧩 {cat}\\n"
        f"Итого сегодня: <b>{today_sum}</b> ({ytxt})\\n"
        f"Период (со 2-го числа): <b>{period_sum}</b>\\n"
        f"{plan_txt}\\n\\n"
        f"{motivational(mot_delta)}\\n"
        f"Что дальше?",''',
    ),
    ('        "📌 Категорияни танланг:",', '        "📌 Выберите категорию:",'),
    ('        await message.answer("❗ Ҳали ҳеч нарса киритилмаган. /start", reply_markup=ReplyKeyboardRemove())', '        await message.answer("❗ Пока ничего не введено. /start", reply_markup=ReplyKeyboardRemove())'),
    ('            f"📅 Сана: {today_iso}",', '            f"📅 Дата: {today_iso}",'),
    ('            f"👤 Ходим: {emp}",', '            f"👤 Сотрудник: {emp}",'),
    ('            f"🗓 Период (2-сана): {period}",', '            f"🗓 Период (со 2-го числа): {period}",'),
    ('                ytxt = "йўқ"', '                ytxt = "нет"'),
    ('            lines.append(f"  Бугун: {t_sum} | Период: {p_sum} | Кеча: {ytxt}")', '            lines.append(f"  Сегодня: {t_sum} | Период: {p_sum} | Вчера: {ytxt}")'),
    ('        lines.append(f"⭐ Энг кучли йўналиш: {best_cat} (+{best_add})")', '        lines.append(f"⭐ Сильнейшее направление: {best_cat} (+{best_add})")'),
    ('        lines.append(f"🔥 Умумий баҳо: {overall_text}")', '        lines.append(f"🔥 Общая оценка: {overall_text}")'),
    ('        await safe_report_send(box(lines, title="КУНЛИК ҲИСОБОТ (ЯКУН)"), private_fallback=tg_id)', '        await safe_report_send(box(lines, title="ЕЖЕДНЕВНЫЙ ОТЧЁТ (ИТОГ)"), private_fallback=tg_id)'),
    ('        done_note = "✅ Якунланди. Hisobot guruhga yuborildi. /start bilan yangi hisobot."', '        done_note = "✅ Готово. Отчёт отправлен в группу. Новый отчёт — /start."'),
    (
        '''            f"✅ Якунlandi. Hisobot admin lichkasiga yuborildi "''',
        '''            f"✅ Готово. Отчёт отправлен в личку администратора "''',
    ),
    ('        await message.answer("Аввал /link билан уланинг.")', '        await message.answer("Сначала привяжитесь через /link.")'),
    ('        f"📅 Бугун: {today_iso} | Кеча: {yday_iso}",', '        f"📅 Сегодня: {today_iso} | Вчера: {yday_iso}",'),
    ('            ytxt = f"кечага {d:+d}"', '            ytxt = f"к вчерашнему {d:+d}"'),
    ('            ytxt = "кеча йўқ"', '            ytxt = "вчера нет"'),
    ('        lines.append(f"• {cat}: бугун {t} ({ytxt}) | период {p}")', '        lines.append(f"• {cat}: сегодня {t} ({ytxt}) | период {p}")'),
    ('    await message.answer(box(lines, title="МЕНИНГ СТАТИСТИКАМ"), parse_mode="HTML")', '    await message.answer(box(lines, title="МОЯ СТАТИСТИКА"), parse_mode="HTML")'),
    ('        await message.answer("❗ Бекор қилиш учун ёзув йўқ.")', '        await message.answer("❗ Нет записи для отмены.")'),
    ('        box([f"Бекор қилинди: {cat}", f"-{val} | {day_iso}", f"Вақт: {created_at}"], title="УНДО"),', '        box([f"Отменено: {cat}", f"-{val} | {day_iso}", f"Время: {created_at}"], title="ОТМЕНА ВВОДА"),'),
    ('        blocks.append(f"Бугун жами: {total_today} | Баҳо: {grade}")', '        blocks.append(f"Итого сегодня: {total_today} | Оценка: {grade}")'),
    ('            blocks.append(f"⭐ Кучли йўналиш: {best_cat} ({best_val})")', '            blocks.append(f"⭐ Сильное направление: {best_cat} ({best_val})")'),
    ('        blocks.append(f"Изоҳ: {comment}")', '        blocks.append(f"Комментарий: {comment}")'),
    ('        blocks.append("Ҳали ҳеч кимдан маълумот киритилмаган.")', '        blocks.append("Пока никто не ввёл данные.")'),
    ('        await message.answer("Бу командани личкада ишлатинг: /delete")', '        await message.answer("Используйте эту команду в личке: /delete")'),
    ('    await message.answer("Қайси санадаги хатони ўчирамиз?", reply_markup=delete_date_kb())', '    await message.answer("Ошибку за какую дату удаляем?", reply_markup=delete_date_kb())'),
    ('        await message.answer(f"Сана танланди: {day_iso}\\nҚайси ходимники?", reply_markup=employees_kb(with_all=True))', '        await message.answer(f"Дата выбрана: {day_iso}\\nЧьи данные?", reply_markup=employees_kb(with_all=True))'),
    ('        await message.answer("Санани ёзинг (YYYY-MM-DD). Масалан: 2026-03-02", reply_markup=ReplyKeyboardRemove())', '        await message.answer("Введите дату (YYYY-MM-DD). Например: 2026-03-02", reply_markup=ReplyKeyboardRemove())'),
    ('    await message.answer("Қайси категория? (ёки \'Ҳамма категория\')", reply_markup=delete_category_kb())', '    await message.answer("Какая категория? (или «Все категории»)", reply_markup=delete_category_kb())'),
    ('    emp = ad["employee"] or "ҲАММА ХОДИМ"', '    emp = ad["employee"] or "ВСЕ СОТРУДНИКИ"'),
    ('    cat = ad["category"] or "ҲАММА КАТЕГОРИЯ"', '    cat = ad["category"] or "ВСЕ КАТЕГОРИИ"'),
    ('        box([f"Сана: {day_iso}", f"Ходим: {emp}", f"Категория: {cat}", "", "Шу маълумот ўчирилсинми?"], title="ЎЧИРИШ ТАСДИҒИ"),', '        box([f"Дата: {day_iso}", f"Сотрудник: {emp}", f"Категория: {cat}", "", "Удалить эти данные?"], title="ПОДТВЕРЖДЕНИЕ УДАЛЕНИЯ"),'),
    ('        box([f"Ўчирилди: {before} та ёзув", f"Сана: {day_iso}", f"Ходим: {emp or \'ҲАММА\'}", f"Категория: {cat or \'ҲАММА\'}"], title="ТАЙЁР ✅"),', '        box([f"Удалено записей: {before}", f"Дата: {day_iso}", f"Сотрудник: {emp or \'ВСЕ\'}", f"Категория: {cat or \'ВСЕ\'}"], title="ГОТОВО ✅"),'),
    ('        await message.answer("Бу командани личкада ишлатинг: /del YYYY-MM-DD | Employee | Category/ALL")', '        await message.answer("Используйте эту команду в личке: /del YYYY-MM-DD | Employee | Category/ALL")'),
    ('        await message.answer("Формат:\\n/del YYYY-MM-DD | Employee | Category/ALL\\nМисол:\\n/del 2026-03-02 | Rajabboev Pulat | Пересчет товаров")', '        await message.answer("Формат:\\n/del YYYY-MM-DD | Employee | Category/ALL\\nПример:\\n/del 2026-03-02 | Rajabboev Pulat | Пересчет товаров")'),
    ('        await message.answer("❌ Сана нотўғри. YYYY-MM-DD бўлсин.")', '        await message.answer("❌ Неверная дата. Нужен формат YYYY-MM-DD.")'),
    ('        await message.answer("❌ Employee нотўғри. Ёки ALL ёзинг.")', '        await message.answer("❌ Неверный сотрудник. Или напишите ALL.")'),
    ('            await message.answer("❌ Category нотўғри. Ёки ALL ёзинг.")', '            await message.answer("❌ Неверная категория. Или напишите ALL.")'),
    ('        box([f"Ўчирилди: {before} та ёзув", f"Сана: {day_iso}", f"Ходим: {emp}", f"Категория: {parts[2] if len(parts)>=3 else \'ALL\'}"], title="ТЕЗКОР /del ✅"),', '        box([f"Удалено записей: {before}", f"Дата: {day_iso}", f"Сотрудник: {emp}", f"Категория: {parts[2] if len(parts)>=3 else \'ALL\'}"], title="БЫСТРОЕ /del ✅"),'),
    ('        lines.append(f"ҲИСОБОТ: БУГУН ({today_iso})")', '        lines.append(f"ОТЧЁТ: СЕГОДНЯ ({today_iso})")'),
    ('        lines.append(f"ҲИСОБОТ: КЕЧА ({yday_iso})")', '        lines.append(f"ОТЧЁТ: ВЧЕРА ({yday_iso})")'),
    ('        lines.append(f"ҲИСОБОТ: ПЕРИОД (2-сана) [{period}]")', '        lines.append(f"ОТЧЁТ: ПЕРИОД (со 2-го числа) [{period}]")'),
    ('        lines.append("Ҳали маълумот йўқ.")', '        lines.append("Пока нет данных.")'),
    ('        key = f"БУГУН {today_iso}"', '        key = f"СЕГОДНЯ {today_iso}"'),
    ('        key = f"КЕЧА {yday_iso}"', '        key = f"ВЧЕРА {yday_iso}"'),
    ('        key = f"ПЕРИОД {period}"', '        key = f"ПЕРИОД {period}"'),
    ('    lines = [f"РЕЙТИНГ ({key})", ""]', '    lines = [f"РЕЙТИНГ ({key})", ""]'),
    ('    lines.append("🙂 ҚЎЛЛАБ-ҚУВВАТЛАШ (Bottom 5):")', '    lines.append("🙂 ПОДДЕРЖКА (Bottom 5):")'),
    ('    lines.append("Изоҳ: паст натижа — ёмон дегани эмас. Мақсад: барқарор ўсиш 🤝")', '    lines.append("Комментарий: низкий результат — не значит «плохо». Цель: стабильный рост 🤝")'),
    ('        await message.answer(f"❌ Xato: {html.escape(str(e))}", parse_mode="HTML")', '        await message.answer(f"❌ Ошибка: {html.escape(str(e))}", parse_mode="HTML")'),
    ('        await message.answer(f"✅ Reyting yuborildi: {day_iso} → chat {ranking_chat_id()}")', '        await message.answer(f"✅ Рейтинг отправлен: {day_iso} → chat {ranking_chat_id()}")'),
    ('        await message.answer(f"ℹ️ {day_iso} uchun reyting allaqachon yuborilgan (--force bilan qayta yuboring).")', '        await message.answer(f"ℹ️ Рейтинг за {day_iso} уже отправлен (повторите с --force).")'),
    ('        lines.append(f"ЛИДЕРЛАР: БУГУН ({today_iso})")', '        lines.append(f"ЛИДЕРЫ: СЕГОДНЯ ({today_iso})")'),
    ('        lines.append(f"ЛИДЕРЛАР: ПЕРИОД (2-сана) [{period}]")', '        lines.append(f"ЛИДЕРЫ: ПЕРИОД (со 2-го числа) [{period}]")'),
    ('        f"Период (2-сана): {period}",', '        f"Период (со 2-го числа): {period}",'),
    ('        f"Бугун: {today_iso} | Кеча: {yday_iso}",', '        f"Сегодня: {today_iso} | Вчера: {yday_iso}",'),
    ('    lines.append("📌 Период бўйича умумий (Top 10):")', '    lines.append("📌 Итого за период (Top 10):")'),
    ('    lines.append("⭐ Ким қаерда кучли (период):")', '    lines.append("⭐ Кто в чём силён (период):")'),
    ('    lines.extend(strong_lines if strong_lines else ["Ҳали маълумот йўқ."])', '    lines.extend(strong_lines if strong_lines else ["Пока нет данных."])'),
    (
        '''            "📥 <b>Import</b> — guruh ko'rsatkichlari\\n\\n"
            "Har qator (bir format):\\n"
            "<code>2026-06-03|Mustafoev Abdullo|Приход|12</code>\\n"
            "<code>03.06.2026  Ruziboev Sindor  Перемещение  +10</code>\\n\\n"
            "Yoki CSV fayl yuboring (.csv).\\n"
            "Yoki matnni shu yerga yuboring: <code>/importpaste</code> + matn.",''',
        '''            "📥 <b>Импорт</b> — показатели группы\\n\\n"
            "Каждая строка (один формат):\\n"
            "<code>2026-06-03|Mustafoev Abdullo|Приход|12</code>\\n"
            "<code>03.06.2026  Ruziboev Sindor  Перемещение  +10</code>\\n\\n"
            "Или отправьте CSV-файл (.csv).\\n"
            "Или пришлите текст сюда: <code>/importpaste</code> + текст.",''',
    ),
    ('            "❌ Import bo\'lmadi.\\n" + "\\n".join(errs[:15]),', '            "❌ Импорт не выполнен.\\n" + "\\n".join(errs[:15]),'),
    ('    summary = f"✅ {n} ta yozuv kiritildi."', '    summary = f"✅ Внесено записей: {n}."'),
    ('        summary += f"\\n⚠️ {len(errs)} xato:\\n" + "\\n".join(errs[:10])', '        summary += f"\\n⚠️ Ошибок: {len(errs)}:\\n" + "\\n".join(errs[:10])'),
    ('            await message.answer("❌ CSV import xato.\\n" + "\\n".join(errs[:12]))', '            await message.answer("❌ Ошибка импорта CSV.\\n" + "\\n".join(errs[:12]))'),
    ('        msg = f"✅ CSV: {n} ta yozuv kiritildi."', '        msg = f"✅ CSV: внесено записей: {n}."'),
    ('            msg += f"\\n⚠️ {len(errs)} xato."', '            msg += f"\\n⚠️ Ошибок: {len(errs)}."'),
    ('        await message.answer(f"❌ CSV xato: {html.escape(str(e))}", parse_mode="HTML")', '        await message.answer(f"❌ Ошибка CSV: {html.escape(str(e))}", parse_mode="HTML")'),
    (
        '''        "📥 <b>Hisobot yuboring</b>\\n\\n"
        "Guruhdan kartalarni <b>shu chatga</b> yuboring (forward yoki oddiy).\\n"
        "Har bir xabar <b>darhol DB ga</b> kiradi — /forwarddone kerak emas.\\n\\n"
        "• Ombor, omborga, yuk, sklad, ishxona kartalari\\n"
        "• Kategoriya: <code>2026-06-03|Ism|Приход|12</code>\\n\\n"
        "Tekshirish: /hubtoday · /backup",''',
        '''        "📥 <b>Отправьте отчёт</b>\\n\\n"
        "Перешлите карточки из группы <b>в этот чат</b> (forward или обычным сообщением).\\n"
        "Каждое сообщение <b>сразу попадает в БД</b> — /forwarddone не нужен.\\n\\n"
        "• Карточки Ombor, omborga, yuk, sklad, ishxona\\n"
        "• Категория: <code>2026-06-03|Ism|Приход|12</code>\\n\\n"
        "Проверка: /hubtoday · /backup",''',
    ),
    ('        lines = ["✅ <b>Saqlandi</b> (boshqa botlar):"]', '        lines = ["✅ <b>Сохранено</b> (другие боты):"]'),
    ('            lines.append(f"… +{len(merged) - 6} ta")', '            lines.append(f"… +{len(merged) - 6}")'),
    ('        msg = f"✅ <b>Kategoriya:</b> {n} ta yozuv kiritildi."', '        msg = f"✅ <b>Категория:</b> внесено записей: {n}."'),
    ('            msg += f"\\n⚠️ {len(cat_errs)} qator o\'tkazib yuborildi."', '            msg += f"\\n⚠️ Пропущено строк: {len(cat_errs)}."'),
    ('    await message.answer(box([f"Бугун: {today_iso}", "Маълумотлар 0 қилинди ✅"], title="RESET TODAY"), parse_mode="HTML")', '    await message.answer(box([f"Сегодня: {today_iso}", "Данные обнулены ✅"], title="RESET TODAY"), parse_mode="HTML")'),
    ('    await message.answer(box([f"Кеча: {yday_iso}", "Маълумотлар 0 қилинди ✅"], title="RESET YESTERDAY"), parse_mode="HTML")', '    await message.answer(box([f"Вчера: {yday_iso}", "Данные обнулены ✅"], title="RESET YESTERDAY"), parse_mode="HTML")'),
    ('    await message.answer(box([f"Период: {period}", "Маълумотлар 0 қилинди ✅"], title="RESET PERIOD"), parse_mode="HTML")', '    await message.answer(box([f"Период: {period}", "Данные обнулены ✅"], title="RESET PERIOD"), parse_mode="HTML")'),
    ('    await message.answer(box(["Ҳамма маълумотлар ўчди ✅"], title="RESET ALL"), parse_mode="HTML")', '    await message.answer(box(["Все данные удалены ✅"], title="RESET ALL"), parse_mode="HTML")'),
    ('            "Мисол:\\n<b>/setplan Ravshanov Oxunjon | Фото ТМЦ | 120</b>",', '            "Пример:\\n<b>/setplan Ravshanov Oxunjon | Фото ТМЦ | 120</b>",'),
    ('        await message.answer("❌ Employee нотўғри (рўйхатдагина бўлсин).")', '        await message.answer("❌ Неверный сотрудник (только из списка).")'),
    ('        await message.answer("❌ Category нотўғри (рўйхатдагина бўлсин).")', '        await message.answer("❌ Неверная категория (только из списка).")'),
    ('        await message.answer("❌ План фақат сон бўлсин.")', '        await message.answer("❌ План должен быть числом.")'),
    (
        '''            f"Faqat admin.\\nSizning ID: <code>{message.from_user.id}</code>\\n"
            "Railway da ADMIN_IDS ga qo'shing.",''',
        '''            f"Только для администратора.\\nВаш ID: <code>{message.from_user.id}</code>\\n"
            "Добавьте его в ADMIN_IDS на Railway.",''',
    ),
    ('            f"Faqat admin.\\nSizning ID: <code>{message.from_user.id}</code>",', '            f"Только для администратора.\\nВаш ID: <code>{message.from_user.id}</code>",'),
    (
        '''            "📈 Analytics URL yo'q.\\n"
            "Railway: <code>RAILWAY_PUBLIC_DOMAIN</code> yoki <code>YORDAMCHI_HUB_URL</code>\\n"
            "va <code>YORDAMCHI_HUB_SECRET</code> sozlang.",''',
        '''            "📈 Нет URL аналитики.\\n"
            "Railway: задайте <code>RAILWAY_PUBLIC_DOMAIN</code> или <code>YORDAMCHI_HUB_URL</code>\\n"
            "и <code>YORDAMCHI_HUB_SECRET</code>.",''',
    ),
    (
        '''        "📈 <b>Kaizen tahlil paneli</b>\\n\\n"
        "Brauzerda oching (faqat siz — maxfiy havola):\\n"
        f"<a href=\\"{html.escape(url)}\\">{html.escape(url)}</a>\\n\\n"
        "• Смена матрицаси — ҳар бир ходим × рол\\n"
        "• 4 та диаграмма (тренд, рейтинг, Pareto, роллар)\\n"
        "• Kaizen: PDCA · Muda · рол қамрови · A/B/C harakatlar\\n"
        "• Период рейтинг · ходим бўйича coaching",''',
        '''        "📈 <b>Панель анализа Kaizen</b>\\n\\n"
        "Откройте в браузере (только вы — секретная ссылка):\\n"
        f"<a href=\\"{html.escape(url)}\\">{html.escape(url)}</a>\\n\\n"
        "• Матрица смены — каждый сотрудник × роль\\n"
        "• 4 диаграммы (тренд, рейтинг, Pareto, роли)\\n"
        "• Kaizen: PDCA · Muda · охват ролей · действия A/B/C\\n"
        "• Рейтинг за период · коучинг по сотрудникам",''',
    ),
    (
        '''            "📊 Jonli panel URL yo'q.\\n"
            "Railway: <code>RAILWAY_PUBLIC_DOMAIN</code> yoki <code>YORDAMCHI_HUB_URL</code>",''',
        '''            "📊 Нет URL живой панели.\\n"
            "Railway: <code>RAILWAY_PUBLIC_DOMAIN</code> или <code>YORDAMCHI_HUB_URL</code>",''',
    ),
    (
        '''        "📊 <b>Ombor jonli holati</b>\\n\\n"
        "Kim hozir Mesta, Prihod, Invent, Yuk yoki Reysda ishlayapti — "
        "barchasi bir panelda.",''',
        '''        "📊 <b>Склад — живое состояние</b>\\n\\n"
        "Кто сейчас работает в Места хр, Приход, Пересчет, Юк или на рейсе — "
        "всё на одной панели.",''',
    ),
    ('        btn = InlineKeyboardButton(text="📊 Jonli holat", url=url)', '        btn = InlineKeyboardButton(text="📊 Живое состояние", url=url)'),
    ('        btn = InlineKeyboardButton(text="📊 Jonli holat", web_app=WebAppInfo(url=url))', '        btn = InlineKeyboardButton(text="📊 Живое состояние", web_app=WebAppInfo(url=url))'),
    ('        await message.answer("Bu buyruq faqat guruhda ishlatiladi.")', '        await message.answer("Эта команда только для группы.")'),
    ('        await message.answer("Jonli panel URL yo\'q — RAILWAY_PUBLIC_DOMAIN tekshiring.")', '        await message.answer("Нет URL живой панели — проверьте RAILWAY_PUBLIC_DOMAIN.")'),
    (
        '''        "📊 <b>Ombor jonli holati</b>\\n\\n"
        "Kim hozir ishlayapti — Mesta, Prihod, Invent, Yuk, Reys.\\n"
        "Tugmani bosing 👇",''',
        '''        "📊 <b>Склад — живое состояние</b>\\n\\n"
        "Кто сейчас работает — Места хр, Приход, Пересчет, Юк, рейс.\\n"
        "Нажмите кнопку 👇",''',
    ),
    ('        await message.answer("✅ Jonli holat xabari pin qilindi.")', '        await message.answer("✅ Сообщение живого состояния закреплено.")'),
    (
        '''            f"Xabar yuborildi. Pin uchun botga admin + «Pin messages» bering.\\n<code>{exc}</code>",''',
        '''            f"Сообщение отправлено. Для закрепления дайте боту права админа и «Pin messages».\\n<code>{exc}</code>",''',
    ),
    (
        '''        "✅ <b>Jonli holat sozlandi</b>\\n\\n"
        "• Guruhda <code>/</code> bosing → <b>/live</b> tanlang\\n"
        "• Yoki <code>/live</code> yozing\\n"
        "• Tepada pin qilingan xabar — scroll qilib oching\\n\\n"
        "<i>Pastdagi menu tugmasi faqat bot bilan shaxsiy chatda ko'rinadi "
        "(Telegram qoidasi).</i>"''',
        '''        "✅ <b>Живое состояние настроено</b>\\n\\n"
        "• В группе нажмите <code>/</code> → выберите <b>/live</b>\\n"
        "• Или напишите <code>/live</code>\\n"
        "• Закреплённое сообщение сверху — откройте прокруткой\\n\\n"
        "<i>Кнопка меню внизу видна только в личке с ботом "
        "(правило Telegram).</i>"''',
    ),
    (
        '''            "📊 <b>Ombor jonli holati</b>\\n\\n"
            "Kim hozir Mesta, Prihod, Invent, Yuk yoki Reysda ishlayapti — "
            "tugmani bosing 👇",''',
        '''            "📊 <b>Склад — живое состояние</b>\\n\\n"
            "Кто сейчас работает в Места хр, Приход, Пересчет, Юк или на рейсе — "
            "нажмите кнопку 👇",''',
    ),
    ('        BotCommand(command="live", description="📊 Jonli holat paneli"),', '        BotCommand(command="live", description="📊 Живая панель"),'),
    ('        BotCommand(command="jonli", description="📊 Jonli holat (o\'zbek)"),', '        BotCommand(command="jonli", description="📊 Живое состояние"),'),
    ('    menu = MenuButtonWebApp(text="📊 Jonli holat", web_app=WebAppInfo(url=url))', '    menu = MenuButtonWebApp(text="📊 Живое состояние", web_app=WebAppInfo(url=url))'),
    ('        await message.answer("Xodim topilmadi (reyting ro‘yxatida emas).")', '        await message.answer("Сотрудник не найден (нет в списке рейтинга).")'),
    ('                lines.append(f"  • {label}: event yo\'q")', '                lines.append(f"  • {label}: нет события")'),
    ('                    f" (oxirgi: {last_day_by_key[key]})"', '                    f" (последнее: {last_day_by_key[key]})"'),
    ('    await message.answer("⏳ JSON zaxira tiklanmoqda…")', '    await message.answer("⏳ Восстанавливаю JSON-резерв…")'),
    ('        lines = ["✅ Zaxira tiklandi (replace)."]', '        lines = ["✅ Резерв восстановлен (replace)."]'),
    ('            lines.append(f"Jami: {counts}")', '            lines.append(f"Итого: {counts}")'),
    ('            f"❌ Tiklash xato: {html.escape(str(e))}",', '            f"❌ Ошибка восстановления: {html.escape(str(e))}",'),
    ('    await message.answer("⏳ Ma\'lumotlar sinxronlanmoqda…")', '    await message.answer("⏳ Синхронизирую данные…")'),
    ('            "✅ <b>Ma\'lumot sinxronlandi</b>",', '            "✅ <b>Данные синхронизированы</b>",'),
    ('            f"Hisobotlar: {before[\'reports\']} → {after[\'reports\']}",', '            f"Отчёты: {before[\'reports\']} → {after[\'reports\']}",'),
    ('            f"Faol kunlar: {after[\'active_days\']}",', '            f"Активные дни: {after[\'active_days\']}",'),
    ('            lines.append("ℹ️ DB yetarli — merge o\'tkazib yuborildi")', '            lines.append("ℹ️ БД достаточна — слияние пропущено")'),
    ('            lines.append("♻️ Mavjud yozuvlar saqlanib, yetishmayotganlari qo\'shildi")', '            lines.append("♻️ Существующие записи сохранены, недостающие добавлены")'),
    ('    await message.answer("⏳ Hub qayta birlashtirilmoqda…")', '    await message.answer("⏳ Пересобираю hub…")'),
    (
        '''                f"✅ Hub: tuzatish kerak bo'lgan yozuv topilmadi.\\n"
                f"📋 Reports qayta yozildi: {days_n} kun · {sync_n} xodim-kun.",''',
        '''                f"✅ Hub: записей для исправления нет.\\n"
                f"📋 Reports перезаписаны: {days_n} дн. · {sync_n} сотрудник-дней.",''',
    ),
    ('        lines = [f"✅ Hub tuzatildi: {len(fixes)} ta guruh"]', '        lines = [f"✅ Hub исправлен: групп {len(fixes)}"]'),
    ('            lines.append(f"… +{len(fixes) - 8} ta")', '            lines.append(f"… +{len(fixes) - 8}")'),
    ('        lines.append(f"📋 Reports: {days_n} kun · {sync_n} xodim-kun yangilandi")', '        lines.append(f"📋 Reports: {days_n} дн. · {sync_n} сотрудник-дней обновлено")'),
    ('            f"❌ repairhub xato: {html.escape(str(e))}",', '            f"❌ Ошибка repairhub: {html.escape(str(e))}",'),
    ('    await message.answer("⏳ Zaxira tayyorlanmoqda…")', '    await message.answer("⏳ Готовлю резерв…")'),
    ('            "✅ Zaxira tayyor",', '            "✅ Резерв готов",'),
    ('            "Jadval yozuvlari:",', '            "Записи таблиц:",'),
    ('        lines.append("Deploydan oldin shu fayllarni saqlang.")', '        lines.append("Сохраните эти файлы до деплоя.")'),
    ('        lines.append("Tiklash: backup JSON faylini shu chatga yuboring yoki /repairhub")', '        lines.append("Восстановление: отправьте backup JSON в этот чат или /repairhub")'),
    ('            f"❌ Zaxira xato: {html.escape(str(e))}",', '            f"❌ Ошибка резерва: {html.escape(str(e))}",'),
    ('        f"HUB BUGUN · {day}",', '        f"HUB СЕГОДНЯ · {day}",'),
    ('        f"Jami yozuv: {len(events)} (oxirgi 60)",', '        f"Всего записей: {len(events)} (последние 60)",'),
    ('        lines.append("Event yo\'q — ish botlarda YORDAMCHI_HUB_URL+SECRET tekshiring.")', '        lines.append("Нет событий — проверьте YORDAMCHI_HUB_URL+SECRET в рабочих ботах.")'),
    ('    lines.append("Xodim → tg_id (reyting):")', '    lines.append("Сотрудник → tg_id (рейтинг):")'),
    (
        '''            f"✅ Barcha kunlar: {days_n} kun · {sync_n} xodim-kun — "
            f"Места хр / Пересчет / Приход / Маркеровка reports ga yozildi.",''',
        '''            f"✅ Все дни: {days_n} дн. · {sync_n} сотрудник-дней — "
            f"Места хр / Пересчет / Приход / Маркеровка записаны в reports.",''',
    ),
    (
        '''        f"✅ {day}: {n} ta xodim — Места хр / Пересчет / Приход / Маркеровка reports ga yozildi.",''',
        '''        f"✅ {day}: {n} сотр. — Места хр / Пересчет / Приход / Маркеровка записаны в reports.",''',
    ),
    ('            f"✅ Period reyting yuborildi: {period} · {day_iso}",', '            f"✅ Рейтинг за период отправлен: {period} · {day_iso}",'),
    (
        '''        "🔗 <b>Avtomatik ulanish</b> (forward shart emas)",
        "",
        "<b>1) Ish botlari o'zi yuboradi</b> (yakunlanganda):",
        "Har bir bot Railway da:",''',
        '''        "🔗 <b>Автоматическая связь</b> (forward не обязателен)",
        "",
        "<b>1) Рабочие боты сами отправляют</b> (после завершения):",
        "У каждого бота на Railway:",''',
    ),
    ('    lines.append("<code>YORDAMCHI_HUB_SECRET=…</code> (yordamchi bilan bir xil)")', '    lines.append("<code>YORDAMCHI_HUB_SECRET=…</code> (тот же, что у помощника)")'),
    (
        '''            "<b>2) Yordamchi bot</b>:",
            "<code>YORDAMCHI_HUB_SECRET=…</code>",
            "<code>DB_PATH=/data/data.db</code> + Volume /data",
            "",
            "<b>3) Zaxira (Telegram)</b> — Web/HTTP ishlamasa:",
            "Yashirin guruh → <code>YORDAMCHI_INGEST_CHAT_ID</code>",
            "Ish botlarda: <code>YORDAMCHI_BOT_TOKEN</code> + shu guruh ID",
            f"Hozir ingest guruh: <code>{ingest or 'sozlanmagan'}</code>",
            "",
            "Guruhga guruhdan kartalarni <b>forward</b> qilsangiz ham bot o'zi ajratadi.",
            "",
            "Tekshirish: 📊 Tizim holati · /hubtoday",
            "Jonli panel: /live (guruhda Web App)",
            "Bot sessiya: event_type=session_start|session_end + metadata",
            "Qo'lda: /forward (faqat zaxira)",''',
        '''            "<b>2) Бот-помощник</b>:",
            "<code>YORDAMCHI_HUB_SECRET=…</code>",
            "<code>DB_PATH=/data/data.db</code> + Volume /data",
            "",
            "<b>3) Резерв (Telegram)</b> — если Web/HTTP не работает:",
            "Скрытая группа → <code>YORDAMCHI_INGEST_CHAT_ID</code>",
            "В рабочих ботах: <code>YORDAMCHI_BOT_TOKEN</code> + ID этой группы",
            f"Сейчас ingest-группа: <code>{ingest or 'не задана'}</code>",
            "",
            "Если переслать карточки из группы <b>forward</b>, бот тоже разберёт их.",
            "",
            "Проверка: 📊 Состояние системы · /hubtoday",
            "Живая панель: /live (Web App в группе)",
            "Сессия бота: event_type=session_start|session_end + metadata",
            "Вручную: /forward (только резерв)",''',
    ),
]
for old, new in bot_ui:
    if old not in bot:
        print(f"MISS bot.py ui: {old[:100]!r}")
    else:
        bot = bot.replace(old, new)

(ROOT / "bot.py").write_text(bot, encoding="utf-8")
print("WROTE bot.py")
