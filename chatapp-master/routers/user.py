from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from database import get_db
from models import User, BlockedUser
from schemas import (
    ActiveUserResponse, CustomerListResponse, SecretCodeUpdateRequest,
    BlockUserRequest, BlockListResponse, BlockedUserResponse
)
from auth import get_current_user
from utils import safe_mobile

router = APIRouter(prefix="", tags=["User"])

@router.get("/activeusers", response_model=List[ActiveUserResponse])
async def get_active_users(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get List of Active Users
    
    Retrieves a list of all users with "Active" account status. Useful for displaying 
    available users, contact suggestions, or user directories.
    """
    users = db.query(User).filter(
        User.account_status == "Active"
    ).all()
    
    return [
        ActiveUserResponse(
            id=user.id,
            mobile=safe_mobile(user.mobile),
            name=user.name
        )
        for user in users
    ]

@router.get("/customers", response_model=CustomerListResponse)
async def get_customers(
    user_id: Optional[int] = None,
    name: Optional[str] = None,
    search: Optional[str] = None,
    role: Optional[str] = None,
    account_status: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get customer details list with filters
    
    **Filters:**
    - `user_id`: Filter by specific User ID
    - `name`: Filter by name (exact or partial)
    - `search`: Search by name, mobile, or User ID
    - `role`: Filter by user role (e.g., 'user', 'admin')
    - `account_status`: Filter by account status (e.g., 'Active', 'Suspended')
    - `page`: Page number (default: 1)
    - `limit`: Items per page (default: 20)
    """
    query = db.query(User)
    
    if user_id:
        query = query.filter(User.id == user_id)
        
    if name:
        query = query.filter(User.name.ilike(f"%{name}%"))
    
    if search:
        if search.isdigit():
            # If search is a number, prioritize exact User ID or exact Mobile match
            # This prevents a User ID search (like "23") from returning everyone with "23" in their mobile number
            search_filter = (User.id == int(search)) | (User.mobile == search)
        else:
            search_filter = (
                (User.name.ilike(f"%{search}%")) | 
                (User.mobile.ilike(f"%{search}%"))
            )
        query = query.filter(search_filter)
    
    if role:
        query = query.filter(User.role == role)
    
    if account_status:
        query = query.filter(User.account_status == account_status)
        
    total_count = query.count()
    users = query.offset((page - 1) * limit).limit(limit).all()
    
    return CustomerListResponse(
        total_count=total_count,
        users=users,
        page=page,
        limit=limit
    )

@router.post("/secretCodeUpdate", status_code=status.HTTP_200_OK)
async def update_secret_code(
    request: SecretCodeUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Update Secret Code for a user by ID
    
    **Body Parameters:**
    - `id`: User ID to update
    - `secret_code`: New 6-digit secret code
    """
    user = db.query(User).filter(User.id == request.id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
        
    existing_user = db.query(User).filter(User.secret_code == request.secret_code, User.id != request.id).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This code already exists."
        )
    
    user.secret_code = request.secret_code
    db.commit()
    
    return {"message": "Secret code updated successfully"}

@router.post("/block", status_code=status.HTTP_200_OK)
async def block_user(
    request: BlockUserRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Block a user
    """
    if request.userId == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot block yourself")
        
    target_user = db.query(User).filter(User.id == request.userId).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found")
        
    existing_block = db.query(BlockedUser).filter(
        BlockedUser.blocker_id == current_user.id,
        BlockedUser.blocked_id == request.userId
    ).first()
    
    if existing_block:
        return {"message": "User is already blocked"}
        
    new_block = BlockedUser(blocker_id=current_user.id, blocked_id=request.userId)
    db.add(new_block)
    db.commit()
    
    return {"message": "User blocked successfully"}

@router.post("/unblock", status_code=status.HTTP_200_OK)
async def unblock_user(
    request: BlockUserRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Unblock a user
    """
    block_record = db.query(BlockedUser).filter(
        BlockedUser.blocker_id == current_user.id,
        BlockedUser.blocked_id == request.userId
    ).first()
    
    if not block_record:
        return {"message": "User is not blocked"}
        
    db.delete(block_record)
    db.commit()
    
    return {"message": "User unblocked successfully"}

@router.get("/blockedUsers", response_model=BlockListResponse)
async def get_blocked_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get list of blocked users
    """
    blocked_records = db.query(BlockedUser).filter(
        BlockedUser.blocker_id == current_user.id
    ).all()
    
    users_list = []
    for record in blocked_records:
        blocked_user = record.blocked
        users_list.append(BlockedUserResponse(
            id=record.id,
            user_id=blocked_user.id,
            name=blocked_user.name,
            mobile=safe_mobile(blocked_user.mobile),
            profile_picture=blocked_user.profile_picture,
            blocked_at=record.created_at
        ))
        
    return BlockListResponse(
        total_count=len(users_list),
        users=users_list
    )
