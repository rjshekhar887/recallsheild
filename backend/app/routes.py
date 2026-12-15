from uuid import UUID

from fastapi import Depends, FastAPI, Query, Request, UploadFile
from fastapi.security import HTTPBearer

from . import contracts as c

bearer = HTTPBearer(auto_error=False)
errors = {
    n: {"model": c.StandardError}
    for n in [400, 401, 403, 404, 409, 413, 415, 422, 429, 500, 502, 503]
}


def register(api: FastAPI, dispatch, private=False):
    def add(path, method, out, body=None, page=False, prefix="/api/v1/"):
        def route(request: Request, **kwargs):
            return dispatch(request, path, **kwargs)

        import inspect

        args = {"request": (Request, ...)}
        if "{id}" in path:
            args["id"] = (UUID, ...)
        if page:
            args.update(page=(int, Query(1, ge=1)), size=(int, Query(25, ge=1, le=100)))
        if body:
            args["body"] = (body, ...)
        if path == "documents/upload":
            args["file"] = (UploadFile, ...)
        route.__signature__ = inspect.Signature(
            [
                inspect.Parameter(
                    k,
                    inspect.Parameter.KEYWORD_ONLY,
                    annotation=a,
                    default=d if d is not ... else inspect.Parameter.empty,
                )
                for k, (a, d) in args.items()
            ]
        )
        api.add_api_route(
            prefix + path,
            route,
            methods=[method],
            response_model=out,
            responses=errors,
            dependencies=[]
            if path in ["auth/login", "health", "ready"]
            else [Depends(bearer)],
            tags=[path.split("/")[0]],
        )

    for p in ("health", "ready"):
        add(p, "GET", c.Health, prefix="/")
    for p, t in c.gets.items():
        add(p, "GET", t)
    for p, t in c.pages.items():
        add(p, "GET", c.PaginatedResponse.__class_getitem__(t), page=True)
    for p, (a, b) in c.posts.items():
        add(p, "POST", b, a)
    if private:
        for p, (a, b) in c.internal.items():
            add(p, "POST", b, a, prefix="/internal/v1/")
