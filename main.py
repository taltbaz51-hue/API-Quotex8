from fastapi import FastAPI

app = FastAPI()

@app.get("/")
async def home():
    return {
        "status": "success",
        "message": "API is running"
    }

@app.get("/health")
async def health():
    return {"status": "ok"}
