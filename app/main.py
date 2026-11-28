from fastapi import FastAPI, Request
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from app.dependencies.auth import LoginRequired
from app.dependencies.config import BASE_DIR, settings
from app.routers import auth, home, lists
from app.routers.helpers import is_htmx, redirect

app = FastAPI(title=settings.app_name, debug=settings.debug)

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

app.include_router(home.router)
app.include_router(auth.router)
app.include_router(lists.router)


@app.exception_handler(LoginRequired)
def redirect_to_login(request: Request, exc: LoginRequired) -> Response:
    if is_htmx(request):
        # A normal redirect would put the login page inside part of the current page
        return Response(status_code=401, headers={"HX-Redirect": "/login"})
    return redirect("/login")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
