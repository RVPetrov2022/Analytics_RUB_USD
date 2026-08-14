"""
Скрипт для анализа и краткосрочного прогнозирования курса USD/RUB.

Использует кинематическую модель физики (расчет скорости и ускорения цены)
для прогноза стоимости доллара на 1 шаг (день) вперед. 
Первые две строки прогноза остаются пустыми из-за сдвига данных для расчета.

Основные функции:
1. Автоматический экспорт актуальных данных в XLSX с сервера ЦБ РФ.
2. Расчет скорости, ускорения и прогнозируемой цены на основе динамики прошлых дней.
3. Сохранение структурированных результатов в файл 'usd_prediction.xlsx'.
4. Построение интерактивного графика со сдвоенной осью Y для наглядного 
   совмещения ценовых показателей (рубли) и микро-изменений тренда.
"""
###############################################################
#   14/08/26
#  Petrov Roman proftpd@mail.ru
###############################################################
import io
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
import pandas as pd
import requests

# 1. Автоматически вычисляем временное окно в 361 день от сегодняшней даты
date_to = datetime(2026, 8, 14)  # Конечная дата
date_from = date_to - timedelta(days=361)

str_to = date_to.strftime("%d.%m.%Y")
str_from = date_from.strftime("%d.%m.%Y")

# Базовый URL по вашей ссылке
url = "https://www.cbr.ru/currency_base/dynamics/"

params = {
    "UniDbQuery.Posted": "True",
    "UniDbQuery.so": "1",
    "UniDbQuery.mode": "1",
    "UniDbQuery.VAL_NM_RQ": "R01235",  # Код Доллара США
    "UniDbQuery.From": str_from,
    "UniDbQuery.To": str_to,
    "UniDbQuery.Export": "XLSX",  # Запрос на экспорт
}

print(
    f"Скачивание данных с ЦБ РФ за 361 день (с {str_from} по {str_to})..."
)
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}

response = requests.get(url, params=params, headers=headers)

if response.status_code != 200:
    raise Exception(
        f"Не удалось загрузить данные. Ошибка сервера ЦБ: {response.status_code}"
    )

# 2. ИСПРАВЛЕНИЕ ОШИБКИ: Читаем поток как HTML-таблицу, так как ЦБ маскирует HTML под XLSX
# read_html возвращает список таблиц, берем самую первую [0]
try:
    html_data = io.BytesIO(response.content)
    tables = pd.read_html(html_data, skiprows=2)  # Пропускаем декоративные строки
    df_raw = tables[0]
except Exception as e:
    raise Exception(
        f"Не удалось распарсить таблицу. Ошибка: {e}. Возможно, ЦБ заблокировал запрос."
    )

# Очищаем структуру и переименовываем столбцы
df_raw.columns = ["Дата", "Единиц", "Курс доллара"]
df = df_raw[["Дата", "Курс доллара"]].copy()

# Приведение типов данных к системным
df["Дата"] = pd.to_datetime(df["Дата"], format="%d.%m.%Y")
# Если в числах есть запятые, заменяем их на точки для расчетов Python
if df["Курс доллара"].dtype == "object":
    df["Курс доллара"] = (
        df["Курс доллара"].str.replace(",", ".").str.replace(" ", "")
    )
df["Курс доллара"] = pd.to_numeric(df["Курс доллара"])

# Сортируем строго от старых дат к новым для корректного расчета физики движения
df = df.sort_values("Дата").reset_index(drop=True)

# 3. Математический расчет кинематики рынка
# Скорость (v)
df["Скорость"] = df["Курс доллара"].diff()

# Ускорение (a)
df["Ускорение"] = df["Скорость"].diff()

# Прогноз со сдвигом на 1 шаг вперед (на 3-й день)
df["Прогнозируемая цена"] = (
    df["Курс доллара"] + df["Скорость"] + (df["Ускорение"] / 2)
).shift(1)

# 4. Сохранение итогового датафрейма в файл Excel (теперь это будет НАСТОЯЩИЙ Excel файл)
output_filename = "usd_prediction.xlsx"
df.to_excel(output_filename, index=False)
print(f"\n[Успех] Таблица полностью записана в файл: {output_filename}")
print(f"Всего обработано торговых дней: {len(df)}")

# 5. Инициализация графика и создание первой оси Y (для цен)
fig, ax1 = plt.subplots(figsize=(14, 7))

color_real = "#1f77b4"  # Синий
color_pred = "#ff7f0e"  # Оранжевый

ax1.set_xlabel("Дата наблюдения")
ax1.set_ylabel("Цена доллара (руб.)", color=color_real)

# Строим линии реальной цены и прогноза на первой оси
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

ax1.tick_params(axis='y', labelcolor=color_real)
ax1.grid(True, linestyle=":", alpha=0.6)

# 6. Создание второй оси Y (правой) для отображения Скорости и Ускорения
ax2 = ax1.twinx()

color_v = "#2ca02c"  # Зеленый
color_a = "#d62728"  # Красный

ax2.set_ylabel("Метрики изменения (Скорость / Ускорение)", color=color_v)

# Строим линии скорости и ускорения на правой оси (автоматический масштаб)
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

ax2.tick_params(axis='y', labelcolor=color_v)

# 7. Объединение легенд от обеих осей в одно общее окно
all_lines = line_real + line_pred + line_v + line_a
all_labels = [line.get_label() for line in all_lines]
ax1.legend(all_lines, all_labels, loc="upper left")

plt.title(
    "Анализ курса USD/RUB за 361 день: Сравнение факта, прогноза и динамики изменений",
    fontsize=13,
    pad=15,
)
fig.tight_layout()

# 8. Финальный вывод графика на экран
print(
    "Отображение графика. Закройте окно графика для завершения работы скрипта."
)
plt.show()

