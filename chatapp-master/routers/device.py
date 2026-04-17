from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
from database import get_db
from models import LinkedDevice, User
from schemas import LinkedDeviceRequest, LinkedDeviceResponse, LinkedDeviceListResponse
from auth import get_current_user
from websocket_manager import manager
from typing import List, Optional
from datetime import datetime
from utils import IST

router = APIRouter(prefix="", tags=["Device"])


def build_device_response(device: LinkedDevice) -> LinkedDeviceResponse:
    return LinkedDeviceResponse(
        id=device.id,
        user_id=device.user_id,
        qr_session_id=device.qr_session_id,
        device_name=device.device_name,
        device_os=device.device_os,
        device_browser=device.device_browser,
        device_type=device.device_type or "web",
        ip_address=device.ip_address,
        is_active=device.is_active,
        last_active=device.last_active,
        linked_at=device.linked_at,
        session_token=device.session_token,
        device_info=device.device_info,
    )


@router.get("/linkedDevices", response_model=LinkedDeviceListResponse)
async def get_linked_devices(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get All Linked (Web) Devices — WhatsApp style

    Returns a list of all active web sessions linked via QR code.
    Mobile app can show these in Settings → Linked Devices.

    **Authentication:** Bearer token (mobile user)

    **Response:**
    - `total` (int): Total number of linked devices
    - `devices` (array): List of active linked sessions with device info
    """
    devices = db.query(LinkedDevice).filter(
        LinkedDevice.user_id == current_user.id,
        LinkedDevice.is_active == True
    ).order_by(LinkedDevice.id.desc()).all()

    return LinkedDeviceListResponse(
        total=len(devices),
        devices=[build_device_response(d) for d in devices]
    )


@router.delete("/linkedDevices/{device_id}", status_code=status.HTTP_200_OK)
async def logout_linked_device(
    device_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Logout / Remove a Linked Device — WhatsApp style

    Mobile app can log out a specific web session by its device ID.
    Also sends a WebSocket 'force_logout' event to the active web session.

    **Path Parameter:**
    - `device_id` (int): ID of the linked device to remove

    **Response:**
    - `message` (str): Success message
    """
    device = db.query(LinkedDevice).filter(
        LinkedDevice.id == device_id,
        LinkedDevice.user_id == current_user.id
    ).first()

    if not device:
        raise HTTPException(status_code=404, detail="Linked device not found")

    # Push force_logout via WebSocket to that QR session (web browser) before deleting
    if device.qr_session_id:
        await manager.send_to_qr(device.qr_session_id, {
            "type": "force_logout",
            "reason": "Logged out by mobile device"
        })

    # Actually delete from database
    db.delete(device)
    db.commit()

    return {"message": "Device logged out successfully", "device_id": device_id}


@router.delete("/linkedDevices", status_code=status.HTTP_200_OK)
async def logout_all_linked_devices(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Logout ALL Linked Devices at once

    Logs out all active web sessions for the current user.
    Sends force_logout WebSocket event to each active QR session.

    **Authentication:** Bearer token (mobile user)

    **Response:**
    - `message` (str): Success message
    - `count` (int): Number of devices logged out
    """
    devices = db.query(LinkedDevice).filter(
        LinkedDevice.user_id == current_user.id
    ).all()

    count = 0
    for device in devices:
        # Notify each web session before deleting
        if device.qr_session_id:
            await manager.send_to_qr(device.qr_session_id, {
                "type": "force_logout",
                "reason": "Logged out from all devices"
            })
        
        # Actually delete from database
        db.delete(device)
        count += 1

    db.commit()

    return {"message": f"{count} device(s) logged out successfully", "count": count}


# ---- Legacy endpoint (keep for backward compat) ----

@router.post("/linkedDevice", response_model=LinkedDeviceResponse)
async def link_device(
    request: LinkedDeviceRequest,
    db: Session = Depends(get_db)
):
    """Link a Device (Legacy - kept for backward compatibility)"""
    user_id = int(request.userId)
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    linked_device = LinkedDevice(
        user_id=user_id,
        session_token=request.sessionToken if request.sessionToken else None,
        device_type="web"
    )
    db.add(linked_device)
    db.commit()
    db.refresh(linked_device)

    return build_device_response(linked_device)


@router.get("/getLinkedDevice")
async def get_linked_device_legacy(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get Linked Devices (Legacy endpoint)"""
    devices = db.query(LinkedDevice).filter(
        LinkedDevice.user_id == current_user.id
    ).order_by(LinkedDevice.id.desc()).all()
    return [build_device_response(d) for d in devices]
