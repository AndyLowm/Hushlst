from fastapi.templating import Jinja2Templates

from app.dependencies.config import BASE_DIR

CSS_FILE = BASE_DIR / "static" / "css" / "output.css"

templates = Jinja2Templates(directory=BASE_DIR / "templates")


def css_version() -> int:
    """Changes whenever the CSS is rebuilt, so browsers fetch it again instead of using a cached copy."""
    return CSS_FILE.stat().st_mtime_ns if CSS_FILE.exists() else 0  # not built yet, for example in tests


templates.env.globals["css_version"] = css_version
