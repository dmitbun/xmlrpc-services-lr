from xmlrpc.server import SimpleXMLRPCServer
from xmlrpc.server import SimpleXMLRPCRequestHandler
import xmlrpc.client
import time
import threading
import socketserver

import requests
PORT = 8028
class RequestHandler(SimpleXMLRPCRequestHandler):
    rpc_paths = ('/RPC2',)

class ThreadedXMLRPCServer(socketserver.ThreadingMixIn, SimpleXMLRPCServer):
    """Позволяет серверу обрабатывать запросы в отдельных потоках."""
    daemon_threads = True

proxy_server = ThreadedXMLRPCServer(("0.0.0.0", PORT),
                                    requestHandler=RequestHandler,
                                    logRequests=True)
MAIN_SERVER_URL = "http://main_server:8008/RPC2"
STATS_SERVER_URL = "http://stats2_server:8038/RPC2"

thread_local = threading.local()

def get_main_server():
    """Возвращает потоко-локальное подключение к основному серверу."""
    if not hasattr(thread_local, 'main_server'):
        thread_local.main_server = xmlrpc.client.ServerProxy(MAIN_SERVER_URL)
    return thread_local.main_server

def get_stats_server():
    """Возвращает потоко-локальное подключение к серверу статистики 2."""
    if not hasattr(thread_local, 'stats_server'):
        thread_local.stats_server = xmlrpc.client.ServerProxy(STATS_SERVER_URL)
    return thread_local.stats_server
METRICS_API_URL = "http://metrics_api:8000/record"
#### RATE LIMITING
#**RATE LIMITING** - ограничивает количество запросов до N запросов в T секунд (например, 5 запросов в 5 секунд).  Если лимит исчерпан, то в лог должно приходить время события, тип события *too_many_requests*. По истечении ограничения по времени исходный запрос должен обработаться обычным образом с регистрацией событий
RATE_LIMIT_N = 5      # Максимум N запросов
RATE_LIMIT_T = 5      # В течение T секунд
# Список временных меток последних запросов
request_timestamps = []
# Блокировка для безопасной работы в многопоточной среде
timestamps_lock = threading.Lock()
def apply_rate_limit():
    """
    Применение механизма Rate Limiting.
    
    Если лимит исчерпан — ждёт, пока освободится место.
    Возвращает время ожидания в миллисекундах (0, если ожидания не было).
    """
    global request_timestamps
    
    with timestamps_lock:
        now = time.time()
        
        # Удаление метки старше T секунд
        request_timestamps = [t for t in request_timestamps if now - t < RATE_LIMIT_T]

        wait_time_ms = 0.0
        
        # Если лимит исчерпан — ожидание
        if len(request_timestamps) >= RATE_LIMIT_N:
            was_delayed = True
            # Поиск самой старой метки и ожидание, пока она устареет
            oldest = min(request_timestamps)
            wait_time = RATE_LIMIT_T - (now - oldest)
            
            if wait_time > 0:
                wait_time_ms = wait_time * 1000
                print(f"[Rate Limit] Лимит исчерпан. Ожидание {wait_time:.2f} сек...")
                time.sleep(wait_time)
            
            # После ожидания снова очистка старых меткок
            now = time.time()
            request_timestamps = [t for t in request_timestamps if now - t < RATE_LIMIT_T]
        
        # Добавление текущей метки
        request_timestamps.append(time.time())
    
    return wait_time_ms
def log_to_stats(event_type, duration_ms):
    """
    Отправка события на сервер статистики 2.
    Используется потоко-локальное подключение. Если сервер недоступен — выводится лог в консоль и продолжается работа.
    """
    try:
        stats_srv = get_stats_server()
        stats_srv.add_log(event_type, duration_ms)
    except Exception as e:
        print(f"[WARNING] Stats2 server unavailable: {e}")
def send_to_metrics_api(method, duration_ms):
    """
    Отправка метрии в FastAPI-сервис для Prometheus.
    Если сервис недоступен — выводится лог в консоль и продолжается работа.
    """
    try:
        requests.post(
            METRICS_API_URL,
            params={'method': method, 'duration_ms': duration_ms},
            timeout=1
        )
    except Exception as e:
        print(f"[WARNING] Metrics API unavailable: {e}")
def create_proxy_function(func_name):
    """
    Создание функции-обёртки для проксирования вызова на основной сервер и в FastAPI-сервис для Prometheus.
    """
    def proxy_func(*args, **kwargs):

        print(f"[DEBUG] Получен запрос на проксирование: {func_name}")
        
        # Rate Limiting
        wait_time_ms = apply_rate_limit()

        if wait_time_ms > 0:
            log_to_stats('too_many_requests', wait_time_ms)
            send_to_metrics_api('too_many_requests', wait_time_ms)
        
        # Время начала выполнения запроса
        start_time = time.time()
        
        try:
            # Получаем потоко-локальное подключение
            main_srv = get_main_server()
            
            # Вызов функции на основном сервере
            func = getattr(main_srv, func_name)
            result = func(*args, **kwargs)
            
            # Вычисление длительности
            duration_ms = (time.time() - start_time) * 1000
            
            # Логирование успешного выполнения
            log_to_stats(func_name, duration_ms)
            send_to_metrics_api(func_name, duration_ms)
            
            return result
            
        except Exception as e:
            print(f"[ОШИБКА В ПРОКСИ] Не удалось выполнить {func_name}: {e}")
            import traceback
            traceback.print_exc()

            # Вычисление длительности даже при ошибке
            duration_ms = (time.time() - start_time) * 1000
            
            # Логирование ошибки
            log_to_stats(f"{func_name}:error", duration_ms)
            send_to_metrics_api(f"{func_name}:error", duration_ms)
            
            # Исключение клиенту
            raise
    
    # Имя функции для регистрации в XML-RPC
    proxy_func.__name__ = func_name
    return proxy_func
#Регистация функций на сервере статистики
PROXY_FUNCTIONS = [
    'ping',
    'now',
    'type',              
    'sum',               
    'pow',              
    'black_list_check',
    'color_inversion',
    'binarization',
    'vertical_flip',
    'binarization_cloud',
]
for func_name in PROXY_FUNCTIONS:
    proxy_func = create_proxy_function(func_name)
    proxy_server.register_function(proxy_func, func_name)
    print(f"Зарегистрирована функция: {func_name}")
#### Запуск сервера
if __name__ == "__main__":
    print(f"\nListening on port {PORT}...")
    print(f"Прокси-сервер готов к работе")
    print(f"Основной сервер: {MAIN_SERVER_URL}")
    print(f"Сервер статистики 2: {STATS_SERVER_URL}")
    print(f"Rate Limiting: {RATE_LIMIT_N} запросов в {RATE_LIMIT_T} секунд")

    try:
        proxy_server.serve_forever()
    except KeyboardInterrupt:
        print("\nОстановка прокси-сервера...")
        proxy_server.server_close()