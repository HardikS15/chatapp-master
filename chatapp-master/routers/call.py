from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, desc
from database import get_db
from models import Call, User
from schemas import CallResponse
from auth import get_current_user
from utils import to_ist
from typing import List

router = APIRouter(prefix="", tags=["Calls"])

@router.get("/callList", response_model=List[CallResponse])
async def get_call_list(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get Call History for Authenticated User
    
    Returns a list of all calls (audio and video) where the current user was either 
    the caller or the receiver. The list is ordered from most recent to oldest.
    
    **Authentication:** Required (Bearer token)
    
    **Response:**
    - List of call objects containing caller, receiver, type, status, and timestamps.
    """
    calls = db.query(Call).filter(
        or_(
            Call.caller_id == current_user.id,
            Call.receiver_id == current_user.id
        )
    ).order_by(desc(Call.created_at)).all()
    
    # Format times to IST
    for call in calls:
        if call.started_at:
            call.started_at = to_ist(call.started_at)
        if call.ended_at:
            call.ended_at = to_ist(call.ended_at)
        call.created_at = to_ist(call.created_at)
        
    return [CallResponse.from_orm(call) for call in calls]

@router.delete("/callDelete", status_code=status.HTTP_200_OK)
async def delete_call(
    callId: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Delete a specific call record from history
    
    **Authentication:** Required (Bearer token)
    **Query Parameter:**
    - `callId` (int): ID of the call record to delete
    """
    call = db.query(Call).filter(
        Call.id == callId,
        or_(Call.caller_id == current_user.id, Call.receiver_id == current_user.id)
    ).first()
    
    if not call:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Call record not found or not authorized to delete"
        )
    
    db.delete(call)
    db.commit()
    
    return {"message": "Call deleted successfully"}

@router.delete("/callClear", status_code=status.HTTP_200_OK)
async def clear_call_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Clear all call history for the authenticated user
    
    **Authentication:** Required (Bearer token)
    """
    db.query(Call).filter(
        or_(Call.caller_id == current_user.id, Call.receiver_id == current_user.id)
    ).delete(synchronize_session=False)
    
    db.commit()
    
    return {"message": "Call history cleared successfully"}
