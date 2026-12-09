# Базовый образ с Python 3.11 (официальный образ с Docker Hub)
FROM python:3.11-slim

# Устанавливаем рабочую директорию внутри контейнера
WORKDIR /app

# Копируем файл зависимостей в контейнер
COPY requirements.txt .

# Устанавливаем Python-библиотеки из requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Копируем весь код приложения в контейнер
COPY . .

# Указываем порт, который будет слушать контейнер
EXPOSE 8000

# Команда запуска приложения при старте контейнера
CMD ["uvicorn", "metrics_api:app", "--host", "0.0.0.0", "--port", "8000"]