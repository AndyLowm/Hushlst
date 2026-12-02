from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.dependencies.config import BASE_DIR, settings
from app.exception_handlers import register_exception_handlers
from app.routers import admin, auth, families, home, invitations, lists, presents, purchases

app = FastAPI(title=settings.app_name, debug=settings.debug)

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

app.include_router(home.router)
app.include_router(auth.router)
app.include_router(lists.router)
app.include_router(presents.router)
app.include_router(families.router)
app.include_router(invitations.router)
app.include_router(purchases.router)
app.include_router(admin.router)

register_exception_handlers(app)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
