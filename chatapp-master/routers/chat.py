from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, desc, text, func, not_, exists
from database import get_db
from models import Chat, Message, User, MessageRead, MessageFile, Group, GroupMember, Contact, BlockedUser, MessageDelivery, StarredMessage, DeletedGroupMessage
from schemas import (
    CreateChatRequest,
    CreateChatResponse,
    GetChatsRequest,
    GetChatsResponse,
    GetChatsByMobileRequest,
    GetChatsByMobileResponse,
    GetChatsByGroupRequest,
    MessageResponse,
    MessageResponseWithMobile,
    ChatListItem,
    MessageReadRequest,
    MessageDeliveredRequest,
    MessageDeleteRequest,
    DeleteForEveryoneRequest,
    EditMessageRequest,
    ClearChatRequest,
    DeleteChatRequest,
    SendMessageRequest,
    SendMessageResponse,
    SendMediaMessageResponse,
    MessageFileResponse,
    MarkFileSeenRequest,
    GroupMessageReadRequest,
    GroupMessageDeliveredRequest,
    GroupMessageReadUsersResponse,
    GroupMessageReadUser,
    GroupMessageDeliveredUsersResponse,
    GroupMessageDeliveredUser,
    SetDisappearingMessagesRequest,
    ForwardMessageRequest,
    ChatSharedContentRequest,
    StarMessageRequest,
    StarredMessageResponse,
    GetStarredMessagesResponse,
    MarkAllAsReadRequest,
)
from auth import get_current_user
from websocket_manager import manager
from utils import to_ist, to_ist_isoformat, IST, get_full_url, safe_mobile
from datetime import datetime
from typing import List, Optional, Union, Any
import os
import uuid
try:
    from PIL import Image, ImageFilter
except ImportError:
    Image = None
    ImageFilter = None
try:
    import cv2
except ImportError:
    cv2 = None

router = APIRouter(prefix="", tags=["Chat"])

# File upload configuration
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Allowed media file types (images and videos)
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".flv", ".wmv", ".m4v", ".3gp"}
ALLOWED_MEDIA_EXTENSIONS = ALLOWED_IMAGE_EXTENSIONS | ALLOWED_VIDEO_EXTENSIONS

# Allowed audio/voice file types
ALLOWED_AUDIO_EXTENSIONS = {".mp3", ".m4a", ".wav", ".ogg", ".aac", ".amr", ".3gp", ".opus", ".flac", ".wma"}

# File size limits
MAX_MEDIA_SIZE = 50 * 1024 * 1024  # 50MB for media
MAX_FILE_SIZE = 100 * 1024 * 1024  # 100MB for files
MAX_VOICE_SIZE = 10 * 1024 * 1024  # 10MB for voice recordings

def is_valid_media_file(filename: str) -> bool:
    """Check if file is a valid image or video"""
    if not filename:
        return False
    ext = os.path.splitext(filename.lower())[1]
    return ext in ALLOWED_MEDIA_EXTENSIONS

