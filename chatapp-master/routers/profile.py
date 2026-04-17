from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy.orm import Session
from database import get_db
from models import User, Note, LinkedDevice, Contact, GroupMember, Group, Message, Chat, Call, MessageRead
from schemas import ProfileUpdateRequest, ProfileResponse, AppLockSetupRequest, AppLockVerifyRequest, AppLockToggleRequest
from auth import get_current_user, create_access_token
from utils import safe_mobile
import os
import shutil
from typing import Optional
from datetime import datetime
import uuid

router = APIRouter(prefix="", tags=["Profile"])

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Allowed image file types
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB

def is_valid_image_file(filename: str) -> bool:
    """Check if file is a valid image"""
    if not filename:
        return False
    ext = os.path.splitext(filename.lower())[1]
    return ext in ALLOWED_EXTENSIONS

@router.post("/profileUpdate", response_model=ProfileResponse)
async def update_profile(
    name: Optional[str] = Form(None),
    about: Optional[str] = Form(None),
    secret_code: Optional[str] = Form(None),
    file: UploadFile = File(None, description="Profile picture image file (jpg, jpeg, png, gif, webp)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Update User Profile
    
    Updates the authenticated user's profile information including name and/or profile picture.
    Both fields are optional - you can update just the name, just the picture, or both.
    Old profile pictures are automatically deleted when a new one is uploaded.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body (multipart/form-data):**
    - `name` (str, optional): New display name for the user
    - `secret_code` (str, optional): 6-digit secret code
    - `file` (file, optional): Profile picture image file
      - Allowed formats: jpg, jpeg, png, gif, webp
      - Maximum size: 5MB
    
    **Response:**
    - `id` (int): User ID
    - `mobile` (int): User's mobile number
    - `name` (str, nullable): User's display name
    - `profile_picture` (str, nullable): URL path to profile picture (e.g., "/uploads/profile_3_abc123.jpg")
    - `role` (str): User's role (default: "user")
    - `role_id` (int): User's role ID (default: 1)
    - `account_status` (str): Account status (Active, Inactive, Suspended)
    
    **Example Request (multipart/form-data):**
    ```
    name: "John Doe"
    file: [image file]
    ```
    
    **Example Response:**
    ```json
    {
        "id": 3,
        "mobile": 7726828026,
        "name": "John Doe",
        "profile_picture": "/uploads/profile_3_abc123.jpg",
        "role": "user",
        "role_id": 1,
        "account_status": "Active", "secret_code": "123456"
    }
    ```
    
    **Error Responses:**
    - `400`: Invalid file type or file too large
    
    **Note:**
    - Profile picture is stored in `/uploads` directory
    - Old profile picture is automatically deleted when uploading new one
    - Image files are renamed with unique identifiers to prevent conflicts
    """
    # Update name if provided
    if name:
        current_user.name = name
    
    # Update about if provided
    if about:
        current_user.about = about
    
    # Update secret code if provided
    if secret_code:
        if len(secret_code) != 6 or not secret_code.isdigit():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Secret code must be exactly 6 digits"
            )
            
        existing_user = db.query(User).filter(User.secret_code == secret_code, User.id != current_user.id).first()
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This code already exists."
            )
            
        current_user.secret_code = secret_code
    
    # Handle file upload
    if file and file.filename:
        # Validate file type
        if not is_valid_image_file(file.filename):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid file type. Allowed types: {', '.join(ALLOWED_EXTENSIONS)}"
            )
        
        # Read file content to check size
        file_content = await file.read()
        file_size = len(file_content)
        
        # Validate file size
        if file_size > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File too large. Maximum size is {MAX_FILE_SIZE / (1024*1024)}MB"
            )
        
        # Generate unique filename
        file_extension = os.path.splitext(file.filename)[1].lower()
        unique_filename = f"profile_{current_user.id}_{uuid.uuid4().hex[:8]}{file_extension}"
        file_path = os.path.join(UPLOAD_DIR, unique_filename)
        
        # Save file
        with open(file_path, "wb") as buffer:
            buffer.write(file_content)
        
        # Delete old profile picture if exists
        if current_user.profile_picture:
            old_file_path = current_user.profile_picture.replace("/uploads/", UPLOAD_DIR + "/")
            if os.path.exists(old_file_path):
                try:
                    os.remove(old_file_path)
                except Exception:
                    pass  # Ignore errors when deleting old file
        
        # Update profile picture path
        current_user.profile_picture = f"/uploads/{unique_filename}"
    
    db.commit()
    db.refresh(current_user)
    
    # Create JWT token
    mobile_val = safe_mobile(current_user.mobile)
        
    token_data = {
        "id": current_user.id,
        "mobile": mobile_val,
        "role": current_user.role,
        "role_id": current_user.role_id,
        "account_status": current_user.account_status
    }
    token = create_access_token(token_data)
    
    return ProfileResponse(
        id=current_user.id,
        mobile=mobile_val,
        name=current_user.name,
        profile_picture=current_user.profile_picture,
        about=current_user.about,
        role=current_user.role,
        role_id=current_user.role_id,
        account_status=current_user.account_status,
        secret_code=current_user.secret_code,
        is_new_user=True if current_user.name else False,
        token=token
    )

@router.get("/getmyprofile", response_model=ProfileResponse)
async def get_my_profile(current_user: User = Depends(get_current_user)):
    """
    Get Current User's Profile
    
    Retrieves the complete profile information of the authenticated user.
    
    **Authentication:** Required (Bearer token)
    
    **Response:**
    - `id` (int): User ID
    - `mobile` (int): User's mobile number
    - `name` (str, nullable): User's display name
    - `profile_picture` (str, nullable): URL path to profile picture
    - `role` (str): User's role
    - `role_id` (int): User's role ID
    - `account_status` (str): Account status
    - `secret_code` (str, nullable): 6-digit secret code
    
    **Example Response:**
    ```json
    {
        "id": 3,
        "mobile": 7726828026,
        "name": "John Doe",
        "profile_picture": "/uploads/profile_3_abc123.jpg",
        "role": "user",
        "role_id": 1,
        "account_status": "Active", "secret_code": "123456"
    }
    ```
    
    **Note:** Returns profile of the authenticated user based on JWT token
    """
    # Create JWT token
    mobile_val = safe_mobile(current_user.mobile)
        
    token_data = {
        "id": current_user.id,
        "mobile": mobile_val,
        "role": current_user.role,
        "role_id": current_user.role_id,
        "account_status": current_user.account_status
    }
    token = create_access_token(token_data)
    
    return ProfileResponse(
        id=current_user.id,
        mobile=mobile_val,
        name=current_user.name,
        profile_picture=current_user.profile_picture,
        about=current_user.about,
        role=current_user.role,
        role_id=current_user.role_id,
        account_status=current_user.account_status,
        secret_code=current_user.secret_code,
        is_new_user=True if current_user.name else False,
        token=token
    )
    
@router.get("/getUserProfile", response_model=ProfileResponse)
async def get_user_profile(user_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """
    Get Another User's Profile
    
    Retrieves the public profile information of another user by their ID.
    
    **Authentication:** Required (Bearer token)
    
    **Query Parameters:**
    - `user_id` (int): The ID of the user whose profile you want to retrieve
    
    **Response:**
    - `id` (int): User ID
    - `mobile` (str): User's mobile number
    - `name` (str, nullable): User's display name
    - `profile_picture` (str, nullable): URL path to profile picture
    - `about` (str, nullable): User's about text
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return ProfileResponse(
        id=user.id,
        mobile=user.mobile,
        name=user.name,
        profile_picture=user.profile_picture,
        about=user.about or "Hey there! I am using ChatApp.",
        role=user.role,
        role_id=user.role_id,
        account_status=user.account_status,
        secret_code=None,
        is_new_user=False,
        token=None,
        is_app_lock_enabled=False
    )


@router.get("/verifySecretCode", response_model=ProfileResponse)
async def verify_secret_code(secret_code: str, db: Session = Depends(get_db)):
    """
    Verify Secret Code and Get User Details
    
    Fetches user information based on a valid 6-digit secret code.
    
    **Query Parameters:**
    - `secret_code` (str): The 6-digit secret code to verify
    
    **Response:**
    - `id` (int): User ID
    - `mobile` (int): User's mobile number
    - `name` (str, nullable): User's display name
    - `profile_picture` (str, nullable): URL path to profile picture
    - `role` (str): User's role
    - `role_id` (int): User's role ID
    - `account_status` (str): Account status
    - `secret_code` (str): The verified secret code
    
    **Example Request:**
    `GET /verifySecretCode?secret_code=123456`
    
    **Example Response:**
    ```json
    {
        "id": 3,
        "mobile": 7726828026,
        "name": "John Doe",
        "profile_picture": "/uploads/profile_3_abc123.jpg",
        "role": "user",
        "role_id": 1,
        "account_status": "Active",
        "secret_code": "123456"
    }
    ```
    
    **Error Responses:**
    - `404`: Invalid secret code (user not found with this code)
    """
    user = db.query(User).filter(User.secret_code == secret_code).first()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid secret code"
        )
    
    # Create JWT token
    mobile_val = safe_mobile(user.mobile)
        
    token_data = {
        "id": user.id,
        "mobile": mobile_val,
        "role": user.role,
        "role_id": user.role_id,
        "account_status": user.account_status
    }
    token = create_access_token(token_data)
    
    return ProfileResponse(
        id=user.id,
        mobile="", # Hide mobile number in calculator flow
        name=user.name,
        profile_picture=user.profile_picture,
        about=user.about,
        role=user.role,
        role_id=user.role_id,
        account_status=user.account_status,
        secret_code=user.secret_code,
        is_new_user=True if user.name else False,
        token=token
    )

@router.delete("/deleteAccount", status_code=status.HTTP_200_OK)
async def delete_account(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Delete Current User's Account
    
    Permanently deletes the authenticated user's account and all associated data including:
    - Profile information and picture
    - All messages (sent and received)
    - All chats
    - All notes and note images
    - Contacts and linked devices
    - Group memberships and groups created by the user
    - Call history
    
    **Authentication:** Required (Bearer token)
    
    **Response:**
    - `message` (str): Success message
    
    **Note:** This action is irreversible. All media files associated with the user will be deleted from the server.
    """
    user_id = current_user.id
    
    try:
        # 1. Collect all file paths to delete later
        files_to_delete = []
        if current_user.profile_picture:
            files_to_delete.append(current_user.profile_picture.strip("/").replace("uploads/", UPLOAD_DIR + "/"))

        # 2. Handle Notes
        notes = db.query(Note).filter(Note.user_id == user_id).all()
        for note in notes:
            if note.image_url:
                files_to_delete.append(note.image_url.strip("/").replace("uploads/", UPLOAD_DIR + "/"))
            db.delete(note)

        # 3. Handle Chats and their messages
        # Find all chats where user is a participant
        user_chats = db.query(Chat).filter((Chat.user1_id == user_id) | (Chat.user2_id == user_id)).all()
        for chat in user_chats:
            # Delete all messages in this chat to avoid FK violation
            chat_messages = db.query(Message).filter(Message.chat_id == chat.id).all()
            for msg in chat_messages:
                for f in msg.files:
                    files_to_delete.append(f.file_path.strip("/").replace("uploads/", UPLOAD_DIR + "/"))
                    if f.thumbnail_path:
                        files_to_delete.append(f.thumbnail_path.strip("/").replace("uploads/", UPLOAD_DIR + "/"))
                db.delete(msg)
            db.flush() # Ensure messages are gone before chat
            db.delete(chat)

        # 4. Handle Groups created by user
        groups_created = db.query(Group).filter(Group.created_by == user_id).all()
        for group in groups_created:
            # Delete all messages in this group
            group_messages = db.query(Message).filter(Message.group_id == group.id).all()
            for msg in group_messages:
                for f in msg.files:
                    files_to_delete.append(f.file_path.strip("/").replace("uploads/", UPLOAD_DIR + "/"))
                    if f.thumbnail_path:
                        files_to_delete.append(f.thumbnail_path.strip("/").replace("uploads/", UPLOAD_DIR + "/"))
                db.delete(msg)
            db.flush()
            # Remove all members from this group
            db.query(GroupMember).filter(GroupMember.group_id == group.id).delete(synchronize_session=False)
            db.delete(group)

        # 5. Handle messages sent by user in other groups or contexts
        remaining_messages = db.query(Message).filter(Message.sender_id == user_id).all()
        for msg in remaining_messages:
            for f in msg.files:
                files_to_delete.append(f.file_path.strip("/").replace("uploads/", UPLOAD_DIR + "/"))
                if f.thumbnail_path:
                    files_to_delete.append(f.thumbnail_path.strip("/").replace("uploads/", UPLOAD_DIR + "/"))
            db.delete(msg)
        
        # 6. Delete other referencing records
        # Message reads by this user
        db.query(MessageRead).filter(MessageRead.user_id == user_id).delete(synchronize_session=False)
        # Group memberships (where they are just a member)
        db.query(GroupMember).filter(GroupMember.user_id == user_id).delete(synchronize_session=False)
        # Contact entries
        db.query(Contact).filter(Contact.user_id == user_id).delete(synchronize_session=False)
        # Linked devices
        db.query(LinkedDevice).filter(LinkedDevice.user_id == user_id).delete(synchronize_session=False)
        # Call history
        db.query(Call).filter((Call.caller_id == user_id) | (Call.receiver_id == user_id)).delete(synchronize_session=False)

        # 7. Finally delete the user
        db.delete(current_user)
        
        db.commit()

        # 8. Physically delete files after successful commit
        for path in files_to_delete:
            if os.path.exists(path):
                try:
                    os.remove(path)
                except Exception:
                    pass

        return {"message": "Account and all associated data deleted successfully"}
        
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred while deleting the account: {str(e)}"
        )

@router.post("/appLock/setup", tags=["Auth"])
async def setup_app_lock(
    request: AppLockSetupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if len(request.pin) < 4:
        raise HTTPException(status_code=400, detail="PIN must be at least 4 digits")
    
    current_user.app_lock_pin = request.pin
    current_user.is_app_lock_enabled = True
    db.commit()
    return {"message": "App lock setup successful"}

@router.post("/appLock/verify", tags=["Auth"])
async def verify_app_lock(
    request: AppLockVerifyRequest,
    current_user: User = Depends(get_current_user)
):
    if not current_user.is_app_lock_enabled:
        return {"success": True, "message": "App lock not enabled"}
    
    if current_user.app_lock_pin == request.pin:
        return {"success": True, "message": "PIN verified"}
    else:
        raise HTTPException(status_code=401, detail="Invalid PIN")

@router.post("/appLock/toggle", tags=["Auth"])
async def toggle_app_lock(
    request: AppLockToggleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if request.enabled and not current_user.app_lock_pin:
        raise HTTPException(status_code=400, detail="Please setup PIN first")
    
    current_user.is_app_lock_enabled = request.enabled
    db.commit()
    return {"message": f"App lock {'enabled' if request.enabled else 'disabled'}"}
