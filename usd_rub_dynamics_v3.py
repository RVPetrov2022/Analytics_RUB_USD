"""
Скрипт для глубокого анализа погрешности кинематического прогнозирования курса USD/RUB.

Алгоритм работы:
1. Загружает сформированную ранее историю изменений из файла 'usd_prediction.xlsx'.
2. Если файл отсутствует, автоматически выгружает и рассчитывает базовый датасет с ЦБ РФ.
3. Переформатирует структуру под новое ТЗ, переименовывая базовый курс в 'Текущий курс'.
4. На основе полученных рядов данных вычисляет процентную погрешность математической модели.

Формула расчета отклонения:
Отклонение (%) = ((Реальный курс - Прогнозируемый курс) / Реальный курс) * 100
- Положительное значение: Модель недооценила рынок (прогноз ниже факта).
- Отрицательное значение: Модель переоценила рынок (прогноз выше факта).

Особенности вывода результатов:
- Экспортирует итоговые расчеты в новый целевой файл 'usd_deviation_analysis.xlsx' 
  со строгим порядком столбцов: [Дата, Текущий курс, Скорость, Ускорение, Прогнозируемый курс, Отклонение (%)].
- Строит двухмасштабный график, где шкала цен (левая ось Y) аппаратно отформатирована 
  для исключения сбоев автоматического масштабирования Matplotlib (значения выводятся в рублях вида XX.XX).
- Накладывает линию отклонения (правая ось Y) на горизонтальный маркер идеального баланса (0%).
"""

import io
import os
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import pandas as pd
import requests

# Имена файлов базы данных
source_filename = "usd_prediction_v3.xlsx"
output_filename = "usd_deviation_analysis_v3.xlsx"

# 1. Загрузка данных (из локального файла или напрямую с ЦБ)
if os.path.exists(source_filename):
    print(f"Загрузка базовых данных из локального файла '{source_filename}'...")
    df = pd.read_excel(source_filename)
    df["Дата"] = pd.to_datetime(df["Дата"])
else:
    print(f"Локальный файл не найден. Скачивание истории с ЦБ РФ...")
    url = "https://www.cbr.ru/currency_base/dynamics/"
    date_to = datetime(2026, 8, 14)
    date_from = date_to - timedelta(days=361)

    params = {
        "UniDbQuery.Posted": "True",
        "UniDbQuery.so": "1",
        "UniDbQuery.mode": "1",
        "UniDbQuery.VAL_NM_RQ": "R01235",
        "UniDbQuery.From": date_from.strftime("%d.%m.%Y"),
        "UniDbQuery.To": date_to.strftime("%d.%m.%Y"),
        "UniDbQuery.Export": "XLSX",
    }
    headers = {"User-Agent": "Mozilla/5.0"}
    response = requests.get(url, params=params, headers=headers)

    tables = pd.read_html(io.BytesIO(response.content), skiprows=2)
    df_raw = tables[0]
    df_raw.columns = ["Дата", "Единиц", "Курс доллара"]
    df = df_raw[["Дата", "Курс доллара"]].copy()
    df["Дата"] = pd.to_datetime(df["Дата"], format="%d.%m.%Y")
    if df["Курс доллара"].dtype == "object":
        df["Курс доллара"] = (
            df["Курс доллара"].str.replace(",", ".").str.replace(" ", "")
        )
    df["Курс доллара"] = pd.to_numeric(df["Курс доллара"])
    df = df.sort_values("Дата").reset_index(drop=True)

    # Базовый расчет кинематики
    df["Скорость"] = df["Курс доллара"].diff()
    df["Ускорение"] = df["Скорость"].diff()
    df["Прогнозируемый курс"] = (
        df["Курс доллара"] + df["Скорость"] + (df["Ускорение"] / 2)
    ).shift(1)

# 2. Переименование колонки для соответствия вашему ТЗ
df = df.rename(columns={"Курс доллара": "Текущий курс"})

# 3. Расчет процентного отклонения по ВАШЕЙ формуле:
# ((Реальный курс - Прогнозируемый) / Реальный курс) * 100
df["Отклонение от реального курса в процентах"] = (
    (df["Текущий курс"] - df["Прогнозируемый курс"]) / df["Текущий курс"]
) * 100

# 4. Сохранение результатов в НОВЫЙ табличный файл
# Меняем порядок столбцов строго по вашему запросу
columns_order = [
    "Дата",
    "Текущий курс",
    "Скорость",
    "Ускорение",
    "Прогнозируемый курс",
    "Отклонение от реального курса в процентах",
]
df_final = df[columns_order].copy()
df_final.to_excel(output_filename, index=False)
print(f"[Успех] Все данные записаны в новый файл: '{output_filename}'")

# Для построения графика убираем первые строки с NaN, чтобы оси не ломались
df_plot = df_final.dropna(subset=["Прогнозируемый курс"]).copy()

# 5. Построение графика с двумя осями Y
fig, ax1 = plt.subplots(figsize=(14, 7))

color_real = "#1f77b4"  # Синий
color_pred = "#ff7f0e"  # Оранжевый

ax1.set_xlabel("Дата наблюдения")
ax1.set_ylabel("Цена доллара (руб.)", color=color_real)

# Линии курсов валют (левая ось Y)
line_real = ax1.plot(
    df_plot["Дата"],
    df_plot["Текущий курс"],
    label="Текущий курс",
    color=color_real,
    linewidth=1.5,
)
line_pred = ax1.plot(
    df_plot["Дата"],
    df_plot["Прогнозируемый курс"],
    label="Прогнозируемый курс",
    color=color_pred,
    linestyle="--",
    linewidth=1.5,
)

# ИСПРАВЛЕНИЕ МАСШТАБА ОСИ: принудительно отключаем научный формат (offset) и добавляем запятые/точки
ax1.yaxis.set_major_formatter(ticker.FormatStrFormatter("%.2f"))
ax1.tick_params(axis="y", labelcolor=color_real)
ax1.grid(True, linestyle=":", alpha=0.5)

# 6. Создание правой оси Y для Процентного Отклонения
ax2 = ax1.twinx()

color_err = "#7f7f7f"  # Серый цвет
ax2.set_ylabel("Отклонение от реального курса (%)", color=color_err)

# Линия отклонения (правая ось Y)
line_err = ax2.plot(
    df_plot["Дата"],
    df_plot["Отклонение от реального курса в процентах"],
    label="Отклонение (%)",
    color=color_err,
    linestyle=":",
    alpha=0.6,
    linewidth=1,
)

# Красная линия идеального баланса (0% ошибки)
line_zero = ax2.axhline(
    0, color="red", linestyle="-.", alpha=0.4, label="Баланс (0% ошибки)"
)

ax2.yaxis.set_major_formatter(ticker.FormatStrFormatter("%.2f%%"))
ax2.tick_params(axis="y", labelcolor=color_err)

# 7. Сборка единой легенды
all_lines = line_real + line_pred + line_err + [line_zero]
all_labels = [line.get_label() for line in all_lines]
ax1.legend(all_lines, all_labels, loc="upper left")

plt.title(
    "Анализ точности кинематической модели и процентного отклонения",
    fontsize=13,
    pad=15,
)
fig.tight_layout()

print("Отображение обновленного графика с корректными осями...")
plt.show()