@router.post("/starMessage", tags=["Starred Messages"])
async def star_message(
    request: StarMessageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # Check if message exists
    message = db.query(Message).filter(Message.id == request.messageId).first()
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")
    
    # Check if already starred
    existing = db.query(StarredMessage).filter(
        StarredMessage.user_id == current_user.id,
        StarredMessage.message_id == request.messageId
    ).first()
    
    if existing:
        return {"message": "Message already starred"}
    
    new_star = StarredMessage(user_id=current_user.id, message_id=request.messageId)
    db.add(new_star)
    db.commit()
    return {"message": "Message starred successfully"}

@router.post("/unstarMessage", tags=["Starred Messages"])
async def unstar_message(
    request: StarMessageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    star = db.query(StarredMessage).filter(
        StarredMessage.user_id == current_user.id,
        StarredMessage.message_id == request.messageId
    ).first()
    
    if not star:
        raise HTTPException(status_code=404, detail="Starred message not found")
    
    db.delete(star)
    db.commit()
    return {"message": "Message unstarred successfully"}

@router.get("/getStarredMessages", response_model=GetStarredMessagesResponse, tags=["Starred Messages"])
async def get_starred_messages(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    starred = db.query(StarredMessage).filter(StarredMessage.user_id == current_user.id).all()
    
    message_responses = []
    for star in starred:
        msg = star.message
        # We need to format the message response similar to how it's done in get_chats
        # For simplicity, let's just use the MessageResponse schema
        
        # Get sender details
        sender_user = db.query(User).filter(User.id == msg.sender_id).first()
        
        # Get file information if any
        file_data = None
        file_obj = db.query(MessageFile).filter(MessageFile.message_id == msg.id).first()
        if file_obj:
            file_data = MessageFileResponse(
                id=file_obj.id,
                message_id=file_obj.message_id,
                file_path=file_obj.file_path,
                file_name=file_obj.file_name,
                file_type=file_obj.file_type,
                file_size=file_obj.file_size,
                mime_type=file_obj.mime_type,
                thumbnail_path=file_obj.thumbnail_path,
                is_seen=file_obj.is_seen,
                seen_at=to_ist(file_obj.seen_at),
                created_at=to_ist(file_obj.created_at)
            )

        message_responses.append(StarredMessageResponse(
            id=star.id,
            message=MessageResponse(
                id=msg.id,
                sender_id=msg.sender_id,
                sender_name=sender_user.name if sender_user else None,
                sender_mobile=safe_mobile(sender_user.mobile) if sender_user else None,
                sender_image=sender_user.profile_picture if sender_user else None,
                receiver_id=msg.receiver_id,
                content=msg.content,
                message_type=msg.message_type,
                is_read=msg.is_read,
                is_edited=msg.is_edited if msg.is_edited else False,
                edited_at=to_ist(msg.edited_at) if msg.edited_at else None,
                created_at=to_ist(msg.created_at),
                disappearing_duration=msg.disappearing_duration,
                is_starred=True,
                file=file_data
            ),
            created_at=to_ist(star.created_at)
        ))
    
    return GetStarredMessagesResponse(messages=message_responses, total=len(message_responses))

@router.post("/markAllAsRead", tags=["Chat"])
async def mark_all_as_read(
    request: MarkAllAsReadRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if request.chatId:
        # Mark all messages in this chat as read by current user
        db.query(Message).filter(
            Message.chat_id == request.chatId,
            Message.receiver_id == current_user.id,
            Message.is_read == False
        ).update({"is_read": True}, synchronize_session=False)
        
        # Notify user via WebSocket
        await manager.send_to_user({
            "type": "unread_count_update",
            "chat_id": request.chatId,
            "unread_count": 0
        }, current_user.id)

    elif request.chat_mobile:
        # Mark all messages from this mobile as read
        other_user = db.query(User).filter(User.mobile == str(request.chat_mobile)).first()
        if other_user:
            db.query(Message).filter(
                Message.sender_id == other_user.id,
                Message.receiver_id == current_user.id,
                Message.is_read == False
            ).update({"is_read": True}, synchronize_session=False)
            
            # Notify user via WebSocket
            await manager.send_to_user({
                "type": "unread_count_update",
                "chat_mobile": request.chat_mobile,
                "unread_count": 0
            }, current_user.id)

    elif request.groupId:
        # Security: Ensure current user is a member of the group
        membership = db.query(GroupMember).filter(
            GroupMember.group_id == request.groupId,
            GroupMember.user_id == current_user.id,
            GroupMember.is_removed == False
        ).first()

        if membership:
            # Mark all messages in this group as read by current user
            unread_query = db.query(Message.id).filter(
                Message.group_id == request.groupId,
                Message.sender_id != current_user.id,
                Message.is_deleted == False,
                Message.created_at >= membership.joined_at,
                ~exists().where(
                    and_(
                        MessageRead.message_id == Message.id,
                        MessageRead.user_id == current_user.id
                    )
                )
            )
            
            # also respect cleared_at if set
            if membership.cleared_at:
                unread_query = unread_query.filter(Message.created_at > membership.cleared_at)
            
            unread_message_ids = [m_id for (m_id,) in unread_query.all()]
            
            if unread_message_ids:
                mappings = [
                    {"message_id": m_id, "user_id": current_user.id}
                    for m_id in unread_message_ids
                ]
                db.bulk_insert_mappings(MessageRead, mappings)
                
                # Notify user via WebSocket for unread count update
                await manager.send_to_user({
                    "type": "unread_count_update",
                    "group_id": request.groupId,
                    "unread_count": 0
                }, current_user.id)

    else:
        # Global Mark all as read
        db.query(Message).filter(
            Message.receiver_id == current_user.id,
            Message.is_read == False,
            Message.is_deleted == False
        ).update({"is_read": True}, synchronize_session=False)
            
        # Groups
        my_groups = db.query(GroupMember).filter(
            GroupMember.user_id == current_user.id,
            GroupMember.is_removed == False
        ).all()
        
        for gm in my_groups:
            unread_query = db.query(Message.id).filter(
                Message.group_id == gm.group_id,
                Message.sender_id != current_user.id,
                Message.is_deleted == False,
                Message.created_at >= gm.joined_at,
                ~exists().where(
                    and_(
                        MessageRead.message_id == Message.id,
                        MessageRead.user_id == current_user.id
                    )
                )
            )
            
            if gm.cleared_at:
                unread_query = unread_query.filter(Message.created_at > gm.cleared_at)
            
            unread_message_ids = [m_id for (m_id,) in unread_query.all()]
            if unread_message_ids:
                mappings = [
                    {"message_id": m_id, "user_id": current_user.id}
                    for m_id in unread_message_ids
                ]
                db.bulk_insert_mappings(MessageRead, mappings)
                
                await manager.send_to_user({
                    "type": "unread_count_update",
                    "group_id": gm.group_id,
                    "unread_count": 0
                }, current_user.id)
    db.commit()
    return {"message": "All messages marked as read"}

def get_media_type(filename: str) -> str:
    """Determine if file is image or video"""
    if not filename:
        return "image"
    ext = os.path.splitext(filename.lower())[1]
    if ext in ALLOWED_IMAGE_EXTENSIONS:
        return "image"
    elif ext in ALLOWED_VIDEO_EXTENSIONS:
        return "video"
    return "image"  # Default

def is_valid_audio_file(filename: str) -> bool:
    """Check if file is a valid audio/voice file"""
    if not filename:
        return False
    ext = os.path.splitext(filename.lower())[1]
    return ext in ALLOWED_AUDIO_EXTENSIONS

def generate_blurred_thumbnail(file_path: str, file_type: str, output_path: str, max_size: int = 200, quality: int = 60) -> bool:
    """
    Generate a small blurred thumbnail for images and videos.
    
    Args:
        file_path: Path to the original file
        file_type: Type of file ('image' or 'video')
        output_path: Path where thumbnail should be saved
        max_size: Maximum width/height for thumbnail (default: 200px)
        quality: JPEG quality (1-100, default: 60 for smaller size)
    
    Returns:
        bool: True if thumbnail was generated successfully, False otherwise
    """
    try:
        if Image is None or ImageFilter is None:
            return False
            
        if file_type == "image":
            # Open image
            img = Image.open(file_path)
            
            # Convert to RGB if necessary (for formats like PNG with transparency)
            if img.mode in ('RGBA', 'LA', 'P'):
                # Create white background
                background = Image.new('RGB', img.size, (255, 255, 255))
                if img.mode == 'P':
                    img = img.convert('RGBA')
                background.paste(img, mask=img.split()[-1] if img.mode == 'RGBA' else None)
                img = background
            elif img.mode != 'RGB':
                img = img.convert('RGB')
            
            # Calculate thumbnail size maintaining aspect ratio
            img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
            
            # Apply blur filter
            blurred = img.filter(ImageFilter.GaussianBlur(radius=5))
            
            # Save as JPEG with low quality for tiny size
            blurred.save(output_path, 'JPEG', quality=quality, optimize=True)
            
        elif file_type == "video":
            if cv2 is None:
                return False
                
            # Open video file
            cap = cv2.VideoCapture(file_path)
            
            if not cap.isOpened():
                return False
            
            # Get first frame
            ret, frame = cap.read()
            cap.release()
            
            if not ret:
                return False
            
            # Convert BGR to RGB
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            
            # Convert to PIL Image
            img = Image.fromarray(frame_rgb)
            
            # Calculate thumbnail size maintaining aspect ratio
            img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
            
            # Apply blur filter
            blurred = img.filter(ImageFilter.GaussianBlur(radius=5))
            
            # Save as JPEG with low quality for tiny size
            blurred.save(output_path, 'JPEG', quality=quality, optimize=True)
        
        return True
    except Exception as e:
        print(f"Error generating thumbnail: {str(e)}")
        return False

@router.post("/setDisappearingMessages", tags=["Settings"])
async def set_disappearing_messages(
    request: SetDisappearingMessagesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Set Disappearing Messages Duration for a Chat or Group
    
    Durations:
    - 0: Disabled
    - 86400: 24 Hours
    - 604800: 7 Days
    - 2592000: 30 Days
    
    For P2P (user) chats, either participant can change this setting.
    For groups, only admins can change this setting.
    """
    if request.type == "user":
        chat = db.query(Chat).filter(Chat.id == request.id).first()
        if not chat:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chat not found"
            )
        if chat.user1_id != current_user.id and chat.user2_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not a participant in this chat"
            )
        # Handle boolean duration
        duration = request.duration
        if isinstance(duration, bool):
            duration = 0 if duration is False else 1
            
        chat.disappearing_duration = duration
        
        # Broadcast setting change via WebSocket to both users
        update_data = {
            "type": "disappearing_messages_update",
            "id": chat.id,
            "receiver_type": "user",
            "duration": request.duration,
            "updated_by": current_user.id
        }
        await manager.send_to_user(update_data, chat.user1_id)
        await manager.send_to_user(update_data, chat.user2_id)

    elif request.type == "group":
        group = db.query(Group).filter(Group.id == request.id).first()
        if not group:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Group not found"
            )
        # Check if current user is an admin of the group
        membership = db.query(GroupMember).filter(
            GroupMember.group_id == request.id,
            GroupMember.user_id == current_user.id,
            GroupMember.is_admin == True,
            GroupMember.is_removed == False
        ).first()
        
        if not membership:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only group admins can change disappearing message settings"
            )
        
        # Handle boolean duration
        duration = request.duration
        if isinstance(duration, bool):
            duration = 0 if duration is False else 1
            
        group.disappearing_duration = duration
        
        # Broadcast setting change via WebSocket to all group members
        members = db.query(GroupMember).filter(
            GroupMember.group_id == request.id,
            GroupMember.is_removed == False
        ).all()
        
        update_data = {
            "type": "disappearing_messages_update",
            "id": group.id,
            "receiver_type": "group",
            "duration": request.duration,
            "updated_by": current_user.id
        }
        for member in members:
            await manager.send_to_user(update_data, member.user_id)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid type. Supported values: 'user', 'group'"
        )
    
    db.commit()
    return {"message": "Disappearing messages setting updated successfully", "duration": request.duration}

@router.post("/createChat", response_model=CreateChatResponse)
async def create_chat(
    request: CreateChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Create a New Chat Between Two Users
    
    Creates a new one-on-one chat between the authenticated user and another user.
    If a chat already exists between these users, returns the existing chat information.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `userId` (int): ID of the user to create chat with
    
    **Response:**
    - `chat_id` (int): Unique chat ID
    - `user1_id` (int): ID of first user (current user)
    - `user2_id` (int): ID of second user
    - `message` (str): Status message
    
    **Example Request:**
    ```json
    {
        "userId": 5
    }
    ```
    
    **Example Response:**
    ```json
    {
        "chat_id": 12,
        "user1_id": 3,
        "user2_id": 5,
        "message": "Chat created successfully"
    }
    ```
    
    **Error Responses:**
    - `400`: Cannot create chat with yourself
    - `404`: User not found
    
    **Note:** Chat is automatically created when sending first message via `/sendMessage`
    """
    if request.userId == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot create chat with yourself"
        )
    
    # Check if other user exists
    other_user = db.query(User).filter(User.id == request.userId).first()
    if not other_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Check if chat already exists
    existing_chat = db.query(Chat).filter(
        or_(
            and_(Chat.user1_id == current_user.id, Chat.user2_id == request.userId),
            and_(Chat.user1_id == request.userId, Chat.user2_id == current_user.id)
        )
    ).first()
    
    if existing_chat:
        if existing_chat.user1_id == current_user.id:
            existing_chat.deleted_by_user1 = False
        else:
            existing_chat.deleted_by_user2 = False
        db.commit()
        return CreateChatResponse(
            chat_id=existing_chat.id,
            user1_id=existing_chat.user1_id,
            user2_id=existing_chat.user2_id,
            message="Chat already exists"
        )
    
    # Create new chat
    new_chat = Chat(
        user1_id=current_user.id,
        user2_id=request.userId
    )
    db.add(new_chat)
    db.commit()
    db.refresh(new_chat)
    
    return CreateChatResponse(
        chat_id=new_chat.id,
        user1_id=new_chat.user1_id,
        user2_id=new_chat.user2_id,
        message="Chat created successfully"
    )

@router.post("/getChats", response_model=GetChatsResponse)
async def get_chats(
    request: GetChatsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get Chat Messages Between Two Users (Paginated)
    
    Retrieves messages from a chat between two users with pagination support.
    Returns 50 messages per page, ordered from newest to oldest (reversed for display).
    Only non-deleted messages are returned.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `senderId` (int): ID of first user (usually current user)
    - `receiverId` (int): ID of second user
    - `page` (int): Page number (default: 1)
    - `role_id` (int, optional): Role ID filter (not currently used)
    
    **Response:**
    - `messages` (array): List of message objects
      - `id` (int): Message ID
      - `sender_id` (int): ID of message sender
      - `receiver_id` (int): ID of message receiver
      - `content` (str): Message content
      - `message_type` (str): Type of message (text, image, file, etc.)
      - `is_read` (bool): Whether message has been read
      - `created_at` (datetime): Message creation timestamp
    - `total` (int): Total number of messages in chat
    - `page` (int): Current page number
    
    **Example Request:**
    ```json
    {
        "senderId": 3,
        "receiverId": 5,
        "page": 1
    }
    ```
    
    **Example Response:**
    ```json
    {
        "messages": [
            {
                "id": 456,
                "sender_id": 3,
                "receiver_id": 5,
                "content": "Hello!",
                "message_type": "text",
                "is_read": true,
                "created_at": "2024-01-01T12:00:00"
            }
        ],
        "total": 1,
        "page": 1
    }
    ```
    
    **Note:** 
    - Returns empty array if no chat exists between users
    - Messages are sorted oldest first for display
    - Page size is fixed at 50 messages
    """
    # Find chat between users
    chat = db.query(Chat).filter(
        or_(
            and_(Chat.user1_id == request.senderId, Chat.user2_id == request.receiverId),
            and_(Chat.user1_id == request.receiverId, Chat.user2_id == request.senderId)
        )
    ).first()
    
    if not chat:
        return GetChatsResponse(messages=[], total=0, page=request.page)
    
    # Get messages with pagination
    page_size = 50
    offset = (request.page - 1) * page_size
    
    messages = db.query(Message).filter(
        Message.chat_id == chat.id,
        Message.is_deleted == False,
        not_(
            or_(
                and_(Message.sender_id == current_user.id, Message.deleted_by_sender == True),
                and_(Message.receiver_id == current_user.id, Message.deleted_by_receiver == True)
            )
        ),
        or_(
            Message.disappearing_duration == 0,
            Message.created_at + text("disappearing_duration * interval '1 second'") > func.now()
        )
    ).order_by(desc(Message.created_at)).offset(offset).limit(page_size).all()
    
    total = db.query(Message).filter(
        Message.chat_id == chat.id,
        Message.is_deleted == False,
        not_(
            or_(
                and_(Message.sender_id == current_user.id, Message.deleted_by_sender == True),
                and_(Message.receiver_id == current_user.id, Message.deleted_by_receiver == True)
            )
        ),
        or_(
            Message.disappearing_duration == 0,
            Message.created_at + text("disappearing_duration * interval '1 second'") > func.now()
        )
    ).count()
    
    # Collect sender details
    user_ids = {msg.sender_id for msg in messages}
    users = {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()}

    # Get all media files for media messages in one query
    message_ids = [msg.id for msg in messages if msg.message_type in ["media", "image", "video", "file", "voice"]]
    media_files = {}
    if message_ids:
        files = db.query(MessageFile).filter(MessageFile.message_id.in_(message_ids)).all()
        for file in files:
            if file.message_id not in media_files:
                media_files[file.message_id] = []
            media_files[file.message_id].append(file)

    # Get starred messages for the current user
    starred_msg_ids = set()
    if messages:
        starred_msgs = db.query(StarredMessage.message_id).filter(
            StarredMessage.user_id == current_user.id,
            StarredMessage.message_id.in_([m.id for m in messages])
        ).all()
        starred_msg_ids = {sm[0] for sm in starred_msgs}

    message_responses = []
    for msg in messages:  # Newest first (descending order)
        sender_user = users.get(msg.sender_id)
        
        # Get file information if message type is media
        file_data = None
        if msg.message_type in ["media", "image", "video", "file", "voice"] and msg.id in media_files:
            file_obj = media_files[msg.id][0] if media_files[msg.id] else None
            if file_obj:
                file_data = MessageFileResponse(
                    id=file_obj.id,
                    message_id=file_obj.message_id,
                    file_path=file_obj.file_path,
                    file_name=file_obj.file_name,
                    file_type=file_obj.file_type,
                    file_size=file_obj.file_size,
                    mime_type=file_obj.mime_type,
                    thumbnail_path=file_obj.thumbnail_path,
                    is_seen=file_obj.is_seen,
                    seen_at=to_ist(file_obj.seen_at),
                    created_at=to_ist(file_obj.created_at)
                )

        message_responses.append(MessageResponse(
            id=msg.id,
            sender_id=msg.sender_id,
            sender_name=sender_user.name if sender_user else None,
            sender_mobile=safe_mobile(sender_user.mobile) if sender_user else None,
            sender_image=sender_user.profile_picture if sender_user else None,
            receiver_id=msg.receiver_id,
            content=msg.content,
            message_type=msg.message_type,
            is_read=msg.is_read,
            is_edited=msg.is_edited if msg.is_edited else False,
            edited_at=to_ist(msg.edited_at) if msg.edited_at else None,
            created_at=to_ist(msg.created_at),
            disappearing_duration=msg.disappearing_duration,
            is_starred=msg.id in starred_msg_ids,
            file=file_data
        ))
    
    return GetChatsResponse(
        messages=message_responses,
        total=total,
        page=request.page
    )

@router.post("/getChatsByMobile", response_model=GetChatsByMobileResponse)
async def get_chats_by_mobile(
    request: GetChatsByMobileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get Chat Messages Between Authenticated User and User by Mobile Number
    
    Retrieves messages from a chat between the authenticated user and another user 
    identified by their mobile number. Returns paginated messages (50 per page), 
    ordered from newest to oldest (reversed for display). Only non-deleted messages are returned.
    Response includes phone numbers instead of user IDs.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `mobile` (int): Mobile number of the other user (10 digits, without country code)
    - `page` (int, optional): Page number (default: 1)
    
    **Response:**
    - `messages` (array): List of message objects
      - `id` (int): Message ID
      - `sender_id` (int): ID of message sender
      - `receiver_id` (int, nullable): ID of message receiver
      - `content` (str): Message content (caption for media messages)
      - `message_type` (str): Type of message (text, media, etc.)
      - `is_read` (bool): Whether message has been read
      - `created_at` (datetime): Message creation timestamp
      - `file` (object, optional): File information included when `message_type` is "media"
        - `id` (int): File ID
        - `message_id` (int): Associated message ID
        - `file_path` (str): Path to the file
        - `file_name` (str): Original filename
        - `file_type` (str): Actual subtype ("image", "video", or "file")
        - `file_size` (int): File size in bytes
        - `mime_type` (str, nullable): MIME type
        - `thumbnail_path` (str, nullable): Path to blurred thumbnail (for images/videos)
        - `is_seen` (bool): Whether file has been viewed
        - `seen_at` (datetime, nullable): Timestamp when file was seen
        - `created_at` (datetime): File creation timestamp
    - `total` (int): Total number of messages in chat
    - `page` (int): Current page number
    
    **Example Request:**
    ```json
    {
        "mobile": 9876543210,
        "page": 1
    }
    ```
    
    **Example Response:**
    ```json
    {
        "messages": [
            {
                "id": 456,
                "sender_id": 3,
                "receiver_id": 5,
                "content": "Hello!",
                "message_type": "text",
                "is_read": true,
                "created_at": "2024-01-01T12:00:00",
                "file": null
            },
            {
                "id": 789,
                "sender_id": 3,
                "receiver_id": 5,
                "content": "Check this out!",
                "message_type": "media",
                "is_read": false,
                "created_at": "2024-01-01T12:05:00",
                "file": {
                    "id": 1,
                    "message_id": 789,
                    "file_path": "/uploads/media_3_abc123.jpg",
                    "file_name": "photo.jpg",
                    "file_type": "image",
                    "file_size": 1024000,
                    "mime_type": "image/jpeg",
                    "thumbnail_path": "/uploads/thumb_abc12345.jpg",
                    "is_seen": false,
                    "seen_at": null,
                    "created_at": "2024-01-01T12:05:00"
                }
            }
        ],
        "total": 2,
        "page": 1
    }
    ```
    
    **Error Responses:**
    - `404`: User with provided mobile number not found
    - `400`: Cannot get chat with yourself
    
    **Note:** 
    - Returns empty array if no chat exists between users
    - Messages are sorted oldest first for display
    - Page size is fixed at 50 messages
    - Uses mobile number instead of user ID for identification
    - Response includes phone numbers instead of user IDs
    """
    # Convert mobile to string for database query
    mobile_str = str(request.mobile)
    
    # Check if trying to get chat with self
    if mobile_str == current_user.mobile:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot get chat with yourself"
        )
    
    # Find user by mobile number
    other_user = db.query(User).filter(User.mobile == mobile_str).first()
    if not other_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User with provided mobile number not found"
        )
    
    # Find chat between users
    chat = db.query(Chat).filter(
        or_(
            and_(Chat.user1_id == current_user.id, Chat.user2_id == other_user.id),
            and_(Chat.user1_id == other_user.id, Chat.user2_id == current_user.id)
        )
    ).first()
    
    if not chat:
        return GetChatsByMobileResponse(messages=[], total=0, page=request.page)
    
    # Get messages with pagination
    page_size = 50
    offset = (request.page - 1) * page_size
    
    messages = db.query(Message).filter(
        Message.chat_id == chat.id,
        Message.is_deleted == False,
        not_(
            or_(
                and_(Message.sender_id == current_user.id, Message.deleted_by_sender == True),
                and_(Message.receiver_id == current_user.id, Message.deleted_by_receiver == True)
            )
        ),
        or_(
            Message.disappearing_duration == 0,
            Message.created_at + text("disappearing_duration * interval '1 second'") > func.now()
        )
    ).order_by(desc(Message.created_at)).offset(offset).limit(page_size).all()
    
    total = db.query(Message).filter(
        Message.chat_id == chat.id,
        Message.is_deleted == False,
        not_(
            or_(
                and_(Message.sender_id == current_user.id, Message.deleted_by_sender == True),
                and_(Message.receiver_id == current_user.id, Message.deleted_by_receiver == True)
            )
        ),
        or_(
            Message.disappearing_duration == 0,
            Message.created_at + text("disappearing_duration * interval '1 second'") > func.now()
        )
    ).count()
    
    # Get all sender and receiver users in one query for efficiency
    user_ids = set()
    message_ids = []
    for msg in messages:
        user_ids.add(msg.sender_id)
        if msg.receiver_id:
            user_ids.add(msg.receiver_id)
        if msg.message_type in ["media", "image", "video", "file", "voice"]:
            message_ids.append(msg.id)
    
    users = {user.id: user for user in db.query(User).filter(User.id.in_(user_ids)).all()}
    
    # Get all media files for media messages in one query
    media_files = {}
    if message_ids:
        files = db.query(MessageFile).filter(MessageFile.message_id.in_(message_ids)).all()
        for file in files:
            if file.message_id not in media_files:
                media_files[file.message_id] = []
            media_files[file.message_id].append(file)

    # Get starred messages for the current user
    starred_msg_ids = set()
    if messages:
        starred_msgs = db.query(StarredMessage.message_id).filter(
            StarredMessage.user_id == current_user.id,
            StarredMessage.message_id.in_([m.id for m in messages])
        ).all()
        starred_msg_ids = {sm[0] for sm in starred_msgs}
    
    message_responses = []
    for msg in messages:  # Newest first (descending order)
        sender_user = users.get(msg.sender_id)
        receiver_user = users.get(msg.receiver_id) if msg.receiver_id else None
        
        # Get file information if message type is media
        file_data = None
        if msg.message_type in ["media", "image", "video", "file", "voice"] and msg.id in media_files:
            # Get the first file (or you can return all files if needed)
            file_obj = media_files[msg.id][0] if media_files[msg.id] else None
            if file_obj:
                file_data = MessageFileResponse(
                    id=file_obj.id,
                    message_id=file_obj.message_id,
                    file_path=file_obj.file_path,
                    file_name=file_obj.file_name,
                    file_type=file_obj.file_type,
                    file_size=file_obj.file_size,
                    mime_type=file_obj.mime_type,
                    thumbnail_path=file_obj.thumbnail_path,
                    is_seen=file_obj.is_seen,
                    seen_at=to_ist(file_obj.seen_at),
                    created_at=to_ist(file_obj.created_at)
                )
        
        message_responses.append(MessageResponseWithMobile(
            id=msg.id,
            sender_id=msg.sender_id,
            sender_name=sender_user.name if sender_user else None,
            sender_mobile=safe_mobile(sender_user.mobile) if sender_user else None,
            sender_image=sender_user.profile_picture if sender_user else None,
            receiver_id=msg.receiver_id,
            content=msg.content,
            message_type=msg.message_type,
            is_read=msg.is_read,
            is_edited=msg.is_edited if msg.is_edited else False,
            edited_at=to_ist(msg.edited_at) if msg.edited_at else None,
            created_at=to_ist(msg.created_at),
            disappearing_duration=msg.disappearing_duration,
            is_starred=msg.id in starred_msg_ids,
            file=file_data
        ))
    
    # Reverse messages to return them in chronological order (oldest first) for UI display
    message_responses.reverse()
    
    return GetChatsByMobileResponse(
        messages=message_responses,
        total=total,
        page=request.page
    )


@router.post("/chatSharedContent", response_model=GetChatsByMobileResponse)
async def get_chat_shared_content(
    request: ChatSharedContentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get Shared Content (Media, Links, Docs) for a P2P Chat

    Returns messages filtered by content type (media, links, or docs) for a specific chat.
    Both participants of the chat can access this information.

    **Authentication:** Required (Bearer token)

    **Request Body:**
    - `chatId` (int, optional): ID of the chat
    - `userId` (int, optional): ID of the other user
    - `receiverMobile` (int, optional): Mobile number of the other user
    - `contentType` (str): One of "media", "links", "docs"
    - `page` (int, optional): Page number (default: 1, page size: 50)

    **Response:**
    - `messages` (array): List of filtered messages
    - `total` (int): Total count of matching items
    - `page` (int): Current page
    """
    chat_id = request.chatId
    
    # If chatId not provided, try to find chat by userId or receiverMobile
    if not chat_id:
        other_user_id = request.userId
        
        if not other_user_id and request.receiverMobile:
            other_user = db.query(User).filter(User.mobile == str(request.receiverMobile)).first()
            if not other_user:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="User with this mobile number not found"
                )
            other_user_id = other_user.id
            
        if not other_user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Either chatId, userId, or receiverMobile must be provided"
            )
            
        # Find chat between current user and other user
        chat = db.query(Chat).filter(
            or_(
                and_(Chat.user1_id == current_user.id, Chat.user2_id == other_user_id),
                and_(Chat.user1_id == other_user_id, Chat.user2_id == current_user.id)
            )
        ).first()
        
        if not chat:
             # No chat exists, so no shared content
             return GetChatsByMobileResponse(messages=[], total=0, page=request.page)
        
        chat_id = chat.id
    else:
        # Verify chat exists if chatId was provided
        chat = db.query(Chat).filter(Chat.id == chat_id).first()
        if not chat:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chat not found"
            )
        
        # Verify user is a participant
        if chat.user1_id != current_user.id and chat.user2_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not a participant in this chat"
            )

    # Base query for messages
    query = db.query(Message).filter(
        Message.chat_id == chat_id,
        Message.is_deleted == False,
        not_(
            or_(
                and_(Message.sender_id == current_user.id, Message.deleted_by_sender == True),
                and_(Message.receiver_id == current_user.id, Message.deleted_by_receiver == True)
            )
        )
    )

    # Apply category filtering
    if request.contentType == "media":
        query = query.join(MessageFile).filter(
            MessageFile.file_type.in_(["image", "video"])
        )
    elif request.contentType == "docs":
        query = query.join(MessageFile).filter(
            MessageFile.file_type == "file"
        )
    elif request.contentType == "links":
        # Match messages containing http:// or https://
        query = query.filter(
            or_(
                Message.content.like("%http://%"),
                Message.content.like("%https://%")
            )
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid contentType. Use 'media', 'links', or 'docs'."
        )

    # Apply disappearing messages filter
    query = query.filter(
        or_(
            Message.disappearing_duration == 0,
            Message.created_at + text("disappearing_duration * interval '1 second'") > func.now()
        )
    )

    # Pagination
    page_size = 50
    offset = (request.page - 1) * page_size
    
    total = query.distinct().count()
    messages = query.distinct().order_by(desc(Message.created_at)).offset(offset).limit(page_size).all()

    # Prepare response
    user_ids = {msg.sender_id for msg in messages}
    users = {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()}
    
    message_ids = [msg.id for msg in messages]
    media_files = {}
    if message_ids:
        files = db.query(MessageFile).filter(MessageFile.message_id.in_(message_ids)).all()
        for file in files:
            if file.message_id not in media_files:
                media_files[file.message_id] = []
            media_files[file.message_id].append(file)

    # Get starred messages for the current user
    starred_msg_ids = set()
    if messages:
        starred_msgs = db.query(StarredMessage.message_id).filter(
            StarredMessage.user_id == current_user.id,
            StarredMessage.message_id.in_([m.id for m in messages])
        ).all()
        starred_msg_ids = {sm[0] for sm in starred_msgs}

    message_responses = []
    for msg in messages:
        sender_user = users.get(msg.sender_id)
        
        file_data = None
        if msg.id in media_files:
            file_obj = media_files[msg.id][0]
            file_data = MessageFileResponse(
                id=file_obj.id,
                message_id=file_obj.message_id,
                file_path=file_obj.file_path,
                file_name=file_obj.file_name,
                file_type=file_obj.file_type,
                file_size=file_obj.file_size,
                mime_type=file_obj.mime_type,
                thumbnail_path=file_obj.thumbnail_path,
                is_seen=file_obj.is_seen,
                seen_at=to_ist(file_obj.seen_at),
                created_at=to_ist(file_obj.created_at)
            )

        message_responses.append(MessageResponseWithMobile(
            id=msg.id,
            sender_id=msg.sender_id,
            sender_name=sender_user.name if sender_user else None,
            sender_mobile=safe_mobile(sender_user.mobile) if sender_user else None,
            sender_image=sender_user.profile_picture if sender_user else None,
            receiver_id=msg.receiver_id,
            content=msg.content,
            message_type=msg.message_type,
            is_read=msg.is_read,
            is_edited=msg.is_edited if msg.is_edited else False,
            edited_at=to_ist(msg.edited_at) if msg.edited_at else None,
            created_at=to_ist(msg.created_at),
            disappearing_duration=msg.disappearing_duration,
            is_starred=msg.id in starred_msg_ids,
            file=file_data,
            reply_to_id=msg.reply_to_id
        ))

    return GetChatsByMobileResponse(
        messages=message_responses,
        total=total,
        page=request.page
    )


@router.post("/getChatsByGroupId", response_model=GetChatsByMobileResponse, tags=["Group"])
async def get_chats_by_group_id(
    request: GetChatsByGroupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Get Group Chat Messages by Group ID (Paginated)
    
    Returns messages for a specific group, ordered oldest-first for display, with the same
    structure as the one-to-one `/getChatsByMobile` API (including `file` for media).
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `groupId` (int): ID of the group
    - `page` (int, optional): Page number (default: 1, page size: 50)
    
    **Response:**
    - `messages` (array): List of message objects
      - `id` (int): Message ID
      - `sender_id` (int): ID of message sender
      - `receiver_id` (int, nullable): Always `null` for group messages
      - `content` (str): Message content (caption for media messages)
      - `message_type` (str): Type of message (text, media, etc.)
      - `is_read` (bool): Whether message has been read
      - `created_at` (datetime, IST): Message creation timestamp
      - `file` (object, optional): File information included when `message_type` is "media"
        - Same structure as in `/getChatsByMobile` (`MessageFileResponse`)
    - `total` (int): Total number of messages in group
    - `page` (int): Current page number
    
    **Error Responses:**
    - `404`: Group not found
    - `403`: User is not a member of the group
    """
    group = db.query(Group).filter(Group.id == request.groupId).first()
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )
    
    # Ensure current user is a member of this group
    membership = (
        db.query(GroupMember)
        .filter(
            GroupMember.group_id == request.groupId,
            GroupMember.user_id == current_user.id,
            GroupMember.is_removed == False,
        )
        .first()
    )
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this group",
        )
    
    # Pagination
    page_size = 50
    offset = (request.page - 1) * page_size
    
    # Fetch group messages
    message_filter = [
        Message.group_id == request.groupId,
        Message.is_deleted == False,
        not_(and_(Message.sender_id == current_user.id, Message.deleted_by_sender == True)),
        not_(exists().where(and_(DeletedGroupMessage.message_id == Message.id, DeletedGroupMessage.user_id == current_user.id))),
        or_(
            Message.disappearing_duration == 0,
            Message.created_at + text("disappearing_duration * interval '1 second'") > func.now()
        )
    ]
    
    if membership.cleared_at:
        message_filter.append(Message.created_at > membership.cleared_at)

    messages = (
        db.query(Message)
        .filter(*message_filter)
        .order_by(desc(Message.created_at))
        .offset(offset)
        .limit(page_size)
        .all()
    )
    
    total = (
        db.query(Message)
        .filter(*message_filter)
        .count()
    )
    
    if not messages:
        return GetChatsByMobileResponse(messages=[], total=0, page=request.page)
    
    # Collect user and media file info similar to /getChatsByMobile
    user_ids = {m.sender_id for m in messages}
    message_ids = [m.id for m in messages if m.message_type in ["media", "image", "video", "file", "voice"]]
    
    users = {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()}
    
    media_files: dict[int, list[MessageFile]] = {}
    if message_ids:
        files = db.query(MessageFile).filter(MessageFile.message_id.in_(message_ids)).all()
        for f in files:
            media_files.setdefault(f.message_id, []).append(f)

    # Get starred messages for the current user
    starred_msg_ids = set()
    if messages:
        starred_msgs = db.query(StarredMessage.message_id).filter(
            StarredMessage.user_id == current_user.id,
            StarredMessage.message_id.in_([m.id for m in messages])
        ).all()
        starred_msg_ids = {sm[0] for sm in starred_msgs}
    
    message_responses: List[MessageResponseWithMobile] = []
    
    # Newest first (descending order)
    for msg in messages:
        sender_user = users.get(msg.sender_id)
        
        file_data: Optional[MessageFileResponse] = None
        if msg.message_type in ["media", "image", "video", "file", "voice"] and msg.id in media_files:
            file_obj = media_files[msg.id][0] if media_files[msg.id] else None
            if file_obj:
                file_data = MessageFileResponse(
                    id=file_obj.id,
                    message_id=file_obj.message_id,
                    file_path=file_obj.file_path,
                    file_name=file_obj.file_name,
                    file_type=file_obj.file_type,
                    file_size=file_obj.file_size,
                    mime_type=file_obj.mime_type,
                    thumbnail_path=file_obj.thumbnail_path,
                    is_seen=file_obj.is_seen,
                    seen_at=to_ist(file_obj.seen_at),
                    created_at=to_ist(file_obj.created_at),
                )
        
        message_responses.append(
            MessageResponseWithMobile(
                id=msg.id,
                sender_id=msg.sender_id,
                sender_name=sender_user.name if sender_user else None,
                sender_mobile=safe_mobile(sender_user.mobile) if sender_user else None,
                sender_image=sender_user.profile_picture if sender_user else None,
                receiver_id=None,  # group messages have no single receiver
                content=msg.content,
                message_type=msg.message_type,
                is_read=msg.is_read,
                is_edited=msg.is_edited if msg.is_edited else False,
                edited_at=to_ist(msg.edited_at) if msg.edited_at else None,
                created_at=to_ist(msg.created_at),
                disappearing_duration=msg.disappearing_duration,
                is_starred=msg.id in starred_msg_ids,
                file=file_data,
                reply_to_id=msg.reply_to_id
            )
        )
    
    # Reverse messages to return them in chronological order (oldest first) for UI display
    message_responses.reverse()
    
    return GetChatsByMobileResponse(
        messages=message_responses,
        total=total,
        page=request.page,
    )

@router.get("/chatList")
async def get_chat_list(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get List of All Chats for Current User
    
    Returns a list of all chats the authenticated user is involved in, sorted by most recent message.
    Each chat includes information about the other user, last message, and unread count.
    
    **Authentication:** Required (Bearer token)
    
    **Response:** Array of chat list items, each containing:
    - `id` (int): Chat ID
    - `user_id` (int): ID of the other user in the chat
    - `name` (str, nullable): Name of the other user
    - `mobile` (int): Mobile number of the other user
    - `profile_picture` (str, nullable): URL to the other user's profile picture
    - `last_message` (str, nullable): Content of the last message in chat
    - `last_message_time` (datetime, nullable): Timestamp of last message
    - `unread_count` (int): Number of unread messages for current user
    
    **Example Response:**
    ```json
    [
        {
            "id": 12,
            "user_id": 5,
            "name": "John Doe",
            "mobile": 9876543210,
            "profile_picture": "/uploads/profile_5_abc123.jpg",
            "last_message": "Hello!",
            "last_message_time": "2024-01-01T12:00:00",
            "unread_count": 2
        }
    ]
    ```
    
    **Note:**
    - Chats are sorted by last message time (most recent first)
    - Chats with no messages are included but sorted last
    - Unread count only includes messages where current user is the receiver
    """
    # Get all chats where user is involved
    chats = db.query(Chat).filter(
        or_(
            and_(Chat.user1_id == current_user.id, or_(Chat.deleted_by_user1 == False, Chat.deleted_by_user1 == None)),
            and_(Chat.user2_id == current_user.id, or_(Chat.deleted_by_user2 == False, Chat.deleted_by_user2 == None))
        )
    ).all()
    
    chat_list = []
    for chat in chats:
        # Get the other user
        other_user_id = chat.user2_id if chat.user1_id == current_user.id else chat.user1_id
        other_user = db.query(User).filter(User.id == other_user_id).first()
        
        if not other_user:
            continue
        
        # Get last message
        last_message = db.query(Message).filter(
            Message.chat_id == chat.id,
            Message.is_deleted == False,
            not_(
                or_(
                    and_(Message.sender_id == current_user.id, Message.deleted_by_sender == True),
                    and_(Message.receiver_id == current_user.id, Message.deleted_by_receiver == True)
                )
            ),
                or_(
                    Message.disappearing_duration == 0,
                    Message.created_at + text("INTERVAL '1 second' * messages.disappearing_duration") > func.now()
                )
            ).order_by(desc(Message.created_at)).first()
        
        # Get unread count
        unread_count = db.query(Message).filter(
            Message.chat_id == chat.id,
            Message.receiver_id == current_user.id,
            Message.is_read == False,
            Message.is_deleted == False,
            Message.deleted_by_receiver == False,
            or_(
                Message.disappearing_duration == 0,
                Message.created_at + text("INTERVAL '1 second' * messages.disappearing_duration") > func.now()
            )
        ).count()

        
        # Get contact name if exists
        contact = db.query(Contact).filter(
            Contact.user_id == current_user.id,
            Contact.contact_mobile == other_user.mobile
        ).first()
        display_name = contact.contact_name if contact and contact.contact_name else other_user.name
        
        last_message_text = last_message.content if last_message else None
        if last_message and not last_message_text:
            if last_message.message_type == "image":
                last_message_text = "[Image]"
            elif last_message.message_type == "video":
                last_message_text = "[Video]"
            elif last_message.message_type == "voice":
                last_message_text = "[Voice Message]"
            elif last_message.message_type == "file":
                last_message_text = "[File]"
            elif last_message.message_type == "media":
                last_message_text = "[Media]"
        
        chat_list.append(ChatListItem(
            id=chat.id,
            user_id=other_user_id,
            name=display_name,
            mobile=safe_mobile(other_user.mobile),
            profile_picture=other_user.profile_picture,
            about=other_user.about,
            last_message=last_message_text,
            last_message_time=to_ist(last_message.created_at) if last_message else None,
            unread_count=unread_count,
            disappearing_duration=chat.disappearing_duration,
            created_at=to_ist(chat.created_at)
        ))
    
    # Sort by last message time
    # Sort by the most recent activity (last message time or creation time)
    chat_list.sort(key=lambda x: x.last_message_time or x.created_at or to_ist(datetime.min), reverse=True)
    
    return chat_list

@router.post("/sendMessage", response_model=SendMessageResponse)
async def send_message(
    request: SendMessageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Send a Message to Another User
    
    Sends a message either to another user (one-to-one) using their mobile number or to a group.
    If no chat exists between the users, a new chat is automatically created. For group messages,
    the message is stored with `group_id` and no `receiver_id`. Messages are broadcast via WebSocket
    to the appropriate user(s) in real-time.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `receiverMobile` (int, required when `receiverType="user"`): Mobile number of the user receiving the message (10 digits, without country code)
    - `content` (str): Message content/text
    - `messageType` (str, optional): Type of message (default: "text")
      - Valid types: "text", "image", "file", etc.
    - `receiverType` (str, optional): "user" or "group" (default: "user")
    - `groupId` (int, optional): Group ID (required when `receiverType="group"`)
    
    **Response:**
    - `id` (int): Message ID
    - `sender_id` (int): ID of message sender (current user)
    - `receiver_id` (int, nullable): ID of message receiver (null for group messages)
    - `content` (str): Message content
    - `message_type` (str): Type of message
    - `created_at` (datetime): Message creation timestamp
    
    **Example Request:**
    ```json
    {
        "receiverMobile": 9876543210,
        "content": "Hello! How are you?",
        "messageType": "text"
    }
    ```
    
    **Example Response:**
    ```json
    {
        "id": 789,
        "sender_id": 3,
        "receiver_id": 5,
        "content": "Hello! How are you?",
        "message_type": "text",
        "created_at": "2024-01-01T12:00:00"
    }
    ```
    
    **Error Responses:**
    - `400`: Cannot send message to yourself, invalid receiverType, or missing receiverMobile/groupId
    - `403`: Sender is not a member of the target group
    - `404`: Receiver or group not found
    
    **Real-time Features:**
    - Message is automatically broadcast via WebSocket to receiver
    - Sender also receives confirmation via WebSocket
    - Chat is created automatically if it doesn't exist
    
    **Note:** Always use mobile number (phone number) to identify a user receiver, not user ID.
    """
    receiver = None
    receiver_id: Optional[int] = None
    group_id: Optional[int] = None
    receiver_type = (request.receiverType or "user").lower()

    if receiver_type == "user":
        if not request.receiverMobile:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="receiverMobile is required when receiverType is 'user'",
            )

        # Convert mobile to string for database query
        receiver_mobile_str = str(request.receiverMobile)

        # Check if trying to send to self
        if receiver_mobile_str == current_user.mobile:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot send message to yourself",
            )

        # Find receiver by mobile number
        receiver = db.query(User).filter(User.mobile == receiver_mobile_str).first()
        if not receiver:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Receiver not found",
            )

        receiver_id = receiver.id

        is_blocked = db.query(BlockedUser).filter(
            or_(
                and_(BlockedUser.blocker_id == current_user.id, BlockedUser.blocked_id == receiver_id),
                and_(BlockedUser.blocker_id == receiver_id, BlockedUser.blocked_id == current_user.id)
            )
        ).first()

        if is_blocked:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot send message to this user"
            )

        # Find or create chat
        chat = (
            db.query(Chat)
            .filter(
                or_(
                    and_(
                        Chat.user1_id == current_user.id,
                        Chat.user2_id == receiver_id,
                    ),
                    and_(
                        Chat.user1_id == receiver_id,
                        Chat.user2_id == current_user.id,
                    ),
                )
            )
            .first()
        )

        if not chat:
            # Create chat if it doesn't exist
            chat = Chat(user1_id=current_user.id, user2_id=receiver_id)
            db.add(chat)
            db.flush()
        else:
            chat.deleted_by_user1 = False
            chat.deleted_by_user2 = False

        # Create message for user
        if request.disappearing_duration is not None:
            # Handle boolean duration
            duration = request.disappearing_duration
            if isinstance(duration, bool):
                duration = 0 if duration is False else 1
            chat.disappearing_duration = duration
            # Broadcast update
            update_data = {
                "type": "disappearing_messages_update",
                "id": chat.id,
                "receiver_type": "user",
                "duration": request.disappearing_duration,
                "updated_by": current_user.id
            }
            await manager.send_to_user(update_data, chat.user1_id)
            await manager.send_to_user(update_data, chat.user2_id)

        message = Message(
            chat_id=chat.id,
            group_id=None,
            sender_id=current_user.id,
            receiver_id=receiver_id,
            content=request.content,
            message_type=request.messageType,
            disappearing_duration=chat.disappearing_duration,
            reply_to_id=request.replyToId,
            created_at=datetime.now(IST),
        )
        db.add(message)

    elif receiver_type == "group":
        if not request.groupId:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="groupId is required when receiverType is 'group'",
            )
        group_id = request.groupId
        group = db.query(Group).filter(Group.id == group_id).first()
        if not group:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Group not found",
            )
        # Ensure sender is a member of the group (and not removed)
        membership = (
            db.query(GroupMember)
            .filter(
                GroupMember.group_id == group_id,
                GroupMember.user_id == current_user.id,
                GroupMember.is_removed == False,
            )
            .first()
        )
        if not membership:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not a member of this group",
            )

        if request.disappearing_duration is not None and membership.is_admin:
            # Handle boolean duration
            duration = request.disappearing_duration
            if isinstance(duration, bool):
                duration = 0 if duration is False else 1
            group.disappearing_duration = duration
            # Broadcast update
            members = db.query(GroupMember).filter(
                GroupMember.group_id == group_id,
                GroupMember.is_removed == False
            ).all()
            update_data = {
                "type": "disappearing_messages_update",
                "id": group.id,
                "receiver_type": "group",
                "duration": request.disappearing_duration,
                "updated_by": current_user.id
            }
            for member in members:
                await manager.send_to_user(update_data, member.user_id)

        # Create group message (no chat_id, no receiver_id)
        message = Message(
            chat_id=None,
            group_id=group_id,
            sender_id=current_user.id,
            receiver_id=None,
            content=request.content,
            message_type=request.messageType,
            disappearing_duration=group.disappearing_duration,
            reply_to_id=request.replyToId,
            created_at=datetime.now(IST),
        )
        db.add(message)

    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid receiverType. Supported values: 'user', 'group'",
        )
    
    db.commit()
    db.refresh(message)
    
    # Get file information for WebSocket notification if message type is media
    file_data = None
    if message.message_type in ["media", "image", "video", "file", "voice"]:
        message_file = db.query(MessageFile).filter(MessageFile.message_id == message.id).first()
        if message_file:
            file_data = {
                "id": message_file.id,
                "message_id": message_file.message_id,
                "file_path": get_full_url(message_file.file_path),
                "file_name": message_file.file_name,
                "file_type": message_file.file_type,
                "file_size": message_file.file_size,
                "mime_type": message_file.mime_type,
                "thumbnail_path": get_full_url(message_file.thumbnail_path),
                "is_seen": message_file.is_seen,
                "seen_at": to_ist_isoformat(message_file.seen_at),
                "created_at": to_ist_isoformat(message_file.created_at)
            }
    
    # Broadcast message via WebSocket
    message_data = {
        "type": "new_message",
        "id": message.id,
        "chat_id": message.chat_id,
        "group_id": group_id if receiver_type == "group" else None,
        "receiver_type": receiver_type,
        "sender_id": message.sender_id,
        "sender_name": current_user.name,
        "sender_mobile": safe_mobile(current_user.mobile),
        "sender_image": get_full_url(current_user.profile_picture),
        "receiver_id": message.receiver_id,
        "content": message.content,
        "message_type": message.message_type,
        "is_read": message.is_read,
        "created_at": to_ist_isoformat(message.created_at),
        "disappearing_duration": message.disappearing_duration,
        "file": file_data,  # Include file data when message_type is "media"
        "reply_to_id": message.reply_to_id
    }
    
    if receiver_type == "user" and receiver_id:
        # Send to receiver
        await manager.send_to_user(message_data, receiver_id)
        # Send confirmation to sender
        await manager.send_to_user(message_data, current_user.id)
    elif receiver_type == "group" and group_id:
        # Broadcast to all active group members (including sender)
        members = db.query(GroupMember).filter(
            GroupMember.group_id == group_id,
            GroupMember.is_removed == False,
        ).all()
        
        import asyncio
        # Send concurrently to all offline/online users (manager handles offline check)
        await asyncio.gather(*(manager.send_to_user(message_data, m.user_id) for m in members))
    
    return SendMessageResponse(
        id=message.id,
        sender_id=message.sender_id,
        sender_name=current_user.name,
        sender_mobile=safe_mobile(current_user.mobile),
        sender_image=current_user.profile_picture,
        receiver_id=message.receiver_id,
        content=message.content,
        message_type=message.message_type,
        created_at=to_ist(message.created_at),
        disappearing_duration=message.disappearing_duration,
        reply_to_id=message.reply_to_id,
        chat_id=message.chat_id
    )

