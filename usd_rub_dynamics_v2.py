"""
Скрипт для инкрементального анализа и краткосрочного прогнозирования курса USD/RUB.

Алгоритм работы:
1. Проверяет наличие локального файла базы данных 'usd_prediction.xlsx'.
2. Если файл существует, считывает последнюю сохраненную дату и запрашивает у ЦБ РФ
   данные только за недостающий период (от этой даты до текущего дня).
3. Если файла нет, автоматически выгружает базовую историю за 361 день.
4. Парсит HTML-таблицу (которую ЦБ отдает под видом XLSX), очищает и сортирует данные.
5. Объединяет историю с новыми данными без дублирования.

Математическая модель (Кинематика):
В основе лежит экстраполяция данных на основе формул равноускоренного движения из физики.
Прогноз строится со сдвигом на 1 шаг (день) вперед:
- Скорость (v)     = Цена(t) - Цена(t-1)
- Ускорение (a)   = Скорость(t) - Скорость(t-1)
- Прогноз (t+1)   = Цена(t) + Скорость(t) + Ускорение(t) / 2

Особенности вывода:
- Результаты дописываются и сохраняются обратно в файл 'usd_prediction.xlsx'.
- Визуализирует историю на интерактивном графике со сдвоенной осью Y для 
  одновременного отображения курса валюты и микро-колебаний скорости/ускорения.
"""
############################################################################################

import io
import os
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
import pandas as pd
import requests

# Имя нашего файла с базой данных
output_filename = "usd_prediction.xlsx"
url = "https://cbr.ru"

# 1. Определяем конечную дату (сегодня)
date_to = datetime(2026, 8, 14)
str_to = date_to.strftime("%d.%m.%Y")

# Переменная для хранения уже существующих исторических данных
df_old = pd.DataFrame()
last_saved_date = None

# Проверяем, существует ли файл. Если да — находим последнюю дату
if os.path.exists(output_filename):
    print(f"Обнаружен существующий файл '{output_filename}'. Считываем историю...")
    try:
        df_old = pd.read_excel(output_filename)
        df_old["Дата"] = pd.to_datetime(df_old["Дата"])
        if not df_old.empty:
            last_saved_date = df_old["Дата"].max()
            print(
                f"-> Последняя запись в локальном файле от: {last_saved_date.strftime('%d.%m.%Y')}"
            )
    except Exception as e:
        print(
            f"Не удалось прочитать существующий файл ({e}). Будет создана новая база."
        )
        df_old = pd.DataFrame()

# 2. Формируем дату начала запроса к ЦБ
if last_saved_date is not None:
    # Запрашиваем данные начиная со следующего дня после последней записи
    date_from = last_saved_date + timedelta(days=1)
    if date_from > date_to:
        print(
            " Данные в файле уже обновлены до актуального состояния. Скачивание не требуется."
        )
        # Нам всё равно нужно построить график, поэтому просто используем старый DF
        df = df_old.sort_values("Дата").reset_index(drop=True)
        # Пропускаем сетевой запрос, переходя сразу к графику (код обработки ниже проверит, пуст ли запрос)
        new_data_available = False
    else:
        str_from = date_from.strftime("%d.%m.%Y")
        print(f"Запрос новых данных у ЦБ РФ за период с {str_from} по {str_to}...")
        new_data_available = True
else:
    # Если файла нет, скачиваем базовую историю за 361 день
    date_from = date_to - timedelta(days=361)
    str_from = date_from.strftime("%d.%m.%Y")
    print(
        f"Файл не найден. Скачивание базовой истории за 361 день (с {str_from} по {str_to})..."
    )
    new_data_available = True

