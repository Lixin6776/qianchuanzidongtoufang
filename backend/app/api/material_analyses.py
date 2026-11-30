from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix="/api/material-analyses", tags=["material-analysis"])


@router.get("")
def list_material_analyses(request: Request) -> list[dict]:
    return request.app.state.material_analysis_store.list_analyses()


@router.get("/latest")
def latest_material_analysis(request: Request) -> dict:
    report = request.app.state.material_analysis_store.latest()
    if report is None:
        raise HTTPException(status_code=404, detail="No material analysis available")
    return report


@router.post("/generate")
async def generate_material_analysis(request: Request, date: str | None = None) -> dict:
    """Generate the material analysis report.

    Defaults to yesterday (Asia/Shanghai). Pass ``?date=YYYY-MM-DD`` to
    regenerate a specific day.
    """
    if date:
        from datetime import date as date_type

        try:
            target = date_type.fromisoformat(date)
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail="日期格式必须为 YYYY-MM-DD",
            ) from exc
        return await request.app.state.material_analysis_runner(analysis_date=target)
    return await request.app.state.material_analysis_runner()