@router.post("/sendMediaMessage", response_model=SendMediaMessageResponse)
async def send_media_message(
    receiverMobile: Optional[int] = Form(None, description="Mobile number of the receiver (10 digits, required when receiverType is 'user' and messageId is null)"),
    file: UploadFile = File(..., description="Image or video file to send"),
    messageId: Optional[int] = Form(None, description="Optional message ID to attach file to existing message"),
    caption: Optional[str] = Form(None, description="Optional caption/text for the media"),
    receiverType: str = Form("user", description="Receiver type: 'user' or 'group'"),
    groupId: Optional[int] = Form(None, description="Group ID when receiverType is 'group' (required if messageId is null)"),
    replyToId: Optional[int] = Form(None, description="Optional message ID to reply to"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Send a Media Message (Image or Video)
    
    Sends an image or video message to either another user or a group. The file is uploaded and stored 
    in the uploads directory. File metadata is stored in the `message_files` table, and caption 
    (if provided) is stored in the `messages` table `content` field.
    
    If `messageId` is provided, the file is attached to that existing message (user or group). 
    If `messageId` is null, a new message is created. For user messages, if no chat exists between 
    the users, a new chat is automatically created. The message is saved to the database and 
    broadcast via WebSocket to the appropriate user(s) in real-time.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body (multipart/form-data):**
    - `receiverMobile` (int, required if messageId is null and receiverType="user"): Mobile number of the receiver (10 digits)
    - `file` (file, required): Image or video file
      - **Allowed image formats:** jpg, jpeg, png, gif, webp, bmp
      - **Allowed video formats:** mp4, avi, mov, mkv, webm, flv, wmv, m4v, 3gp
      - **Maximum size:** 50MB
    - `messageId` (int, optional): Message ID to attach file to existing message. If null, creates new message.
    - `caption` (str, optional): Caption/text stored in messages.content field
    - `receiverType` (str, optional): "user" or "group" (default: "user")
    - `groupId` (int, optional): Group ID (required when receiverType="group" and messageId is null)
    
    **Response:**
    - `id` (int): Message ID
    - `sender_id` (int): ID of message sender
    - `receiver_id` (int, nullable): ID of message receiver (null for group messages)
    - `content` (str): Caption text (if provided)
    - `message_type` (str): Type of message (always "media" for images and videos)
      - Note: The actual subtype (image/video) is stored in `file.file_type`
    - `created_at` (datetime): Message creation timestamp
    - `file` (object): File information from message_files table
    
    **Example Request (multipart/form-data) - New Message:**
    ```
    receiverMobile: 9876543210
    file: [image or video file]
    caption: "Check this out!"
    ```
    
    **Example Request (multipart/form-data) - Attach to Existing:**
    ```
    messageId: 789
    file: [image or video file]
    caption: "Another photo"
    ```
    
    **Example Response:**
    ```json
    {
        "id": 789,
        "sender_id": 3,
        "receiver_id": 5,
        "content": "Check this out!",
        "message_type": "media",
        "created_at": "2024-01-01T12:00:00",
        "file": {
            "id": 1,
            "message_id": 789,
            "file_path": "/uploads/media_3_abc123.jpg",
            "file_name": "photo.jpg",
            "file_type": "image",
            "file_size": 1024000,
            "mime_type": "image/jpeg",
            "thumbnail_path": "/uploads/thumb_abc12345.jpg",
            "is_seen": false,
            "seen_at": null,
            "created_at": "2024-01-01T12:00:00"
        }
    }
    ```
    
    **Error Responses:**
    - `400`: Cannot send message to yourself, invalid file type, file too large, invalid receiverType, or invalid/missing receiverMobile/groupId
    - `403`: Sender is not a member of the target group
    - `404`: Receiver, group, or message not found
    
    **Note:** 
    - Only images and videos are allowed in this endpoint
    - For other file types, use `/sendFileMessage` endpoint
    - If messageId is provided, receiverMobile is not required
    """
    # Validate file type
    if not file.filename or not is_valid_media_file(file.filename):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid file type. Allowed types: images ({', '.join(ALLOWED_IMAGE_EXTENSIONS)}) and videos ({', '.join(ALLOWED_VIDEO_EXTENSIONS)})"
        )
    
    # Read file content to check size
    file_content = await file.read()
    file_size = len(file_content)
    
    # Validate file size
    if file_size > MAX_MEDIA_SIZE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File too large. Maximum size is {MAX_MEDIA_SIZE / (1024*1024)}MB"
        )
    
    # Determine message type (image or video)
    file_type = get_media_type(file.filename)
    
    # Generate unique filename
    file_extension = os.path.splitext(file.filename)[1].lower()
    unique_filename = f"media_{current_user.id}_{uuid.uuid4().hex[:8]}{file_extension}"
    file_path = os.path.join(UPLOAD_DIR, unique_filename)
    
    # Save file
    with open(file_path, "wb") as buffer:
        buffer.write(file_content)
    
    # Generate blurred thumbnail for images and videos
    thumbnail_path = None
    if file_type in ["image", "video"]:
        thumbnail_filename = f"thumb_{uuid.uuid4().hex[:8]}.jpg"
        thumbnail_file_path = os.path.join(UPLOAD_DIR, thumbnail_filename)
        
        if generate_blurred_thumbnail(file_path, file_type, thumbnail_file_path):
            thumbnail_path = f"/uploads/{thumbnail_filename}"
    
    receiver = None
    receiver_id: Optional[int] = None
    group_id: Optional[int] = None
    r_type = (receiverType or "user").lower()
    
    # Handle messageId logic
    if messageId:
        # Attach file to existing message
        message = db.query(Message).filter(
            Message.id == messageId,
            Message.sender_id == current_user.id
        ).first()
        
        if not message:
            # Delete uploaded file if message not found
            try:
                os.remove(file_path)
            except:
                pass
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Message not found or you don't have permission to attach files to this message"
            )
        
        # Update caption if provided
        if caption:
            message.content = caption
            db.commit()
        
        receiver_id = message.receiver_id
        chat_id = message.chat_id
        group_id = message.group_id
    else:
        # Create new message
        if r_type == "user":
            if not receiverMobile:
                # Delete uploaded file if receiverMobile not provided
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="receiverMobile is required when receiverType is 'user' and messageId is not provided"
                )
            
            # Convert mobile to string for database query
            receiver_mobile_str = str(receiverMobile)
            
            # Check if trying to send to self
            if receiver_mobile_str == current_user.mobile:
                # Delete uploaded file
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot send message to yourself"
                )
            
            # Find receiver by mobile number
            receiver = db.query(User).filter(User.mobile == receiver_mobile_str).first()
            if not receiver:
                # Delete uploaded file if receiver not found
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Receiver not found"
                )
            
            receiver_id = receiver.id
            
            is_blocked = db.query(BlockedUser).filter(
                or_(
                    and_(BlockedUser.blocker_id == current_user.id, BlockedUser.blocked_id == receiver_id),
                    and_(BlockedUser.blocker_id == receiver_id, BlockedUser.blocked_id == current_user.id)
                )
            ).first()

            if is_blocked:
                if 'file_path' in locals() and os.path.exists(locals()['file_path']):
                    try:
                        os.remove(locals()['file_path'])
                    except Exception:
                        pass
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot send message to this user"
                )
            
            # Find or create chat
            chat = db.query(Chat).filter(
                or_(
                    and_(Chat.user1_id == current_user.id, Chat.user2_id == receiver_id),
                    and_(Chat.user1_id == receiver_id, Chat.user2_id == current_user.id)
                )
            ).first()
            
            if not chat:
                # Create chat if it doesn't exist
                chat = Chat(
                    user1_id=current_user.id,
                    user2_id=receiver_id
                )
                db.add(chat)
                db.flush()
                chat_id = chat.id
            else:
                chat.deleted_by_user1 = False
                chat.deleted_by_user2 = False
                chat_id = chat.id
            
            # Create message with caption
            message = Message(
                chat_id=chat_id,
                sender_id=current_user.id,
                receiver_id=receiver_id,
                content=caption or get_full_url(f"/uploads/{unique_filename}"),  # Store caption or file URL
                message_type=file_type,  # Use specific type (image/video)
                disappearing_duration=chat.disappearing_duration,
                reply_to_id=replyToId,
                created_at=datetime.now(IST),
            )
            db.add(message)
            db.flush()
        elif r_type == "group":
            if not groupId:
                # Delete uploaded file if groupId not provided
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="groupId is required when receiverType is 'group' and messageId is not provided"
                )
            group_id = groupId
            group = db.query(Group).filter(Group.id == group_id).first()
            if not group:
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Group not found"
                )
            # Ensure sender is member of group
            membership = db.query(GroupMember).filter(
                GroupMember.group_id == group_id,
                GroupMember.user_id == current_user.id,
                GroupMember.is_removed == False,
            ).first()
            if not membership:
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You are not a member of this group"
                )
            # Create group message with caption
            message = Message(
                chat_id=None,
                group_id=group_id,
                sender_id=current_user.id,
                receiver_id=None,
                content=caption or get_full_url(f"/uploads/{unique_filename}"),
                message_type=file_type,
                reply_to_id=replyToId,
                created_at=datetime.now(IST),
            )
            db.add(message)
            db.flush()
        else:
            try:
                os.remove(file_path)
            except:
                pass
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid receiverType. Supported values: 'user', 'group'"
            )
    
    # Create message_file record
    message_file = MessageFile(
        message_id=message.id,
        file_path=f"/uploads/{unique_filename}",
        file_name=file.filename,
        file_type=file_type,
        file_size=file_size,
        mime_type=file.content_type,
        thumbnail_path=thumbnail_path
    )
    db.add(message_file)
    db.commit()
    db.refresh(message)
    db.refresh(message_file)
    
    # Get receiver for WebSocket notification (user messages)
    if receiver_id:
        receiver = db.query(User).filter(User.id == receiver_id).first()
    
    # Get file information for WebSocket notification if message type is media
    file_data = None
    if message.message_type in ["media", "image", "video", "file", "voice"]:
        file_data = {
            "id": message_file.id,
            "message_id": message_file.message_id,
            "file_path": get_full_url(message_file.file_path),
            "file_name": message_file.file_name,
            "file_type": message_file.file_type,
            "file_size": message_file.file_size,
            "mime_type": message_file.mime_type,
            "thumbnail_path": get_full_url(message_file.thumbnail_path),
            "is_seen": message_file.is_seen,
            "seen_at": message_file.seen_at.isoformat() if message_file.seen_at else None,
            "created_at": message_file.created_at.isoformat() if message_file.created_at else None
        }
    
    # Broadcast message via WebSocket
    message_data = {
        "type": "new_message",
        "id": message.id,
        "chat_id": message.chat_id,
        "group_id": group_id if (message.group_id or group_id) else None,
        "receiver_type": "group" if (message.group_id or group_id) else "user",
        "sender_id": message.sender_id,
        "sender_name": current_user.name,
        "sender_mobile": safe_mobile(current_user.mobile),
        "sender_image": get_full_url(current_user.profile_picture),
        "receiver_id": message.receiver_id,
        "content": message.content,
        "message_type": message.message_type,
        "is_read": message.is_read,
        "created_at": to_ist_isoformat(message.created_at),
        "file": file_data,  # Include file data when message_type is "media"
        "reply_to_id": message.reply_to_id
    }
    
    if message.group_id:
        # Broadcast to all active group members (including sender)
        gid = message.group_id
        members = db.query(GroupMember).filter(
            GroupMember.group_id == gid,
            GroupMember.is_removed == False,
        ).all()
        member_ids = [m.user_id for m in members]
        for uid in member_ids:
            await manager.send_to_user(message_data, uid)
    else:
        # Send to receiver
        if receiver_id:
            await manager.send_to_user(message_data, receiver_id)
        # Send confirmation to sender
        await manager.send_to_user(message_data, current_user.id)
    
    return SendMediaMessageResponse(
        id=message.id,
        sender_id=message.sender_id,
        sender_name=current_user.name,
        sender_mobile=safe_mobile(current_user.mobile),
        sender_image=current_user.profile_picture,
        receiver_id=message.receiver_id,
        content=message.content,
        message_type=message.message_type,
        created_at=to_ist(message.created_at),
        reply_to_id=message.reply_to_id,
        file=MessageFileResponse(
            id=message_file.id,
            message_id=message_file.message_id,
            file_path=message_file.file_path,
            file_name=message_file.file_name,
            file_type=message_file.file_type,
            file_size=message_file.file_size,
            mime_type=message_file.mime_type,
            thumbnail_path=message_file.thumbnail_path,
            is_seen=message_file.is_seen,
            seen_at=to_ist(message_file.seen_at),
            created_at=to_ist(message_file.created_at)
        )
    )

@router.post("/sendFileMessage", response_model=SendMediaMessageResponse)
async def send_file_message(
    receiverMobile: Optional[int] = Form(None, description="Mobile number of the receiver (10 digits, required if messageId is null and receiverType is 'user')"),
    file: UploadFile = File(..., description="File to send (any file type)"),
    messageId: Optional[int] = Form(None, description="Optional message ID to attach file to existing message"),
    caption: Optional[str] = Form(None, description="Optional caption/text for the file"),
    receiverType: str = Form("user", description="Receiver type: 'user' or 'group'"),
    groupId: Optional[int] = Form(None, description="Group ID when receiverType is 'group' (required if messageId is null)"),
    replyToId: Optional[int] = Form(None, description="Optional message ID to reply to"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Send a File Message (Any File Type)
    
    Sends a file message of any type to either another user or a group. The file is uploaded and stored 
    in the uploads directory. File metadata is stored in the `message_files` table, and caption (if provided) is 
    stored in the `messages` table `content` field.
    
    If `messageId` is provided, the file is attached to that existing message (user or group). If `messageId` 
    is null, a new message is created. For user messages, if no chat exists between the users, a new chat 
    is automatically created. The message is saved to the database and broadcast via WebSocket to the 
    appropriate user(s) in real-time.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body (multipart/form-data):**
    - `receiverMobile` (int, required if messageId is null and receiverType="user"): Mobile number of the receiver (10 digits)
    - `file` (file, required): File to send (any file type allowed)
      - **Maximum size:** 100MB
    - `messageId` (int, optional): Message ID to attach file to existing message. If null, creates new message.
    - `caption` (str, optional): Caption/text stored in messages.content field
    - `receiverType` (str, optional): "user" or "group" (default: "user")
    - `groupId` (int, optional): Group ID (required when receiverType="group" and messageId is null)
    
    **Response:**
    - `id` (int): Message ID
    - `sender_id` (int): ID of message sender
    - `receiver_id` (int, nullable): ID of message receiver (null for group messages)
    - `content` (str): Caption text (if provided)
    - `message_type` (str): Type of message (always "media" for files)
      - Note: The actual subtype (file) is stored in `file.file_type`
    - `created_at` (datetime): Message creation timestamp
    - `file` (object): File information from message_files table
    
    **Example Request (multipart/form-data) - New Message:**
    ```
    receiverMobile: 9876543210
    file: [any file - pdf, doc, zip, etc.]
    caption: "Here's the document"
    ```
    
    **Example Request (multipart/form-data) - Attach to Existing:**
    ```
    messageId: 790
    file: [any file]
    caption: "Another file"
    ```
    
    **Example Response:**
    ```json
    {
        "id": 790,
        "sender_id": 3,
        "receiver_id": 5,
        "content": "Here's the document",
        "message_type": "media",
        "created_at": "2024-01-01T12:00:00",
        "file": {
            "id": 2,
            "message_id": 790,
            "file_path": "/uploads/file_3_xyz789.pdf",
            "file_name": "document.pdf",
            "file_type": "file",
            "file_size": 2048000,
            "mime_type": "application/pdf",
            "is_seen": false,
            "seen_at": null,
            "created_at": "2024-01-01T12:00:00"
        }
    }
    ```
    
    **Error Responses:**
    - `400`: Cannot send message to yourself, file too large, invalid receiverType, or invalid/missing receiverMobile/groupId
    - `403`: Sender is not a member of the target group
    - `404`: Receiver, group, or message not found
    
    **Note:** 
    - Any file type is allowed in this endpoint
    - For images and videos, you can also use `/sendMediaMessage` endpoint
    - If messageId is provided, receiverMobile is not required
    """
    # Validate file exists
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File is required"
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
    file_extension = os.path.splitext(file.filename)[1].lower() if os.path.splitext(file.filename)[1] else ""
    unique_filename = f"file_{current_user.id}_{uuid.uuid4().hex[:8]}{file_extension}"
    file_path = os.path.join(UPLOAD_DIR, unique_filename)
    
    # Save file
    with open(file_path, "wb") as buffer:
        buffer.write(file_content)
    
    receiver = None
    receiver_id: Optional[int] = None
    group_id: Optional[int] = None
    r_type = (receiverType or "user").lower()
    
    # Handle messageId logic
    if messageId:
        # Attach file to existing message
        message = db.query(Message).filter(
            Message.id == messageId,
            Message.sender_id == current_user.id
        ).first()
        
        if not message:
            # Delete uploaded file if message not found
            try:
                os.remove(file_path)
            except:
                pass
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Message not found or you don't have permission to attach files to this message"
            )
        
        # Update caption if provided
        if caption:
            message.content = caption
            db.commit()
        
        receiver_id = message.receiver_id
        chat_id = message.chat_id
        group_id = message.group_id
    else:
        # Create new message
        if r_type == "user":
            if not receiverMobile:
                # Delete uploaded file if receiverMobile not provided
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="receiverMobile is required when receiverType is 'user' and messageId is not provided"
                )
            
            # Convert mobile to string for database query
            receiver_mobile_str = str(receiverMobile)
            
            # Check if trying to send to self
            if receiver_mobile_str == current_user.mobile:
                # Delete uploaded file
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot send message to yourself"
                )
            
            # Find receiver by mobile number
            receiver = db.query(User).filter(User.mobile == receiver_mobile_str).first()
            if not receiver:
                # Delete uploaded file if receiver not found
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Receiver not found"
                )
            
            receiver_id = receiver.id
            
            is_blocked = db.query(BlockedUser).filter(
                or_(
                    and_(BlockedUser.blocker_id == current_user.id, BlockedUser.blocked_id == receiver_id),
                    and_(BlockedUser.blocker_id == receiver_id, BlockedUser.blocked_id == current_user.id)
                )
            ).first()

            if is_blocked:
                if 'file_path' in locals() and os.path.exists(locals()['file_path']):
                    try:
                        os.remove(locals()['file_path'])
                    except Exception:
                        pass
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot send message to this user"
                )
            
            # Find or create chat
            chat = db.query(Chat).filter(
                or_(
                    and_(Chat.user1_id == current_user.id, Chat.user2_id == receiver_id),
                    and_(Chat.user1_id == receiver_id, Chat.user2_id == current_user.id)
                )
            ).first()
            
            if not chat:
                # Create chat if it doesn't exist
                chat = Chat(
                    user1_id=current_user.id,
                    user2_id=receiver_id
                )
                db.add(chat)
                db.flush()
                chat_id = chat.id
            else:
                chat.deleted_by_user1 = False
                chat.deleted_by_user2 = False
                chat_id = chat.id
            
            # Create message with caption
            message = Message(
                chat_id=chat_id,
                sender_id=current_user.id,
                receiver_id=receiver_id,
                content=caption or get_full_url(f"/uploads/{unique_filename}"),  # Store caption or file URL
                message_type="file",
                disappearing_duration=chat.disappearing_duration,
                reply_to_id=replyToId,
                created_at=datetime.now(IST),
            )
            db.add(message)
            db.flush()
        elif r_type == "group":
            if not groupId:
                # Delete uploaded file if groupId not provided
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="groupId is required when receiverType is 'group' and messageId is not provided"
                )
            group_id = groupId
            group = db.query(Group).filter(Group.id == group_id).first()
            if not group:
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Group not found"
                )
            # Ensure sender is member of group
            membership = db.query(GroupMember).filter(
                GroupMember.group_id == group_id,
                GroupMember.user_id == current_user.id,
                GroupMember.is_removed == False,
            ).first()
            if not membership:
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You are not a member of this group"
                )
            # Create group message with caption
            message = Message(
                chat_id=None,
                group_id=group_id,
                sender_id=current_user.id,
                receiver_id=None,
                content=caption or get_full_url(f"/uploads/{unique_filename}"),
                message_type="file",
                reply_to_id=replyToId,
                created_at=datetime.now(IST),
            )
            db.add(message)
            db.flush()
        else:
            try:
                os.remove(file_path)
            except:
                pass
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid receiverType. Supported values: 'user', 'group'"
            )
    
    # Create message_file record
    message_file = MessageFile(
        message_id=message.id,
        file_path=f"/uploads/{unique_filename}",
        file_name=file.filename,
        file_type="file",
        file_size=file_size,
        mime_type=file.content_type
    )
    db.add(message_file)
    db.commit()
    db.refresh(message)
    db.refresh(message_file)
    
    # Get receiver for WebSocket notification (user messages)
    if receiver_id:
        receiver = db.query(User).filter(User.id == receiver_id).first()
    
    # Get file information for WebSocket notification if message type is media
    file_data = None
    if message.message_type in ["media", "image", "video", "file", "voice"]:
        file_data = {
            "id": message_file.id,
            "message_id": message_file.message_id,
            "file_path": get_full_url(message_file.file_path),
            "file_name": message_file.file_name,
            "file_type": message_file.file_type,
            "file_size": message_file.file_size,
            "mime_type": message_file.mime_type,
            "thumbnail_path": get_full_url(message_file.thumbnail_path),
            "is_seen": message_file.is_seen,
            "seen_at": message_file.seen_at.isoformat() if message_file.seen_at else None,
            "created_at": message_file.created_at.isoformat() if message_file.created_at else None
        }
    
    # Broadcast message via WebSocket
    message_data = {
        "type": "new_message",
        "id": message.id,
        "chat_id": message.chat_id,
        "group_id": message.group_id or group_id,
        "receiver_type": "group" if (message.group_id or group_id) else "user",
        "sender_id": message.sender_id,
        "sender_name": current_user.name,
        "sender_mobile": safe_mobile(current_user.mobile),
        "sender_image": get_full_url(current_user.profile_picture),
        "receiver_id": message.receiver_id,
        "content": message.content,
        "message_type": message.message_type,
        "is_read": message.is_read,
        "created_at": to_ist_isoformat(message.created_at),
        "file": file_data,  # Include file data when message_type is "media"
        "reply_to_id": message.reply_to_id
    }
    
    if message.group_id:
        # Broadcast to all active group members (including sender)
        gid = message.group_id
        members = db.query(GroupMember).filter(
            GroupMember.group_id == gid,
            GroupMember.is_removed == False,
        ).all()
        member_ids = [m.user_id for m in members]
        for uid in member_ids:
            await manager.send_to_user(message_data, uid)
    else:
        # Send to receiver
        if receiver_id:
            await manager.send_to_user(message_data, receiver_id)
        # Send confirmation to sender
        await manager.send_to_user(message_data, current_user.id)
    
    return SendMediaMessageResponse(
        id=message.id,
        sender_id=message.sender_id,
        sender_name=current_user.name,
        sender_mobile=safe_mobile(current_user.mobile),
        sender_image=current_user.profile_picture,
        receiver_id=message.receiver_id,
        content=message.content,
        message_type=message.message_type,
        created_at=to_ist(message.created_at),
        reply_to_id=message.reply_to_id,
        file=MessageFileResponse(
            id=message_file.id,
            message_id=message_file.message_id,
            file_path=message_file.file_path,
            file_name=message_file.file_name,
            file_type=message_file.file_type,
            file_size=message_file.file_size,
            mime_type=message_file.mime_type,
            thumbnail_path=message_file.thumbnail_path,
            is_seen=message_file.is_seen,
            seen_at=to_ist(message_file.seen_at),
            created_at=to_ist(message_file.created_at)
        )
    )

