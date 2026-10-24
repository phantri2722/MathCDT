from fastapi import FastAPI

from app.router import api_router

app = FastAPI(
    title="MathCDT API",
    version="1.0.0",
)

app.include_router(api_router)


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok"}
