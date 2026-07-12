from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import api_router
from app.core.config import settings
from app.core.logging import get_logger, setup_logging
from app.health import health_router

setup_logging()
logger = get_logger(__name__)

app = FastAPI(title=settings.app_name)

# allow_origin_regex rather than allow_origins=["*"], because a file:// page sends
# Origin: null, which the wildcard form does not match
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=".*",
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(api_router)


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    """Last resort: log the traceback, and never leak internals to the client."""
    logger.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        port=settings.port,
        reload=settings.env == "local",
    )