@router.post("/sendVoiceMessage", response_model=SendMediaMessageResponse)
async def send_voice_message(
    receiverMobile: Optional[int] = Form(None, description="Mobile number of the receiver (10 digits, required if messageId is null and receiverType is 'user')"),
    file: UploadFile = File(..., description="Audio/voice recording file to send"),
    messageId: Optional[int] = Form(None, description="Optional message ID to attach file to existing message"),
    caption: Optional[str] = Form(None, description="Optional caption/text for the voice message"),
    duration: Optional[float] = Form(None, description="Optional duration of voice recording in seconds"),
    receiverType: str = Form("user", description="Receiver type: 'user' or 'group'"),
    groupId: Optional[int] = Form(None, description="Group ID when receiverType is 'group' (required if messageId is null)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Send a Voice Recording Message
    
    Sends a voice/audio recording message to either another user or a group. The audio file is uploaded and 
    stored in the uploads directory. File metadata is stored in the `message_files` table, and caption 
    (if provided) is stored in the `messages` table `content` field.
    
    If `messageId` is provided, the file is attached to that existing message (user or group). If `messageId` 
    is null, a new message is created. For user messages, if no chat exists between the users, a new chat is 
    automatically created. The message is saved to the database and broadcast via WebSocket to the appropriate 
    user(s) in real-time.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body (multipart/form-data):**
    - `receiverMobile` (int, required if messageId is null and receiverType="user"): Mobile number of the receiver (10 digits)
    - `file` (file, required): Audio/voice recording file
      - **Allowed audio formats:** mp3, m4a, wav, ogg, aac, amr, 3gp, opus, flac, wma
      - **Maximum size:** 10MB
    - `messageId` (int, optional): Message ID to attach file to existing message. If null, creates new message.
    - `caption` (str, optional): Caption/text stored in messages.content field
    - `duration` (float, optional): Duration of voice recording in seconds
    - `receiverType` (str, optional): "user" or "group" (default: "user")
    - `groupId` (int, optional): Group ID (required when receiverType="group" and messageId is null)
    
    **Response:**
    - `id` (int): Message ID
    - `sender_id` (int): ID of message sender
    - `receiver_id` (int, nullable): ID of message receiver (null for group messages)
    - `content` (str): Caption text (if provided)
    - `message_type` (str): Type of message (always "media" for voice recordings)
      - Note: The actual subtype (voice) is stored in `file.file_type`
    - `created_at` (datetime): Message creation timestamp
    - `file` (object): File information from message_files table
    
    **Example Request (multipart/form-data) - New Message:**
    ```
    receiverMobile: 9876543210
    file: [audio file - mp3, m4a, wav, etc.]
    caption: "Listen to this!"
    duration: 15.5
    ```
    
    **Example Request (multipart/form-data) - Attach to Existing:**
    ```
    messageId: 791
    file: [audio file]
    caption: "Another recording"
    duration: 20.0
    ```
    
    **Example Response:**
    ```json
    {
        "id": 791,
        "sender_id": 3,
        "receiver_id": 5,
        "content": "Listen to this!",
        "message_type": "media",
        "created_at": "2024-01-01T12:00:00",
        "file": {
            "id": 3,
            "message_id": 791,
            "file_path": "/uploads/voice_3_def456.m4a",
            "file_name": "recording.m4a",
            "file_type": "voice",
            "file_size": 512000,
            "mime_type": "audio/mp4",
            "thumbnail_path": null,
            "is_seen": false,
            "seen_at": null,
            "created_at": "2024-01-01T12:00:00"
        }
    }
    ```
    
    **Error Responses:**
    - `400`: Cannot send message to yourself, invalid file type, file too large, invalid receiverType, or invalid/missing receiverMobile/groupId
    - `403`: Sender is not a member of the target group
    - `404`: Receiver, group, or message not found
    
    **Note:** 
    - Only audio/voice files are allowed in this endpoint
    - Voice recordings don't have thumbnails
    - If messageId is provided, receiverMobile is not required
    - Duration is optional and can be provided by the client for display purposes
    """
    # Validate file exists
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No file provided"
        )
    
    # Validate file type
    if not is_valid_audio_file(file.filename):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid file type. Allowed audio formats: {', '.join(ALLOWED_AUDIO_EXTENSIONS)}"
        )
    
    # Read file content to check size
    file_content = await file.read()
    file_size = len(file_content)
    
    # Validate file size
    if file_size > MAX_VOICE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File too large. Maximum size is {MAX_VOICE_SIZE / (1024*1024)}MB"
        )
    
    # Generate unique filename
    file_extension = os.path.splitext(file.filename)[1].lower()
    unique_filename = f"voice_{current_user.id}_{uuid.uuid4().hex[:8]}{file_extension}"
    file_path = os.path.join(UPLOAD_DIR, unique_filename)
    
    # Save file
    with open(file_path, "wb") as buffer:
        buffer.write(file_content)
    
    receiver = None
    receiver_id: Optional[int] = None
    group_id: Optional[int] = None
    r_type = (receiverType or "user").lower()
    
    # Handle messageId logic
    if messageId:
        # Attach to existing message
        message = db.query(Message).filter(Message.id == messageId).first()
        if not message:
            # Delete uploaded file if message not found
            try:
                os.remove(file_path)
            except:
                pass
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Message not found"
            )
        
        # Update caption if provided
        if caption:
            message.content = caption
            db.commit()
        
        receiver_id = message.receiver_id
        chat_id = message.chat_id
        group_id = message.group_id
    else:
        # Create new message
        if r_type == "user":
            if not receiverMobile:
                # Delete uploaded file if receiverMobile not provided
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="receiverMobile is required when receiverType is 'user' and messageId is not provided"
                )
            
            # Convert mobile to string for database query
            receiver_mobile_str = str(receiverMobile)
            
            # Check if trying to send to self
            if receiver_mobile_str == current_user.mobile:
                # Delete uploaded file
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot send message to yourself"
                )
            
            # Find receiver by mobile number
            receiver = db.query(User).filter(User.mobile == receiver_mobile_str).first()
            if not receiver:
                # Delete uploaded file if receiver not found
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Receiver not found"
                )
            
            receiver_id = receiver.id
            
            is_blocked = db.query(BlockedUser).filter(
                or_(
                    and_(BlockedUser.blocker_id == current_user.id, BlockedUser.blocked_id == receiver_id),
                    and_(BlockedUser.blocker_id == receiver_id, BlockedUser.blocked_id == current_user.id)
                )
            ).first()

            if is_blocked:
                if 'file_path' in locals() and os.path.exists(locals()['file_path']):
                    try:
                        os.remove(locals()['file_path'])
                    except Exception:
                        pass
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot send message to this user"
                )
            
            # Find or create chat
            chat = db.query(Chat).filter(
                or_(
                    and_(Chat.user1_id == current_user.id, Chat.user2_id == receiver_id),
                    and_(Chat.user1_id == receiver_id, Chat.user2_id == current_user.id)
                )
            ).first()
            
            if not chat:
                # Create chat if it doesn't exist
                chat = Chat(
                    user1_id=current_user.id,
                    user2_id=receiver_id
                )
                db.add(chat)
                db.flush()
                chat_id = chat.id
            else:
                chat.deleted_by_user1 = False
                chat.deleted_by_user2 = False
                chat_id = chat.id
            
            # Create message with caption
            message = Message(
                chat_id=chat_id,
                sender_id=current_user.id,
                receiver_id=receiver_id,
                content=caption or get_full_url(f"/uploads/{unique_filename}"),  # Store caption or file URL
                message_type="voice",  # Always "media" for voice recordings
                disappearing_duration=chat.disappearing_duration,
                created_at=datetime.now(IST),
            )
            db.add(message)
            db.flush()
        elif r_type == "group":
            if not groupId:
                # Delete uploaded file if groupId not provided
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="groupId is required when receiverType is 'group' and messageId is not provided"
                )
            group_id = groupId
            group = db.query(Group).filter(Group.id == group_id).first()
            if not group:
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Group not found"
                )
            # Ensure sender is member of group (and not removed)
            membership = db.query(GroupMember).filter(
                GroupMember.group_id == group_id,
                GroupMember.user_id == current_user.id,
                GroupMember.is_removed == False,
            ).first()
            if not membership:
                try:
                    os.remove(file_path)
                except:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You are not a member of this group"
                )
            # Create group message with caption
            message = Message(
                chat_id=None,
                group_id=group_id,
                sender_id=current_user.id,
                receiver_id=None,
                content=caption or get_full_url(f"/uploads/{unique_filename}"),
                message_type="voice",
                created_at=datetime.now(IST),
            )
            db.add(message)
            db.flush()
        else:
            try:
                os.remove(file_path)
            except:
                pass
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid receiverType. Supported values: 'user', 'group'"
            )
    
    # Create message_file record
    message_file = MessageFile(
        message_id=message.id,
        file_path=f"/uploads/{unique_filename}",
        file_name=file.filename,
        file_type="voice",  # Set file_type to "voice"
        file_size=file_size,
        mime_type=file.content_type,
        thumbnail_path=None  # Voice recordings don't have thumbnails
    )
    db.add(message_file)
    db.commit()
    db.refresh(message)
    db.refresh(message_file)
    
    # Get receiver for WebSocket notification (user messages)
    if receiver_id:
        receiver = db.query(User).filter(User.id == receiver_id).first()
    
    # Get file information for WebSocket notification if message type is media
    file_data = None
    if message.message_type in ["media", "image", "video", "file", "voice"]:
        file_data = {
            "id": message_file.id,
            "message_id": message_file.message_id,
            "file_path": get_full_url(message_file.file_path),
            "file_name": message_file.file_name,
            "file_type": message_file.file_type,
            "file_size": message_file.file_size,
            "mime_type": message_file.mime_type,
            "thumbnail_path": get_full_url(message_file.thumbnail_path),
            "is_seen": message_file.is_seen,
            "seen_at": to_ist_isoformat(message_file.seen_at),
            "created_at": to_ist_isoformat(message_file.created_at)
        }
    
    # Broadcast message via WebSocket
    message_data = {
        "type": "new_message",
        "id": message.id,
        "chat_id": message.chat_id,
        "group_id": message.group_id or group_id,
        "receiver_type": "group" if (message.group_id or group_id) else "user",
        "sender_id": message.sender_id,
        "sender_name": current_user.name,
        "sender_mobile": safe_mobile(current_user.mobile),
        "sender_image": get_full_url(current_user.profile_picture),
        "receiver_id": message.receiver_id,
        "content": message.content,
        "message_type": message.message_type,
        "is_read": message.is_read,
        "created_at": to_ist_isoformat(message.created_at),
        "file": file_data,  # Include file data when message_type is "media"
        "reply_to_id": message.reply_to_id
    }
    
    if message.group_id:
        # Broadcast to all active group members (including sender)
        gid = message.group_id
        members = db.query(GroupMember).filter(
            GroupMember.group_id == gid,
            GroupMember.is_removed == False,
        ).all()
        member_ids = [m.user_id for m in members]
        for uid in member_ids:
            await manager.send_to_user(message_data, uid)
    else:
        # Send to receiver
        if receiver_id:
            await manager.send_to_user(message_data, receiver_id)
        # Send confirmation to sender
        await manager.send_to_user(message_data, current_user.id)
    
    return SendMediaMessageResponse(
        id=message.id,
        sender_id=message.sender_id,
        sender_name=current_user.name,
        sender_mobile=safe_mobile(current_user.mobile),
        sender_image=current_user.profile_picture,
        receiver_id=message.receiver_id,
        content=message.content,
        message_type=message.message_type,
        created_at=to_ist(message.created_at),
        reply_to_id=message.reply_to_id,
        file=MessageFileResponse(
            id=message_file.id,
            message_id=message_file.message_id,
            file_path=message_file.file_path,
            file_name=message_file.file_name,
            file_type=message_file.file_type,
            file_size=message_file.file_size,
            mime_type=message_file.mime_type,
            thumbnail_path=message_file.thumbnail_path,
            is_seen=message_file.is_seen,
            seen_at=to_ist(message_file.seen_at),
            created_at=to_ist(message_file.created_at)
        )
    )

@router.post("/messageRead")
async def mark_message_read(
    request: MessageReadRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Mark Messages as Read
    
    Marks one or more messages as read by the current user. Updates the message read status 
    in the database and sends a read receipt notification to the sender via WebSocket.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `receiverId` (int): ID of the sender (user who sent the messages)
    - `messageId` (array[int]): List of message IDs to mark as read
    
    **Response:**
    - `message` (str): Success message
    - `count` (int): Number of messages marked as read
    
    **Example Request:**
    ```json
    {
        "receiverId": 3,
        "messageId": [456, 457, 458]
    }
    ```
    
    **Example Response:**
    ```json
    {
        "message": "Messages marked as read",
        "count": 3
    }
    ```
    
    **Note:**
    - Only marks messages where current user is the receiver
    - Creates read receipt records for tracking
    - Sends real-time read receipt notification to sender via WebSocket
    - Duplicate read receipts are ignored
    """
    marked_count = 0
    notified_senders = set()  # Track which senders we've notified

    for message_id in request.messageId:
        # Build filter - if receiverId provided, match sender too; otherwise just match receiver
        filters = [
            Message.id == message_id,
            Message.receiver_id == current_user.id,  # Current user must be the receiver
        ]
        if request.receiverId is not None:
            filters.append(Message.sender_id == request.receiverId)

        message = db.query(Message).filter(*filters).first()

        if message:
            message.is_read = True
            marked_count += 1
            notified_senders.add(message.sender_id)

            # Also create a read record
            existing_read = db.query(MessageRead).filter(
                MessageRead.message_id == message_id,
                MessageRead.user_id == current_user.id
            ).first()

            if not existing_read:
                read_record = MessageRead(
                    message_id=message_id,
                    user_id=current_user.id
                )
                db.add(read_record)

    db.commit()

    # Notify all senders via WebSocket that messages were read
    for sender_id in notified_senders:
        read_receipt_data = {
            "type": "read_receipt",
            "message_ids": request.messageId,
            "read_by": current_user.id,
            "sender_id": sender_id,
            "receiver_id": sender_id
        }
        await manager.send_to_user(read_receipt_data, sender_id)

        # Trigger webhook event
        from webhook_manager import webhook_manager
        webhook_manager.trigger_event("message_read", read_receipt_data)

    return {"message": "Messages marked as read", "count": marked_count}
 
 
@router.post("/messageDelivered")
async def mark_message_delivered(
    request: MessageDeliveredRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Mark Messages as Delivered
    
    Marks one or more messages as delivered to the current user. Updates the message 
    delivered status in the database and sends a delivery receipt notification 
    to the sender via WebSocket.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `receiverId` (int): ID of the sender (user who sent the messages)
    - `messageId` (array[int]): List of message IDs to mark as delivered
    """
    marked_count = 0
    now = datetime.now(IST)
    notified_senders = set()

    for message_id in request.messageId:
        filters = [
            Message.id == message_id,
            Message.receiver_id == current_user.id,
        ]
        if request.receiverId is not None:
            filters.append(Message.sender_id == request.receiverId)

        message = db.query(Message).filter(*filters).first()

        if message and not message.is_delivered:
            message.is_delivered = True
            message.delivered_at = now
            marked_count += 1
            notified_senders.add(message.sender_id)

    db.commit()

    # Notify all senders via WebSocket that messages were delivered
    for sender_id in notified_senders:
        delivery_receipt_data = {
            "type": "delivery_receipt",
            "message_ids": request.messageId,
            "delivered_to": current_user.id,
            "sender_id": sender_id,
            "receiver_id": sender_id
        }
        await manager.send_to_user(delivery_receipt_data, sender_id)

        # Trigger webhook event
        from webhook_manager import webhook_manager
        webhook_manager.trigger_event("message_delivered", delivery_receipt_data)

    return {"message": "Messages marked as delivered", "count": marked_count}


@router.post("/groupMessageRead", tags=["Group"])
async def mark_group_message_read(
    request: GroupMessageReadRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Mark Group Messages as Read
    
    Marks one or more **group messages** as read by the current user. This creates entries in the
    `message_reads` table for tracking which group members have read each message. Only messages
    that belong to a group where the current user is a member will be marked.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `messageId` (array[int]): List of **group message IDs** to mark as read
    
    **Response:**
    - `message` (str): Success message
    - `count` (int): Number of messages for which a read record was created (or already existed)
    
    **Notes:**
    - Only group messages (`group_id` not null) are considered.
    - User must be a member of the corresponding group.
    - Duplicate read records are ignored (idempotent).
    """
    marked_count = 0
    
    for msg_id in request.messageId:
        message = (
            db.query(Message)
            .filter(Message.id == msg_id, Message.group_id.isnot(None))
            .first()
        )
        if not message:
            continue

        # Ensure current user is a member of the group
        membership = (
            db.query(GroupMember)
            .filter(
                GroupMember.group_id == message.group_id,
                GroupMember.user_id == current_user.id,
                GroupMember.is_removed == False,
            )
            .first()
        )
        if not membership:
            continue

        # Update message read status
        message.is_read = True

        # Upsert read record
        existing_read = (
            db.query(MessageRead)
            .filter(MessageRead.message_id == msg_id, MessageRead.user_id == current_user.id)
            .first()
        )
        if not existing_read:
            read_record = MessageRead(message_id=msg_id, user_id=current_user.id)
            db.add(read_record)
            marked_count += 1
            
            # Notify sender via WebSocket that their group message was read
            if message.sender_id != current_user.id:
                read_receipt_data = {
                    "type": "read_receipt",
                    "message_ids": [msg_id],
                    "read_by": current_user.id,
                    "group_id": message.group_id,
                    "sender_id": message.sender_id,
                    "receiver_id": message.sender_id
                }
                await manager.send_to_user(read_receipt_data, message.sender_id)
                
                # Trigger webhook event for group read
                from webhook_manager import webhook_manager
                webhook_manager.trigger_event("group_message_read", read_receipt_data)
    
    db.commit()
    
    return {"message": "Group messages marked as read", "count": marked_count}


@router.post("/groupMessageDelivered", tags=["Group"])
async def mark_group_message_delivered(
    request: GroupMessageDeliveredRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Mark Group Messages as Delivered
    """
    marked_count = 0
    now = datetime.now(IST)
    
    for msg_id in request.messageId:
        message = (
            db.query(Message)
            .filter(Message.id == msg_id, Message.group_id.isnot(None))
            .first()
        )
        if not message:
            continue

        # Ensure current user is a member of the group
        membership = (
            db.query(GroupMember)
            .filter(
                GroupMember.group_id == message.group_id,
                GroupMember.user_id == current_user.id,
                GroupMember.is_removed == False,
            )
            .first()
        )
        if not membership:
            continue

        # Update message delivery status
        if not message.is_delivered:
            message.is_delivered = True
            message.delivered_at = now

        # Upsert delivery record
        existing_delivery = (
            db.query(MessageDelivery)
            .filter(MessageDelivery.message_id == msg_id, MessageDelivery.user_id == current_user.id)
            .first()
        )
        if not existing_delivery:
            delivery_record = MessageDelivery(message_id=msg_id, user_id=current_user.id)
            db.add(delivery_record)
            marked_count += 1
            
            # Notify sender via WebSocket
            if message.sender_id != current_user.id:
                delivery_receipt_data = {
                    "type": "delivery_receipt",
                    "message_ids": [msg_id],
                    "delivered_to": current_user.id,
                    "group_id": message.group_id,
                    "sender_id": message.sender_id,
                    "receiver_id": message.sender_id
                }
                await manager.send_to_user(delivery_receipt_data, message.sender_id)
                
                # Trigger webhook
                from webhook_manager import webhook_manager
                webhook_manager.trigger_event("group_message_delivered", delivery_receipt_data)
    
    db.commit()
    
    return {"message": "Group messages marked as delivered", "count": marked_count}


@router.get("/groupMessageReaders/{message_id}", response_model=GroupMessageReadUsersResponse, tags=["Group"])
async def get_group_message_readers(
    message_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Get Readers of a Group Message
    
    Returns the list of users in the group who have read a specific group message.
    
    **Authentication:** Required (Bearer token)
    
    **Path Parameter:**
    - `message_id` (int): ID of the group message
    
    **Response:**
    - `message_id` (int): Message ID
    - `readers` (array):
      - `id` (int): User ID
      - `mobile` (int): User mobile number
      - `name` (str, nullable): User name
      - `read_at` (datetime, IST): When the user read the message
    
    **Error Responses:**
    - `404`: Message not found or not a group message
    - `403`: Current user is not a member of the group
    """
    message = db.query(Message).filter(Message.id == message_id).first()
    if not message or not message.group_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group message not found",
        )
    
    # Ensure current user is a member of the group
    membership = db.query(GroupMember).filter(
        GroupMember.group_id == message.group_id,
        GroupMember.user_id == current_user.id,
        GroupMember.is_removed == False,
    ).first()
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this group",
        )
    
    # Get read records and join with users
    reads = db.query(MessageRead).filter(MessageRead.message_id == message_id).all()
    user_ids = [r.user_id for r in reads]
    if not user_ids:
        return GroupMessageReadUsersResponse(message_id=message_id, readers=[])
    
    users = db.query(User).filter(User.id.in_(user_ids)).all()
    users_by_id = {u.id: u for u in users}
    
    readers: List[GroupMessageReadUser] = []
    for r in reads:
        u = users_by_id.get(r.user_id)
        if not u:
            continue
        readers.append(
            GroupMessageReadUser(
                id=u.id,
                mobile=safe_mobile(u.mobile),
                name=u.name,
                read_at=to_ist(r.read_at),
            )
        )
    
    return GroupMessageReadUsersResponse(message_id=message_id, readers=readers)


@router.get("/groupMessageDeliveries/{message_id}", response_model=GroupMessageDeliveredUsersResponse, tags=["Group"])
async def get_group_message_deliveries(
    message_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Get Delivery Status of a Group Message
    """
    message = db.query(Message).filter(Message.id == message_id).first()
    if not message or not message.group_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Group message not found"
        )
    
    # Ensure current user is a member
    membership = db.query(GroupMember).filter(
        GroupMember.group_id == message.group_id,
        GroupMember.user_id == current_user.id,
        GroupMember.is_removed == False,
    ).first()
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="You are not a member"
        )
    
    deliveries_db = db.query(MessageDelivery).filter(MessageDelivery.message_id == message_id).all()
    user_ids = [d.user_id for d in deliveries_db]
    if not user_ids:
        return GroupMessageDeliveredUsersResponse(message_id=message_id, deliveries=[])
    
    users = {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()}
    
    deliveries = []
    for d in deliveries_db:
        u = users.get(d.user_id)
        if u:
            deliveries.append(
                GroupMessageDeliveredUser(
                    id=u.id,
                    mobile=safe_mobile(u.mobile),
                    name=u.name,
                    delivered_at=to_ist(d.delivered_at),
                )
            )
    
    return GroupMessageDeliveredUsersResponse(message_id=message_id, deliveries=deliveries)

@router.post("/messageDelete")
async def delete_message(
    request: MessageDeleteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Delete a Message
    
    Soft-deletes a message for the current user ("Delete for Me").
    If the current user is the sender, the message is marked as deleted by sender.
    If the current user is the receiver, it is marked as deleted by receiver.
    
    **Authentication:** Not required (but should be in production)
    
    **Request Body:**
    - `messageId` (int): ID of the message to delete
    - `senderId` (int): ID of the message sender (kept for backward compatibility, but current user ID from token is used)
    
    **Response:**
    - `message` (str): Success message
    
    **Example Request:**
    ```json
    {
        "messageId": 456,
        "senderId": 3
    }
    ```
    
    **Example Response:**
    ```json
    {
        "message": "Message deleted successfully"
    }
    ```
    
    **Error Responses:**
    - `404`: Message not found or sender mismatch
    
    **Note:**
    - Message is soft-deleted (is_deleted flag set to true)
    - Deleted messages are not returned in `/getChats` endpoint
    - Receiver receives real-time deletion notification via WebSocket
    - Message data remains in database for audit purposes
    """
    # First check if the message exists
    message = db.query(Message).filter(Message.id == request.messageId).first()
    
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found"
        )
    
    # Check if participant in 1-to-1 or group
    is_participant = False
    is_group_msg = message.group_id is not None
    
    if is_group_msg:
        # Check if user is a member of the group
        membership = db.query(GroupMember).filter(
            GroupMember.group_id == message.group_id,
            GroupMember.user_id == current_user.id,
            GroupMember.is_removed == False
        ).first()
        is_participant = membership is not None
    else:
        is_participant = (message.sender_id == current_user.id or message.receiver_id == current_user.id)
    
    if not is_participant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found or you are not a participant"
        )
    
    # Check if the person deleting is the sender or receiver
    if message.sender_id == current_user.id:
        message.deleted_by_sender = True
        message.deleted_at = datetime.now(IST)
    elif not is_group_msg and message.receiver_id == current_user.id:
        message.deleted_by_receiver = True
        message.deleted_at = datetime.now(IST)
    elif is_group_msg:
        # For group messages, non-senders deleting for themselves:
        # Record it in DeletedGroupMessage
        existing_del = db.query(DeletedGroupMessage).filter(
            DeletedGroupMessage.message_id == message.id,
            DeletedGroupMessage.user_id == current_user.id
        ).first()
        if not existing_del:
            new_del = DeletedGroupMessage(message_id=message.id, user_id=current_user.id)
            db.add(new_del)
    
    db.commit()
    
    # We only notify via WebSocket if it's NOT a "delete for me" usually, 
    # but the previous implementation sent a notification. 
    # For "delete for me", the other person doesn't need to know.
    # So we don't send notification to the other person.
    
    return {"message": "Message deleted successfully for you"}

@router.post("/deleteForEveryone")
async def delete_for_everyone(
    request: DeleteForEveryoneRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Delete Message for Everyone (Both Sides)

    Deletes a message for **all participants** of a chat or group chat. The message is
    soft-deleted and all recipients receive a real-time WebSocket notification to remove
    the message from their UI.

    **Authentication:** Required (Bearer token)

    **Rules:**
    - Only the **original sender** of the message can delete it for everyone
    - Deletion is only allowed within **10 hours** of the message being sent
    - Works for both **personal (1-on-1) chats** and **group chats**

    **Request Body:**
    - `messageId` (int): ID of the message to delete for everyone

    **Response:**
    - `message` (str): Success message

    **Example Request:**
    ```json
    {
        "messageId": 456
    }
    ```

    **Example Response:**
    ```json
    {
        "message": "Message deleted for everyone"
    }
    ```

    **WebSocket Notification (sent to all affected users):**
    ```json
    {
        "type": "message_deleted_for_everyone",
        "message_id": 456,
        "chat_id": 12,
        "group_id": null,
        "deleted_by": 3
    }
    ```

    **Error Responses:**
    - `403`: You are not the sender of this message
    - `403`: Delete for everyone is only allowed within 10 hours of sending
    - `404`: Message not found
    """
    # Fetch the message
    message = db.query(Message).filter(
        Message.id == request.messageId,
        Message.is_deleted == False
    ).first()

    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found"
        )

    # Only the sender can delete for everyone
    if message.sender_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own messages for everyone"
        )

    # Enforce 10-hour window
    now = datetime.now(IST)
    # Ensure created_at is timezone-aware for comparison
    msg_created = message.created_at
    if msg_created.tzinfo is None:
        msg_created = IST.localize(msg_created)

    elapsed_seconds = (now - msg_created).total_seconds()
    TEN_HOURS_IN_SECONDS = 10 * 60 * 60  # 36000 seconds

    if elapsed_seconds > TEN_HOURS_IN_SECONDS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Delete for everyone is only allowed within 10 hours of sending the message"
        )

    # Soft-delete the message for everyone
    message.is_deleted = True
    message.deleted_for_everyone = True
    message.deleted_at = now
    db.commit()

    # Build WebSocket notification payload
    delete_notification = {
        "type": "message_deleted_for_everyone",
        "message_id": message.id,
        "chat_id": message.chat_id,
        "group_id": message.group_id,
        "deleted_by": current_user.id
    }

    # Notify all relevant users via WebSocket
    if message.group_id:
        # Group chat: notify ALL active members (including sender for their other devices)
        members = db.query(GroupMember).filter(
            GroupMember.group_id == message.group_id,
            GroupMember.is_removed == False,
        ).all()
        for member in members:
            await manager.send_to_user(delete_notification, member.user_id)
    else:
        # Personal (1-on-1) chat: notify the receiver and confirm to the sender
        if message.receiver_id:
            await manager.send_to_user(delete_notification, message.receiver_id)
        await manager.send_to_user(delete_notification, current_user.id)

    return {"message": "Message deleted for everyone"}

@router.post("/clearChat")
async def clear_chat(
    request: ClearChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.id == request.userId).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # If they pass their own ID, clear ALL their 1-to-1 chats
    if request.userId == current_user.id:
        chats = db.query(Chat).filter(
            or_(Chat.user1_id == current_user.id, Chat.user2_id == current_user.id)
        ).all()
        for chat in chats:
            messages = db.query(Message).filter(Message.chat_id == chat.id).all()
            for msg in messages:
                if msg.sender_id == current_user.id:
                    msg.deleted_by_sender = True
                elif msg.receiver_id == current_user.id:
                    msg.deleted_by_receiver = True
            
            if chat.user1_id == current_user.id:
                chat.deleted_by_user1 = True
            else:
                chat.deleted_by_user2 = True
        db.commit()
        return {"message": "All chats cleared successfully"}
        
    # Clear specific chat with request.userId
    chat = db.query(Chat).filter(
        or_(
            and_(Chat.user1_id == current_user.id, Chat.user2_id == request.userId),
            and_(Chat.user1_id == request.userId, Chat.user2_id == current_user.id)
        )
    ).first()
    
    if not chat:
        return {"message": "No chats found"}
        
    messages = db.query(Message).filter(Message.chat_id == chat.id).all()
    for msg in messages:
        if msg.sender_id == current_user.id:
            msg.deleted_by_sender = True
        elif msg.receiver_id == current_user.id:
            msg.deleted_by_receiver = True
            
    if chat.user1_id == current_user.id:
        chat.deleted_by_user1 = True
    else:
        chat.deleted_by_user2 = True
        
    db.commit()
    return {"message": "Chats cleared successfully"}

@router.post("/clearSpecificChat")
async def clear_specific_chat(
    request: DeleteChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Clear Messages in a Specific Chat for the Current User
    """
    chat = db.query(Chat).filter(Chat.id == request.chatId).first()
    if not chat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat not found"
        )
    
    if chat.user1_id != current_user.id and chat.user2_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a participant in this chat"
        )
    
    messages = db.query(Message).filter(Message.chat_id == chat.id).all()
    for msg in messages:
        if msg.sender_id == current_user.id:
            msg.deleted_by_sender = True
        else:
            msg.deleted_by_receiver = True
            
    db.commit()
    return {"message": "Chat history cleared successfully"}

