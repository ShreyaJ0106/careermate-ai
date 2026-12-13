from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import get_current_user
from ..models import NotionConnection, NotionSyncJob, NotionSyncMapping, User
from ..schemas import NotionDestinationRequest, NotionSettingsUpdate
from ..security import verify_oauth_state
from ..services.notion_sync import (
    build_career_report_payload,
    build_oauth_authorize_url,
    exchange_oauth_code_for_token,
    execute_notion_sync_job,
    list_authorized_pages,
    pull_completed_tasks_from_notion,
    run_background_notion_sync,
    save_notion_connection,
)

router = APIRouter(prefix="/api/notion", tags=["notion"])


@router.get("/oauth/start")
def start_notion_oauth(current_user: User = Depends(get_current_user)):
    return build_oauth_authorize_url(current_user.id)


@router.get("/oauth/callback")
async def notion_oauth_callback(
    code: str = Query(...),
    state: str = Query(...),
    db: Session = Depends(get_db),
):
    payload = verify_oauth_state(state)
    if not payload or "uid" not in payload:
        raise HTTPException(status_code=400, detail="Invalid or expired Notion OAuth state")

    user_id = int(payload["uid"])
    settings = get_settings()
    try:
        token_data = await exchange_oauth_code_for_token(code)
    except Exception as exc:
        return RedirectResponse(url=f"{settings.frontend_url}?notion_error={str(exc)}")

    save_notion_connection(
        db=db,
        user_id=user_id,
        access_token=token_data["access_token"],
        workspace_id=token_data.get("workspace_id", ""),
        workspace_name=token_data.get("workspace_name", "Notion Workspace"),
        bot_id=token_data.get("bot_id", ""),
    )
    return RedirectResponse(url=f"{settings.frontend_url}?notion_connected=1")


@router.get("/pages")
async def get_notion_pages(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        pages = await list_authorized_pages(db, current_user.id)
        return {"pages": pages}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Notion API error: {exc}")


@router.post("/destination")
def set_notion_destination(
    payload: NotionDestinationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = db.query(NotionConnection).filter(NotionConnection.user_id == current_user.id).first()
    if not conn:
        raise HTTPException(status_code=400, detail="Connect Notion account first")
    conn.parent_page_id = payload.parent_page_id.strip()
    conn.parent_page_title = payload.parent_page_title.strip()
    db.commit()
    return {"connected": True, "parent_page_id": conn.parent_page_id, "parent_page_title": conn.parent_page_title}


@router.get("/status")
def get_notion_status(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conn = db.query(NotionConnection).filter(NotionConnection.user_id == current_user.id).first()
    recent_jobs = (
        db.query(NotionSyncJob)
        .filter(NotionSyncJob.user_id == current_user.id)
        .order_by(NotionSyncJob.created_at.desc())
        .limit(5)
        .all()
    )
    if not conn:
        return {
            "connected": False,
            "workspace_name": "",
            "parent_page_id": "",
            "parent_page_title": "",
            "auto_sync_enabled": False,
            "last_synced_at": None,
            "sync_status": "disconnected",
            "last_error": "",
            "recent_jobs": [],
        }

    # IMPORTANT: Never expose encrypted_access_token or decrypted token to React
    return {
        "connected": True,
        "workspace_name": conn.workspace_name,
        "workspace_id": conn.workspace_id,
        "parent_page_id": conn.parent_page_id,
        "parent_page_title": conn.parent_page_title,
        "root_report_page_id": conn.root_report_page_id,
        "auto_sync_enabled": conn.auto_sync_enabled,
        "last_synced_at": conn.last_synced_at.isoformat() if conn.last_synced_at else None,
        "sync_status": conn.sync_status,
        "last_error": conn.last_error,
        "recent_jobs": [
            {
                "id": j.id,
                "trigger_type": j.trigger_type,
                "status": j.status,
                "retry_count": j.retry_count,
                "error_message": j.error_message,
                "created_at": j.created_at.isoformat() if j.created_at else None,
            }
            for j in recent_jobs
        ],
    }


@router.get("/preview-report")
def preview_notion_report(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Preview the structured report generated from the CareerMate AI primary DB."""
    return build_career_report_payload(db, current_user.id)


@router.post("/sync")
async def manual_sync_notion(
    background_tasks: BackgroundTasks,
    async_mode: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = db.query(NotionConnection).filter(NotionConnection.user_id == current_user.id).first()
    if not conn:
        raise HTTPException(status_code=400, detail="Notion account is not connected")
    if not conn.parent_page_id:
        raise HTTPException(status_code=400, detail="Select a destination Notion page first")

    if async_mode:
        background_tasks.add_task(run_background_notion_sync, current_user.id, "manual")
        return {"status": "queued", "message": "Background Notion synchronization queued"}

    return await execute_notion_sync_job(db, current_user.id, trigger_type="manual")


@router.post("/pull-tasks")
async def pull_tasks_from_notion(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return await pull_completed_tasks_from_notion(db, current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/retry")
async def retry_failed_sync(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return await execute_notion_sync_job(db, current_user.id, trigger_type="retry")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/settings")
def update_notion_settings(
    payload: NotionSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = db.query(NotionConnection).filter(NotionConnection.user_id == current_user.id).first()
    if not conn:
        raise HTTPException(status_code=400, detail="Notion account is not connected")
    conn.auto_sync_enabled = payload.auto_sync_enabled
    db.commit()
    return {"auto_sync_enabled": conn.auto_sync_enabled}


@router.delete("/disconnect")
def disconnect_notion(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conn = db.query(NotionConnection).filter(NotionConnection.user_id == current_user.id).first()
    if conn:
        db.delete(conn)
    db.query(NotionSyncMapping).filter(NotionSyncMapping.user_id == current_user.id).delete()
    db.commit()
    return {"connected": False, "message": "Notion disconnected. CareerMate AI progress remains safely stored."}
