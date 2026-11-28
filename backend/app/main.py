from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.config import APP_VERSION, CORS_ORIGINS, OPENWEATHER_API_KEY
from app.services.forecast import get_forecast
from app.services.history import clear_weather_history, get_weather_history
from app.services.weather import get_weather

app = FastAPI(
    title="Project Atmos API",
    version=APP_VERSION,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api = APIRouter(prefix="/api")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


# Version of the running image: the verification after a deploy waits until it matches the new tag.
@api.get("/version")
async def version() -> dict[str, str]:
    return {"version": APP_VERSION}


@api.get("/config-check")
async def config_check() -> dict[str, bool]:
    return {"openweather_configured": bool(OPENWEATHER_API_KEY)}

@api.get("/weather/{city}")
async def weather(city: str):
    try:
        return await get_weather(city)
    except ValueError as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        )

@api.get("/forecast/{city}")
async def forecast(city: str):
    try:
        return await get_forecast(city)
    except ValueError as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        )

@api.get("/history")
async def history():
    return await get_weather_history()

@api.delete("/history")
async def clear_history():
    await clear_weather_history()
    return {"status": "ok"}


app.include_router(api)
