from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import admin, ai, auth, dashboard, geo_admin, health, incidents, map as map_api, relief, reports, satellite, villages
from app.core.config import settings

app = FastAPI(title="KosiRakshak API", version="0.6.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)
for r in (health.router, auth.router, dashboard.router, admin.router, geo_admin.router, map_api.router, villages.router,
          incidents.router, ai.router, relief.router, satellite.router, reports.router):
    app.include_router(r)
