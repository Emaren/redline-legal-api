from fastapi import FastAPI

app = FastAPI(
    title="Redline Legal API",
    version="0.1.0",
)


@app.get("/", tags=["meta"])
def root():
    return {"service": "redline-legal-api", "ok": True, "message": "Redline Legal API online"}


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}
