import io
from datetime import datetime

import qrcode
from fastapi import APIRouter, Depends, HTTPException, Request, File, Form, UploadFile
from fastapi.responses import RedirectResponse, StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from .database import get_db
from .models import ScanEvent, UrlMapping
from .schemas import CreateRequest, CreateResponse, QRInfoResponse, UpdateRequest
from .token_gen import generate_token
from .url_validator import validate_url
from .qr_service import generate_qr_with_logo

router = APIRouter()


# In-memory cache (simulates Redis for prototype)
redirect_cache: dict[str, str] = {}

BASE_URL = "http://localhost:8000"


@router.post("/api/qr/create", response_model=CreateResponse)
def create_qr(req: CreateRequest, db: Session = Depends(get_db)):
    try:                                                                                                                                                           
        normalized_url = validate_url(req.url)                
    except ValueError as e:                                                                                                                                        
        raise HTTPException(status_code=422, detail=str(e))
    token = generate_token(normalized_url, db)

    mapping = UrlMapping(
        token=token,
        original_url=normalized_url,
        expires_at=req.expires_at,
    )
    db.add(mapping)
    db.commit()

    short_url = f"{BASE_URL}/r/{token}"

    # Warm cache
    redirect_cache[token] = normalized_url

    return CreateResponse(
        token=token,
        short_url=short_url,
        qr_code_url=f"{BASE_URL}/api/qr/{token}/image",
        original_url=normalized_url,
    )


@router.post("/api/qr/with-logo")
async def create_qr_with_logo(
    url: str = Form(...),
    logo: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    try:
        normalized_url = validate_url(url)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    token = generate_token(normalized_url, db)
    
    mapping = UrlMapping(
        token=token,
        original_url=normalized_url,
    )
    db.add(mapping)
    db.commit()

    # Warm cache
    redirect_cache[token] = normalized_url

    try:
        logo_content = await logo.read()
    except Exception:
        raise HTTPException(status_code=400, detail="Failed to read logo file")

    try:
        qr_image_bytes = generate_qr_with_logo(f"{BASE_URL}/r/{token}", logo_content)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"QR Code generation failed: {str(e)}")

    headers = {
        "X-QR-Token": token,
        "X-Short-Url": f"{BASE_URL}/r/{token}"
    }

    return StreamingResponse(
        io.BytesIO(qr_image_bytes),
        media_type="image/png",
        headers=headers
    )


@router.get("/r/{token}")
def redirect(token: str, request: Request, db: Session = Depends(get_db)):
    """
    Redirect fallback flow: Cache -> DB -> 404/410
    實作階層式檢查邏輯：優先檢查記憶體快取，若未命中則查詢資料庫並進行狀態驗證。
    """
    
    # 1. 優先檢查 Cache (Hit)
    if token in redirect_cache:
        target_url = redirect_cache[token]
        # 命中快取時，仍需記錄掃描行為
        _record_scan(token, request, db)
        return RedirectResponse(url=target_url, status_code=302)

    # 2. Cache Miss -> 查詢資料庫 (DB)
    mapping = db.query(UrlMapping).filter(UrlMapping.token == token).first()

    # 3. 驗證資料庫紀錄是否存在 (404)
    if not mapping:
        raise HTTPException(status_code=404, detail="Not Found")

    # 4. 驗證是否已被刪除 (410 Gone)
    if mapping.is_deleted:
        raise HTTPException(status_code=410, detail="Gone")

    # 5. 驗證是否已過期 (410 Gone)
    if mapping.expires_at and mapping.expires_at < datetime.utcnow():
        raise HTTPException(status_code=410, detail="Link Expired")

    # 6. 驗證通過：更新快取並回傳結果
    redirect_cache[token] = mapping.original_url
    
    # 記錄掃描行為
    _record_scan(token, request, db)

    return RedirectResponse(url=mapping.original_url, status_code=302)


@router.get("/api/qr/{token}", response_model=QRInfoResponse)
def get_qr_info(token: str, db: Session = Depends(get_db)):
    mapping = _get_mapping_or_404(token, db)
    return mapping


@router.patch("/api/qr/{token}", response_model=QRInfoResponse)
def update_qr(token: str, req: UpdateRequest, db: Session = Depends(get_db)):
    mapping = _get_mapping_or_404(token, db)

    if req.url is not None:
        try:
            mapping.original_url = validate_url(req.url)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
        # Invalidate cache
        redirect_cache.pop(token, None)

    if req.expires_at is not None:
        mapping.expires_at = req.expires_at
        # Invalidate cache
        redirect_cache.pop(token, None)

    db.commit()
    db.refresh(mapping)
    return mapping


@router.delete("/api/qr/{token}")
def delete_qr(token: str, db: Session = Depends(get_db)):
    mapping = _get_mapping_or_404(token, db)
    mapping.is_deleted = True
    db.commit()
    # Invalidate cache
    redirect_cache.pop(token, None)
    return {"detail": "Deleted"}


@router.get("/api/qr/{token}/image")
def get_qr_image(token: str, db: Session = Depends(get_db)):
    _get_mapping_or_404(token, db)
    short_url = f"{BASE_URL}/r/{token}"

    img = qrcode.make(short_url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return StreamingResponse(buf, media_type="image/png")


@router.get("/api/qr/{token}/analytics")
def get_analytics(token: str, db: Session = Depends(get_db)):
    _get_mapping_or_404(token, db)

    total = db.query(func.count(ScanEvent.id)).filter(ScanEvent.token == token).scalar()

    daily = (
        db.query(
            func.date(ScanEvent.scanned_at).label("date"),
            func.count(ScanEvent.id).label("count"),
        )
        .filter(ScanEvent.token == token)
        .group_by(func.date(ScanEvent.scanned_at))
        .all()
    )

    return {
        "token": token,
        "total_scans": total,
        "scans_by_day": [{"date": str(row.date), "count": row.count} for row in daily],
    }


def _get_mapping_or_404(token: str, db: Session) -> UrlMapping:
    mapping = db.query(UrlMapping).filter(UrlMapping.token == token).first()
    if mapping is None or mapping.is_deleted:
        raise HTTPException(status_code=404, detail="Not Found")
    return mapping


def _record_scan(token: str, request: Request, db: Session):
    event = ScanEvent(
        token=token,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    db.add(event)
    db.commit()
