from fastapi import FastAPI, Query
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from fastapi.responses import Response
import uvicorn

app = FastAPI(title="Metrics API for Prometheus")

REQUEST_COUNT = Counter(
    'rpc_requests_total',                              
    'Total number of RPC requests',                    
    ['method']                                         
)

REQUEST_DURATION = Histogram(
    'rpc_request_duration_seconds',                    
    'RPC request duration in seconds',                 
    ['method'],                                       
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25,    
             0.5, 1.0, 2.5, 5.0, 10.0, float('inf'))
)

@app.post("/record")
async def record_metric(
    method: str = Query(..., description="Тип операции (ping, sum, ...)"),
    duration_ms: float = Query(..., description="Время выполнения в мс")
):
    """
    Принимает метрики от прокси-сервера.
    Вызывается прокси-сервером после каждого RPC-запроса.
    """

    duration_sec = duration_ms / 1000.0
    
    REQUEST_COUNT.labels(method=method).inc()
    
    REQUEST_DURATION.labels(method=method).observe(duration_sec)
    
    return {"status": "ok", "method": method, "duration_ms": duration_ms}


@app.get("/metrics")
async def metrics():
    """
    Эндпоинт для Prometheus.
    Prometheus сам приходит сюда каждые 15 секунд и забирает метрики.
    """
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


@app.get("/")
async def root():
    """Простая проверка работоспособности сервиса."""
    return {
        "service": "Metrics API",
        "status": "running",
        "endpoints": {
            "/record": "POST - принимает метрики от прокси-сервера",
            "/metrics": "GET - отдает метрики для Prometheus"
        }
    }

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)