# 3. Скачивание порции данных (если они требуются)
if new_data_available:
    params = {
        "UniDbQuery.Posted": "True",
        "UniDbQuery.so": "1",
        "UniDbQuery.mode": "1",
        "UniDbQuery.VAL_NM_RQ": "R01235",
        "UniDbQuery.From": str_from,
        "UniDbQuery.To": str_to,
        "UniDbQuery.Export": "XLSX",
    }
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }

    response = requests.get(url, params=params, headers=headers)

    if response.status_code != 200:
        raise Exception(
            f"Не удалось загрузить данные. Ошибка ЦБ: {response.status_code}"
        )

    # Парсим ответ как HTML-таблицу из-за маскировки ЦБ
    try:
        tables = pd.read_html(io.BytesIO(response.content), skiprows=2)
        df_new = tables
        df_new.columns = ["Дата", "Единиц", "Курс доллара"]
        df_new = df_new[["Дата", "Курс доллара"]].copy()
        df_new["Дата"] = pd.to_datetime(df_new["Дата"], format="%d.%m.%Y")
        if df_new["Курс доллара"].dtype == "object":
            df_new["Курс dollars"] = (
                df_new["Курс доллара"]
                .str.replace(",", ".")
                .str.replace(" ", "")
            )
        df_new["Курс доллара"] = pd.to_numeric(df_new["Курс доллара"])
    except Exception:
        # Если таблица пустая (например, выходные дни и новых курсов нет), создаем пустой DF
        df_new = pd.DataFrame()

    # 4. Объединяем старую историю и новые строки
    if not df_new.empty:
        print(f"-> Найдено {len(df_new)} новых торговых дней. Дописываем...")
        df = pd.concat([df_old, df_new], ignore_index=True)
    else:
        print("-> Новых курсов валют на сервере ЦБ пока не появилось.")
        df = df_old
# 5. Очистка от возможных дубликатов и сквозной пересчет формул
# Сортируем строго по дате, чтобы физика движения считалась корректно
df = df.drop_duplicates(subset=["Дата"]).sort_values("Дата").reset_index(drop=True)

# Пересчитываем показатели заново для всего датасета (чтобы учесть новые дни)
df["Скорость"] = df["Курс доллара"].diff()
df["Ускорение"] = df["Скорость"].diff()

# Прогноз со сдвигом на 1 шаг вперед (на 3-й день)
df["Прогнозируемая цена"] = (
    df["Курс доллара"] + df["Скорость"] + (df["Ускорение"] / 2)
).shift(1)

# 6. Перезапись обновленного файла Excel
df.to_excel(output_filename, index=False)
print(f"[Успех] Файл '{output_filename}' обновлен. Всего строк в базе: {len(df)}")

# 7. Инициализация графика с двумя масштабами (осями Y)
fig, ax1 = plt.subplots(figsize=(14, 7))

color_real = "#1f77b4"  # Синий
color_pred = "#ff7f0e"  # Оранжевый

ax1.set_xlabel("Дата наблюдения")
ax1.set_ylabel("Цена доллара (руб.)", color=color_real)

# Строим линии реальной цены и прогноза на левой оси Y
line_real = ax1.plot(
    df["Дата"],
    df["Курс доллара"],
    label="Реальный курс",
    color=color_real,
    linewidth=1.5,
)
line_pred = ax1.plot(
    df["Дата"],
    df["Прогнозируемая цена"],
    label="Прогноз (Кинематика)",
    color=color_pred,
    linestyle="--",
    linewidth=1.5,
)

ax1.tick_params(axis="y", labelcolor=color_real)
ax1.grid(True, linestyle=":", alpha=0.6)

# 8. Создание правой оси Y для Скорости и Ускорения
ax2 = ax1.twinx()

color_v = "#2ca02c"  # Зеленый
color_a = "#d62728"  # Красный

ax2.set_ylabel("Метрики изменения (Скорость / Ускорение)", color=color_v)

# Строим линии скорости и ускорения на правой оси Y
line_v = ax2.plot(
    df["Дата"],
    df["Скорость"],
    label="Скорость (v)",
    color=color_v,
    linestyle=":",
    alpha=0.5,
)
line_a = ax2.plot(
    df["Дата"],
    df["Ускорение"],
    label="Ускорение (a)",
    color=color_a,
    linestyle="-.",
    alpha=0.4,
)

ax2.tick_params(axis="y", labelcolor=color_v)

# 9. Объединение легенд от обеих осей в одно окно
all_lines = line_real + line_pred + line_v + line_a
all_labels = [line.get_label() for line in all_lines]
ax1.legend(all_lines, all_labels, loc="upper left")

plt.title(
    "Анализ курса USD/RUB: Сравнение факта, инкрементального прогноза и динамики изменений",
    fontsize=13,
    pad=15,
)
fig.tight_layout()

# 10. Финальный вывод обновленного графика на экран
print("Отображение актуального графика. Закройте окно для завершения работы.")
plt.show()
