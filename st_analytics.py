import streamlit as st
import pandas as pd
import sqlite3
import plotly.express as px
from datetime import datetime, timedelta

st.set_page_config(page_title="Аналитика веб-сервиса", layout="wide")
st.title("Аналитика работы веб-сервиса")

DB_PATH = "log.db"

@st.cache_data
def load_data_from_db(start_date, end_date):
    """Загрузка данных из БД за выбранный период"""
    conn = sqlite3.connect(DB_PATH)
    
    # Форматирование даты для SQL-запроса
    start_str = start_date.strftime("%Y-%m-%d 00:00:00")
    end_str = end_date.strftime("%Y-%m-%d 23:59:59")
    
    query = """
        SELECT event_type, timestamp, duration_ms 
        FROM logs 
        WHERE timestamp >= ? AND timestamp <= ?
        ORDER BY timestamp ASC
    """
    
    df = pd.read_sql_query(query, conn, params=(start_str, end_str))
    conn.close()
    
    if not df.empty:
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        df['base_op_type'] = df['event_type'].str.split(':').str[0]

        df['hour'] = df['timestamp'].dt.hour
        df['day_num'] = df['timestamp'].dt.dayofweek
        
    return df

@st.cache_data
def get_base_operation_types():
    """Извлечение уникальных базовых типов операций из БД."""
    conn = sqlite3.connect(DB_PATH)
    unique_types = pd.read_sql_query(
        "SELECT DISTINCT event_type FROM logs ORDER BY event_type", 
        conn
    )['event_type'].tolist()
    conn.close()
    
    base_types = sorted(list(set([t.split(':')[0] for t in unique_types])))
    return base_types


# Боковая панель с параметрами
st.sidebar.header("Параметры анализа")

# Интервал анализа в днях
default_end = datetime.now().date()
default_start = default_end - timedelta(days=14)

start_date = st.sidebar.date_input("Начальная дата", value=default_start, format="DD.MM.YYYY")
end_date = st.sidebar.date_input("Конечная дата", value=default_end, format="DD.MM.YYYY")

# Проверка на минимальный интервал в 1 день
if start_date >= end_date:
    st.sidebar.error("Ошибка: Конечная дата должна быть позже начальной минимум на 1 день.")
    st.stop()

# Интервал разбиения гистограммы в часах
interval_hours = st.sidebar.selectbox(
    "Интервал группировки гистограммы (часы)", 
    options=[1, 2, 3, 4, 6, 8, 12, 24],
    index=3
)

# Тип операции
base_types = get_base_operation_types()

op_type_filter = st.sidebar.multiselect(
    "Тип операции", 
    options=base_types,
    default=[]
)

# Загрузка и фильтрация данных
df = load_data_from_db(start_date, end_date)

if df.empty:
    st.warning(f"Нет данных за период с {start_date} по {end_date}.")
    st.stop()

# Применение фильтра по типу операции (если выбран хотя бы один)
if op_type_filter:
    df_filtered = df[df['base_op_type'].isin(op_type_filter)].copy()
else:
    df_filtered = df.copy()

# Обработка пустых результатов
if df_filtered.empty:
    st.warning(f"Нет данных за период с {start_date} по {end_date}" + 
               (f" для типа операции '{op_type_filter}'." if op_type_filter else "."))
    st.stop()

st.success(f"Загружено {len(df_filtered)} записей. Ниже представлены результаты аналитики.")
st.markdown("---")

st.subheader("Данные из БД")
st.dataframe(df_filtered[['timestamp', 'event_type', 'base_op_type', 'duration_ms']], use_container_width=True)
st.markdown("---")



st.subheader("Количество вызовов по типам операций")
fig4 = px.histogram(df_filtered, x='base_op_type', 
                    title="Распределение количества вызовов по типам операций",
                    labels={'base_op_type': 'Тип операции', 'count': 'Количество вызовов'},
                    color='base_op_type')
