"""Optional router factory. No web dependency needed to run the engine."""
from .service import recommend


def make_router(get_authorized_request, get_catalogue):
    """The host supplies trusted dependencies, including auth and bound lookup."""
    from fastapi import APIRouter, Depends
    from fastapi.responses import JSONResponse

    router = APIRouter()

    @router.post("/recommendations")
    def recommendations(request=Depends(get_authorized_request),
                        catalogue=Depends(get_catalogue)):
        if catalogue is None:
            return JSONResponse({"detail": "Catalogue unavailable"}, status_code=503)
        result = recommend(request, catalogue=catalogue)
        return JSONResponse(result, status_code=422 if result["status"] == "INVALID_INPUT" else 200)

    return router