@router.post("/deleteChat")
async def delete_chat(
    request: DeleteChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Delete a Specific Chat
    
    Deletes a specific chat and all its messages for the authenticated user.
    If both users delete the chat, it is completely removed from the database.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `chatId` (int): ID of the chat to delete
    
    **Response:**
    - `message` (str): Success message
    
    **Error Responses:**
    - `404`: Chat not found
    - `403`: Not authorized to delete this chat
    """
    chat = db.query(Chat).filter(Chat.id == request.chatId).first()
    if not chat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat not found"
        )
    
    if chat.user1_id != current_user.id and chat.user2_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a participant in this chat"
        )
    
    # Delete all messages in this chat
    messages = db.query(Message).filter(Message.chat_id == chat.id).all()
    for msg in messages:
        if msg.sender_id == current_user.id:
            msg.deleted_by_sender = True
        else:
            msg.deleted_by_receiver = True
            
    # Mark chat as deleted for user
    if chat.user1_id == current_user.id:
        chat.deleted_by_user1 = True
    else:
        chat.deleted_by_user2 = True
    
    db.commit()
    
    return {"message": "Chat and all its messages deleted successfully"}

@router.post("/markFileSeen")
async def mark_file_seen(
    request: MarkFileSeenRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Mark Message Files as Seen
    
    Marks one or more message files as seen by the current user. Updates the `is_seen` status 
    and `seen_at` timestamp in the `message_files` table. Only files from messages where the 
    current user is the receiver can be marked as seen.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `fileId` (array[int]): List of message file IDs to mark as seen
    
    **Response:**
    - `message` (str): Success message
    - `count` (int): Number of files marked as seen
    
    **Example Request:**
    ```json
    {
        "fileId": [1, 2, 3]
    }
    ```
    
    **Example Response:**
    ```json
    {
        "message": "Files marked as seen",
        "count": 3
    }
    ```
    
    **Error Responses:**
    - `404`: One or more files not found or you don't have permission to mark them as seen
    
    **Note:**
    - Only marks files from messages where current user is the receiver
    - Updates `is_seen` to true and sets `seen_at` timestamp
    - Files already marked as seen will be updated with new timestamp
    """
    marked_count = 0
    
    for file_id in request.fileId:
        # Get the file and verify it belongs to a message where current user is the receiver
        message_file = db.query(MessageFile).join(Message).filter(
            MessageFile.id == file_id,
            Message.receiver_id == current_user.id  # Current user must be the receiver
        ).first()
        
        if message_file:
            message_file.is_seen = True
            message_file.seen_at = datetime.now(IST)
            marked_count += 1
    
    if marked_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No files found or you don't have permission to mark them as seen"
        )
    
    db.commit()
    
    return {
        "message": "Files marked as seen",
        "count": marked_count
    }