fig4.update_traces(
    hovertemplate="<b>%{x}</b><br>" +
                  "Количество вызовов: %{y}<br>" +
                  "<extra></extra>"
)
fig4.update_layout(xaxis_title="Тип операции", yaxis_title="Количество вызовов", showlegend=False)
st.plotly_chart(fig4, use_container_width=True)

st.markdown("---")



st.subheader(f"Количество вызовов по времени суток (группировка: {interval_hours} ч.)")
nbins = 24 // interval_hours
fig5 = px.histogram(df_filtered, x='hour', range_x=(0, 24), nbins=nbins,
                    title=f"Активность сервиса по часам суток (шаг {interval_hours} ч.)",
                    labels={'hour': 'Время', 'count': 'Количество вызовов'},
                    color='base_op_type' if not op_type_filter else None)
if not op_type_filter:
    fig5.update_traces(
        hovertemplate="Время суток: %{x}:00-%{x}:" + f"{interval_hours-1:02d}<br>" +
                      "Тип операции: %{fullData.name}<br>" +
                      "Количество вызовов: %{y}<br>" +
                      "<extra></extra>"
    )
else:
    fig5.update_traces(
        hovertemplate="Время суток: %{x}:00<br>" +
                      "Количество вызовов: %{y}<br>" +
                      "<extra></extra>"
    )
fig5.update_layout(xaxis_title="Время суток (часы)", yaxis_title="Количество вызовов", showlegend=False)
st.plotly_chart(fig5, use_container_width=True)

st.markdown("---")



st.subheader("Доля количества вызовов по типам операций")
fig6 = px.pie(df_filtered, names='base_op_type', 
              title="Процентное соотношение количества вызовов по типам",
              hole=0.4)
fig6.update_traces(
    textposition='outside',
    textinfo='percent+label',
    textfont=dict(size=14),
    pull=[0.05] * len(fig6.data[0].labels),
    hovertemplate="<b>%{label}</b><br>" +
                  "Количество вызовов: %{value}<br>" +
                  "Доля: %{percent}<br>" +
                  "<extra></extra>"
)
fig6.update_layout(
    showlegend=True,
    margin=dict(t=80, b=80, l=80, r=80)
)
st.plotly_chart(fig6, use_container_width=True)

st.markdown("---")




st.subheader("Доля суммарного времени выполнения по типам операций")
duration_by_type = df_filtered.groupby('base_op_type')['duration_ms'].sum().reset_index()
fig7 = px.pie(duration_by_type, names='base_op_type', values='duration_ms', 
              title="Процентное соотношение суммарного времени выполнения по типам",
              hole=0.4)
fig7.update_traces(
    textposition='outside',
    textinfo='percent+label',
    textfont=dict(size=14),
    pull=[0.05] * len(fig7.data[0].labels),
    hovertemplate="<b>%{label}</b><br>" +
                  "Суммарное время: %{value:,.0f} мс<br>" +
                  "Доля: %{percent}<br>" +
                  "<extra></extra>"
)

fig7.update_layout(
    showlegend=True,
    margin=dict(t=80, b=80, l=80, r=80)
)
st.plotly_chart(fig7, use_container_width=True)

st.markdown("---")




st.subheader("Тепловая карта активности")
fig8 = px.density_heatmap(df_filtered, x='hour', y='day_num',
                          histfunc='count',
                          title="Интенсивность запросов: день недели и час суток",
                          labels={'hour': 'Время (час)', 'day_num': 'День недели'},
                          range_x=(0, 23), nbinsx=24, nbinsy=7,
                          color_continuous_scale='Viridis')

day_names = ['Понедельник', 'Вторник', 'Среда', 'Четверг', 'Пятница', 'Суббота', 'Воскресенье']
fig8.update_yaxes(tickvals=[0, 1, 2, 3, 4, 5, 6], ticktext=day_names)

fig8.update_traces(
    hovertemplate="Час суток: %{x}<br>" +
                  "День недели: %{y}<br>" +
                  "Количество вызовов: %{z}<br>" +
                  "<extra></extra>"
)

fig8.update_layout(xaxis_title="Время (0-23)", yaxis_title="День недели")

st.plotly_chart(fig8, use_container_width=True)