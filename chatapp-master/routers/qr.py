from datetime import datetime
from typing import Optional, List
from utils import IST, safe_mobile
from sqlalchemy.orm import Session
from fastapi import APIRouter, Response, Depends, status, Request
from fastapi.responses import StreamingResponse
import qrcode
import io
import uuid

from database import get_db
from models import User, LinkedDevice
from auth import get_current_user, create_access_token
from schemas import QRLoginRequest, QRLoginResponse
from websocket_manager import manager

router = APIRouter(prefix="", tags=["QR"])

@router.get("/generateqr")
async def generate_qr(
    request: Request,
    db: Session = Depends(get_db),
    os: Optional[str] = None,
    browser: Optional[str] = None
):
    """
    Generate QR Code
    """
    # Generate a unique session ID
    session_id = str(uuid.uuid4())
    
    # Capture metadata
    ip_addr = request.client.host if request.client else "Unknown IP"
    device_name = f"{browser} on {os}" if browser and os else "Web Session"
    
    # Create a "pending" linked device record before the mobile scans it
    # This ensures "real data" is saved even if the mobile app doesn't send it back
    new_device = LinkedDevice(
        qr_session_id=session_id,
        device_name=device_name,
        device_os=os or "Unknown OS",
        device_browser=browser or "Unknown Browser",
        device_type="web",
        ip_address=ip_addr,
        is_active=False # Not active until scanned and logged in
    )
    db.add(new_device)
    db.commit()
    
    # QR encodes a URL the mobile app will call
    query_params = f"session={session_id}"
    if os: query_params += f"&os={os}"
    if browser: query_params += f"&browser={browser}"
    
    qr_data = f"https://chatapp.webspidy.in/qrlogin?{query_params}"
    
    # Create QR code
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(qr_data)
    qr.make(fit=True)
    
    # Create image
    img = qr.make_image(fill_color="black", back_color="white")
    
    # Convert to bytes
    img_byte_arr = io.BytesIO()
    img.save(img_byte_arr, format='PNG')
    img_byte_arr.seek(0)
    
    # Return both the image and the session ID in headers for the frontend to use
    headers = {
        "X-QR-Session-ID": session_id,
        "Access-Control-Expose-Headers": "X-QR-Session-ID"
    }
    return StreamingResponse(img_byte_arr, media_type="image/png", headers=headers)

@router.post("/qrlogin", response_model=QRLoginResponse)
async def qr_login(
    request: QRLoginRequest,
    fastapi_request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    QR Code Login (Mobile App calls this)
    """
    token_data = {
        "id": current_user.id,
        "mobile": safe_mobile(current_user.mobile),
        "role": current_user.role,
        "role_id": current_user.role_id,
        "account_status": current_user.account_status
    }
    
    web_token = create_access_token(token_data)
    
    # Find existing record created by generate_qr
    device = db.query(LinkedDevice).filter(
        LinkedDevice.qr_session_id == request.qr_token
    ).first()
    
    if device:
        # Update existing record
        device.user_id = current_user.id
        device.session_token = web_token
        device.is_active = True
        # Only overwrite metadata if mobile app provided it
        if request.device_name: device.device_name = request.device_name
        if request.device_os: device.device_os = request.device_os
        if request.device_browser: device.device_browser = request.device_browser
        device.last_active = datetime.now(IST)
    else:
        # Fallback: create fresh record if somehow missing
        device = LinkedDevice(
            user_id=current_user.id,
            session_token=web_token,
            qr_session_id=request.qr_token,
            device_name=request.device_name or "Web Session",
            device_os=request.device_os or "Unknown OS",
            device_browser=request.device_browser or "Unknown Browser",
            device_type=request.device_type or "web",
            ip_address=fastapi_request.client.host if fastapi_request.client else None,
            is_active=True
        )
        db.add(device)
    
    db.commit()
    
    # Send success event via WebSocket
    await manager.send_to_qr(request.qr_token, {
        "type": "qr_login_success",
        "token": web_token,
        "user_id": current_user.id,
        "mobile": safe_mobile(current_user.mobile),
        "name": current_user.name
    })
    
    return QRLoginResponse(message="Login successful via QR code")


@router.get("/qrlogin")
async def qr_login_redirect(
    session: str,
    fastapi_request: Request,
    os: Optional[str] = None,
    browser: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    QR Code Login via GET
    """
    token_data = {
        "id": current_user.id,
        "mobile": safe_mobile(current_user.mobile),
        "role": current_user.role,
        "role_id": current_user.role_id,
        "account_status": current_user.account_status
    }
    
    web_token = create_access_token(token_data)
    
    # Find existing record
    device = db.query(LinkedDevice).filter(
        LinkedDevice.qr_session_id == session
    ).first()
    
    if device:
        device.user_id = current_user.id
        device.session_token = web_token
        device.is_active = True
        device.last_active = datetime.now(IST)
    else:
        new_device = LinkedDevice(
            user_id=current_user.id,
            session_token=web_token,
            qr_session_id=session,
            device_name=f"{browser} on {os}" if browser and os else "Web Session",
            device_os=os or "Unknown OS",
            device_browser=browser or "Unknown Browser",
            device_type="web",
            ip_address=fastapi_request.client.host if fastapi_request.client else None,
            is_active=True
        )
        db.add(new_device)
    
    db.commit()
    
    await manager.send_to_qr(session, {
        "type": "qr_login_success",
        "token": web_token,
        "user_id": current_user.id,
        "mobile": safe_mobile(current_user.mobile),
        "name": current_user.name
    })
    
    return {"message": "Login successful via QR code"}