@router.post("/editMessage")
async def edit_message(
    request: EditMessageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Edit a Sent Message (Personal & Group Chat)

    Allows the **original sender** to edit the text content of a message within
    **5 hours** of sending it. Works for both personal (1-on-1) chats and group chats.
    All recipients receive a real-time WebSocket notification with the updated content.

    **Authentication:** Required (Bearer token)

    **Rules:**
    - Only the **original sender** of the message can edit it
    - Editing is only allowed within **5 hours** of the message being sent
    - Only text messages can be edited (message_type must be \"text\")

    **Request Body:**
    - `messageId` (int): ID of the message to edit
    - `content` (str): New text content for the message

    **Response:**
    - `message` (str): Success message
    - `message_id` (int): ID of the edited message
    - `content` (str): Updated content
    - `edited_at` (datetime): Timestamp of the edit (IST)

    **Error Responses:**
    - `404`: Message not found
    - `403`: You can only edit your own messages
    - `403`: Message can only be edited within 5 hours of sending
    - `400`: Only text messages can be edited
    - `400`: New content cannot be empty
    """
    # Validate new content is not blank
    new_content = request.content.strip()
    if not new_content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New content cannot be empty"
        )

    # Fetch the message (must not be deleted)
    message = db.query(Message).filter(
        Message.id == request.messageId,
        Message.is_deleted == False
    ).first()

    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found"
        )

    # Only the sender can edit their own message
    if message.sender_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only edit your own messages"
        )

    # Only text messages can be edited
    if message.message_type != "text":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only text messages can be edited"
        )

    # Enforce 5-hour window from original send time
    now = datetime.now(IST)
    msg_created = message.created_at
    if msg_created.tzinfo is None:
        msg_created = IST.localize(msg_created)

    elapsed_seconds = (now - msg_created).total_seconds()
    FIVE_HOURS_IN_SECONDS = 5 * 60 * 60  # 18000 seconds

    if elapsed_seconds > FIVE_HOURS_IN_SECONDS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Message can only be edited within 5 hours of sending"
        )

    # Apply the edit
    message.content = new_content
    message.is_edited = True
    message.edited_at = now
    db.commit()
    db.refresh(message)

    edited_at_str = to_ist_isoformat(message.edited_at)

    # Build WebSocket notification payload
    edit_notification = {
        "type": "message_edited",
        "message_id": message.id,
        "chat_id": message.chat_id,
        "group_id": message.group_id,
        "new_content": new_content,
        "edited_by": current_user.id,
        "edited_at": edited_at_str
    }

    # Notify all relevant users via WebSocket
    if message.group_id:
        # Group chat: notify ALL active members (including sender for their other devices)
        members = db.query(GroupMember).filter(
            GroupMember.group_id == message.group_id,
            GroupMember.is_removed == False,
        ).all()
        for member in members:
            await manager.send_to_user(edit_notification, member.user_id)
    else:
        # Personal (1-on-1) chat: notify receiver and confirm to sender
        if message.receiver_id:
            await manager.send_to_user(edit_notification, message.receiver_id)
        await manager.send_to_user(edit_notification, current_user.id)

    return {
        "message": "Message edited successfully",
        "message_id": message.id,
        "content": new_content,
        "edited_at": edited_at_str
    }


@router.post("/forwardMessage", response_model=SendMessageResponse)
async def forward_message(
    request: ForwardMessageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Forward a Message to Another User or Group
    
    Forwards an existing message (text, media, file, or voice) to another destination. 
    The original message content and all associated files are copied to a new message.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `messageId` (int): ID of the message to forward
    - `receiverMobile` (int, optional): Receiver's mobile number (required if receiverType is 'user')
    - `receiverType` (str, optional): "user" or "group" (default: "user")
    - `groupId` (int, optional): Group ID (required if receiverType is 'group')
    - `disappearing_duration` (int, optional): Override the destination's disappearing message setting
    """
    
    # 1. Fetch source message
    original_message = db.query(Message).filter(Message.id == request.messageId).first()
    if not original_message:
        raise HTTPException(status_code=404, detail="Original message not found")

    # 2. Determine destination
    receiver_type = (request.receiverType or "user").lower()
    receiver_id = None
    group_id = None
    chat_id = None
    final_disappearing_duration = 0

    if receiver_type == "user":
        if not request.receiverMobile:
            raise HTTPException(status_code=400, detail="receiverMobile is required for user type")
        
        receiver_mobile_str = str(request.receiverMobile)
        if receiver_mobile_str == current_user.mobile:
             raise HTTPException(status_code=400, detail="Cannot forward to yourself")
             
        receiver = db.query(User).filter(User.mobile == receiver_mobile_str).first()
        if not receiver:
            raise HTTPException(status_code=404, detail="Receiver not found")
        
        receiver_id = receiver.id
        
        is_blocked = db.query(BlockedUser).filter(
            or_(
                and_(BlockedUser.blocker_id == current_user.id, BlockedUser.blocked_id == receiver_id),
                and_(BlockedUser.blocker_id == receiver_id, BlockedUser.blocked_id == current_user.id)
            )
        ).first()

        if is_blocked:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot forward message to this user"
            )
        
        # Find or create chat
        chat = db.query(Chat).filter(
            or_(
                and_(Chat.user1_id == current_user.id, Chat.user2_id == receiver_id),
                and_(Chat.user1_id == receiver_id, Chat.user2_id == current_user.id)
            )
        ).first()
        
        if not chat:
            chat = Chat(user1_id=current_user.id, user2_id=receiver_id)
            db.add(chat)
            db.flush()
        else:
            chat.deleted_by_user1 = False
            chat.deleted_by_user2 = False
        
        chat_id = chat.id
        final_disappearing_duration = chat.disappearing_duration

    elif receiver_type == "group":
        if not request.groupId:
            raise HTTPException(status_code=400, detail="groupId is required for group type")
        
        group_id = request.groupId
        group = db.query(Group).filter(Group.id == group_id).first()
        if not group:
            raise HTTPException(status_code=404, detail="Group not found")
            
        # Ensure sender is in group
        membership = db.query(GroupMember).filter(
            GroupMember.group_id == group_id,
            GroupMember.user_id == current_user.id,
            GroupMember.is_removed == False
        ).first()
        if not membership:
            raise HTTPException(status_code=403, detail="You are not a member of this group")
            
        final_disappearing_duration = group.disappearing_duration
    else:
        raise HTTPException(status_code=400, detail="Invalid receiverType")

    # Override disappearing duration if provided
    if request.disappearing_duration is not None:
        final_disappearing_duration = request.disappearing_duration

    # 3. Create new message
    new_message = Message(
        chat_id=chat_id,
        group_id=group_id,
        sender_id=current_user.id,
        receiver_id=receiver_id,
        content=original_message.content,
        message_type=original_message.message_type,
        disappearing_duration=final_disappearing_duration,
        created_at=datetime.now(IST)
    )
    db.add(new_message)
    db.flush()

    # 4. Copy file records if any
    original_files = db.query(MessageFile).filter(MessageFile.message_id == original_message.id).all()
    new_files_data = []
    for f in original_files:
        new_file = MessageFile(
            message_id=new_message.id,
            file_path=f.file_path,
            file_name=f.file_name,
            file_type=f.file_type,
            file_size=f.file_size,
            mime_type=f.mime_type,
            thumbnail_path=f.thumbnail_path,
            is_seen=False,
            created_at=datetime.now(IST)
        )
        db.add(new_file)
        new_files_data.append(new_file)
    
    db.commit()
    db.refresh(new_message)

    # 5. Broadcast via WebSocket
    first_file = new_files_data[0] if new_files_data else None
    file_info = None
    if first_file:
        file_info = {
            "id": first_file.id,
            "message_id": first_file.message_id,
            "file_path": get_full_url(first_file.file_path),
            "file_name": first_file.file_name,
            "file_type": first_file.file_type,
            "file_size": first_file.file_size,
            "mime_type": first_file.mime_type,
            "thumbnail_path": get_full_url(first_file.thumbnail_path),
            "is_seen": False,
            "created_at": to_ist_isoformat(first_file.created_at)
        }

    message_data = {
        "type": "new_message",
        "id": new_message.id,
        "chat_id": new_message.chat_id,
        "group_id": new_message.group_id,
        "receiver_type": receiver_type,
        "sender_id": new_message.sender_id,
        "sender_name": current_user.name,
        "sender_mobile": safe_mobile(current_user.mobile),
        "sender_image": get_full_url(current_user.profile_picture),
        "receiver_id": new_message.receiver_id,
        "content": new_message.content,
        "message_type": new_message.message_type,
        "is_read": False,
        "created_at": to_ist_isoformat(new_message.created_at),
        "disappearing_duration": new_message.disappearing_duration,
        "file": file_info,
        "is_forwarded": True,
        "reply_to_id": None
    }

    if receiver_type == "user" and receiver_id:
        await manager.send_to_user(message_data, receiver_id)
        await manager.send_to_user(message_data, current_user.id)
    elif receiver_type == "group" and group_id:
        members = db.query(GroupMember).filter(
            GroupMember.group_id == group_id,
            GroupMember.is_removed == False
        ).all()
        for m in members:
            await manager.send_to_user(message_data, m.user_id)

    return SendMessageResponse(
        id=new_message.id,
        sender_id=new_message.sender_id,
        sender_name=current_user.name,
        sender_mobile=safe_mobile(current_user.mobile),
        sender_image=current_user.profile_picture,
        receiver_id=new_message.receiver_id,
        content=new_message.content,
        message_type=new_message.message_type,
        created_at=to_ist(new_message.created_at),
        disappearing_duration=new_message.disappearing_duration,
        reply_to_id=None
    )
