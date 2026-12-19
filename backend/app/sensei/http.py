"""JSON responses for the Sensei API: {"code", "msg", "data"} with a real HTTP status."""

from typing import Any

from fastapi.responses import JSONResponse


def ok(data: Any = None, msg: str = "ok") -> JSONResponse:
    return JSONResponse(content={"code": 0, "msg": msg, "data": data})


def fail(msg: str, status: int = 400, data: Any = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"code": status, "msg": str(msg), "data": data})
