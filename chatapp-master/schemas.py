from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Union
from datetime import datetime
from utils import get_full_url

# User Schemas
class RegisterUserRequest(BaseModel):
    mobile: Union[int, str]

class OTPVerifyRequest(BaseModel):
    mobile: Union[int, str]
    otp: str

class OTPVerifyResponse(BaseModel):
    token: str
    user_id: int
    mobile: Union[int, str]
    is_new_user: bool

class DirectLoginRequest(BaseModel):
    mobile: Union[int, str] # Phone number or Username
    name: Optional[str] = None
    secret_key: str

class DirectLoginResponse(BaseModel):
    token: str
    user_id: int
    mobile: Union[int, str]
    redirect_url: str
    secret_code: Optional[str] = None
    is_new_user: bool = False

# Device Schemas
class QRLoginRequest(BaseModel):
    qr_token: str
    device_name: Optional[str] = None
    device_os: Optional[str] = None
    device_browser: Optional[str] = None
    device_type: str = "web"

class QRLoginResponse(BaseModel):
    message: str

class LinkedDeviceRequest(BaseModel):
    name: Optional[str] = None
    about: Optional[str] = None
    secret_code: Optional[str] = None

# Profile Schemas
class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = None
    about: Optional[str] = None
    secret_code: Optional[str] = None

class SecretCodeUpdateRequest(BaseModel):
    id: int
    secret_code: str

class ProfileResponse(BaseModel):
    id: int
    mobile: Union[int, str]
    name: Optional[str]
    profile_picture: Optional[str]
    about: Optional[str] = None
    role: str
    role_id: int
    account_status: str
    secret_code: Optional[str] = None
    is_new_user: Optional[bool] = None
    token: Optional[str] = None
    is_app_lock_enabled: bool = False
    
    @field_validator("profile_picture", mode="after")
    @classmethod
    def format_profile_picture(cls, v):
        return get_full_url(v)
    
    class Config:
        from_attributes = True

# Chat Schemas
class CreateChatRequest(BaseModel):
    userId: int

class CreateChatResponse(BaseModel):
    chat_id: int
    user1_id: int
    user2_id: int
    message: str

class GetChatsRequest(BaseModel):
    senderId: int
    receiverId: int
    page: int = 1
    role_id: Optional[int] = None

class GetChatsByMobileRequest(BaseModel):
    mobile: Union[int, str]
    page: int = 1


class GetChatsByGroupRequest(BaseModel):
    groupId: int
    page: int = 1

# Message File Schemas (defined early for direct reference)
class MessageFileResponse(BaseModel):
    id: int
    message_id: int
    file_path: str
    file_name: str
    file_type: str
    file_size: int
    mime_type: Optional[str]
    thumbnail_path: Optional[str]
    is_seen: bool
    seen_at: Optional[datetime]
    created_at: datetime
    
    @field_validator("file_path", "thumbnail_path", mode="after")
    @classmethod
    def format_file_paths(cls, v):
        return get_full_url(v)
    
    class Config:
        from_attributes = True

class MessageResponse(BaseModel):
    id: int
    sender_id: int
    sender_name: Optional[str] = None
    sender_mobile: Optional[Union[int, str]] = None
    sender_image: Optional[str] = None
    receiver_id: Optional[int]
    content: str
    message_type: str
    is_read: bool
    is_delivered: bool = False
    delivered_at: Optional[datetime] = None
    is_edited: bool = False
    edited_at: Optional[datetime] = None
    created_at: datetime
    disappearing_duration: Union[bool, int] = 0
    is_starred: bool = False
    file: Optional[MessageFileResponse] = None
    reply_to_id: Optional[int] = None
    
    @field_validator("disappearing_duration", mode="before")
    @classmethod
    def format_duration(cls, v):
        if v == 0 and not isinstance(v, bool):
            return False
        return v
    
    @field_validator("sender_image", mode="after")
    @classmethod
    def format_sender_image(cls, v):
        return get_full_url(v)
    
    class Config:
        from_attributes = True

class MessageResponseWithMobile(BaseModel):
    id: int
    sender_id: int
    sender_name: Optional[str] = None
    sender_mobile: Optional[Union[int, str]] = None
    sender_image: Optional[str] = None
    receiver_id: Optional[int]
    content: str
    message_type: str
    is_read: bool
    is_delivered: bool = False
    delivered_at: Optional[datetime] = None
    is_edited: bool = False
    edited_at: Optional[datetime] = None
    created_at: datetime
    disappearing_duration: int = 0
    is_starred: bool = False
    file: Optional[MessageFileResponse] = None  # Included when message_type is "media"
    reply_to_id: Optional[int] = None
    
    @field_validator("sender_image", mode="after")
    @classmethod
    def format_sender_image(cls, v):
        return get_full_url(v)
    
    class Config:
        from_attributes = True

class GetChatsResponse(BaseModel):
    messages: List[MessageResponse]
    total: int
    page: int

class GetChatsByMobileResponse(BaseModel):
    messages: List[MessageResponseWithMobile]
    total: int
    page: int

class ChatListItem(BaseModel):
    id: int
    user_id: int
    name: Optional[str]
    mobile: Union[int, str]
    profile_picture: Optional[str]
    about: Optional[str] = None
    last_message: Optional[str]
    last_message_time: Optional[datetime]
    unread_count: int
    disappearing_duration: Union[bool, int] = 0
    created_at: datetime
    
    @field_validator("disappearing_duration", mode="before")
    @classmethod
    def format_duration(cls, v):
        if v == 0 and not isinstance(v, bool):
            return False
        return v
    
    @field_validator("profile_picture", mode="after")
    @classmethod
    def format_profile_picture(cls, v):
        return get_full_url(v)
    
    class Config:
        from_attributes = True

# Message Schemas
class SendMessageRequest(BaseModel):
    receiverMobile: Optional[Union[int, str]] = None
    content: str
    messageType: str = "text"
    receiverType: str = "user"  # "user" or "group"
    groupId: Optional[int] = None  # Required when receiverType is "group"
    disappearing_duration: Optional[Union[int, bool]] = None
    replyToId: Optional[int] = None
    
class SendMessageResponse(BaseModel):
    id: int
    sender_id: int
    sender_name: Optional[str] = None
    sender_mobile: Optional[Union[int, str]] = None
    sender_image: Optional[str] = None
    receiver_id: Optional[int] = None
    content: str
    message_type: str
    created_at: datetime
    disappearing_duration: Union[bool, int] = 0
    reply_to_id: Optional[int] = None
    chat_id: Optional[int] = None
    
    @field_validator("disappearing_duration", mode="before")
    @classmethod
    def format_duration(cls, v):
        if v == 0 and not isinstance(v, bool):
            return False
        return v
    
    @field_validator("sender_image", mode="after")
    @classmethod
    def format_sender_image(cls, v):
        return get_full_url(v)
    
    class Config:
        from_attributes = True

# Message File Schemas
class MessageFileResponse(BaseModel):
    id: int
    message_id: int
    file_path: str
    file_name: str
    file_type: str
    file_size: int
    mime_type: Optional[str]
    thumbnail_path: Optional[str]
    is_seen: bool
    seen_at: Optional[datetime]
    created_at: datetime
    
    @field_validator("file_path", "thumbnail_path", mode="after")
    @classmethod
    def format_file_paths(cls, v):
        return get_full_url(v)
    
    class Config:
        from_attributes = True

class SendMediaMessageResponse(BaseModel):
    id: int
    sender_id: int
    sender_name: Optional[str] = None
    sender_mobile: Optional[Union[int, str]] = None
    sender_image: Optional[str] = None
    receiver_id: Optional[int] = None
    content: str
    message_type: str
    created_at: datetime
    disappearing_duration: Union[bool, int] = 0
    file: Optional[MessageFileResponse] = None
    reply_to_id: Optional[int] = None
    
    @field_validator("disappearing_duration", mode="before")
    @classmethod
    def format_duration(cls, v):
        if v == 0 and not isinstance(v, bool):
            return False
        return v
    
    @field_validator("sender_image", mode="after")
    @classmethod
    def format_sender_image(cls, v):
        return get_full_url(v)
    
    class Config:
        from_attributes = True

class MarkFileSeenRequest(BaseModel):
    fileId: List[int]  # List of message file IDs to mark as seen

class MessageReadRequest(BaseModel):
    receiverId: Optional[int] = None  # Optional: JWT se current user already known hai
    messageId: List[int]

class MessageDeliveredRequest(BaseModel):
    receiverId: Optional[int] = None  # Optional: JWT se current user already known hai
    messageId: List[int]

class MessageDeleteRequest(BaseModel):
    messageId: int
    senderId: Optional[int] = None

class DeleteForEveryoneRequest(BaseModel):
    messageId: int

class EditMessageRequest(BaseModel):
    messageId: int
    content: str  # New content to replace the existing message content

class MessageInfoResponse(BaseModel):
    id: int
    sender_id: int
    receiver_id: Optional[int]
    content: str
    message_type: str
    is_read: bool
    is_delivered: bool = False
    delivered_at: Optional[datetime] = None
    created_at: datetime
    read_by: List[int]
    
    class Config:
        from_attributes = True

# Group Schemas
class CreateGroupRequest(BaseModel):
    users: List[int]
    createdBy: int
    groupName: str
    disappearing_duration: Union[bool, int] = 0
    profile_picture: Optional[str] = None
    
class GroupInfoRequest(BaseModel):
    id: int
    
class GroupMemberInfo(BaseModel):
    id: int
    isAdmin: bool
    
class GroupSettingRequest(BaseModel):
    name: Optional[str] = None
    admin: Optional[List[GroupMemberInfo]] = None
    addMembers: Optional[List[int]] = None
    removeMembers: Optional[List[int]] = None
    groupId: int
    disappearing_duration: Optional[Union[int, bool]] = None
    profile_picture: Optional[str] = None

class RemoveGroupMemberRequest(BaseModel):
    groupId: int
    memberId: int

class LeaveGroupRequest(BaseModel):
    groupId: int

class DeleteGroupRequest(BaseModel):
    groupId: int

class AddGroupMemberByMobileRequest(BaseModel):
    groupId: int
    mobileNumbers: List[int]

class ToggleGroupAdminRequest(BaseModel):
    groupId: int
    memberId: int
    isAdmin: bool

class GroupSharedContentRequest(BaseModel):
    groupId: int
    contentType: str  # "media", "links", "docs"
    page: int = 1

class ChatSharedContentRequest(BaseModel):
    chatId: Optional[int] = None
    userId: Optional[int] = None
    receiverMobile: Optional[int] = None
    contentType: str  # "media", "links", "docs"
    page: int = 1
    
class GroupMemberResponse(BaseModel):
    id: int
    mobile: Union[int, str]
    name: Optional[str]
    profile_picture: Optional[str]
    about: Optional[str] = None
    is_admin: bool
    
    @field_validator("profile_picture", mode="after")
    @classmethod
    def format_profile_picture(cls, v):
        return get_full_url(v)
    
    class Config:
        from_attributes = True
    
class GroupResponse(BaseModel):
    id: int
    name: str
    created_by: int
    members: List[GroupMemberResponse]
    created_at: datetime
    disappearing_duration: Union[bool, int] = 0
    profile_picture: Optional[str] = None
    
    @field_validator("disappearing_duration", mode="before")
    @classmethod
    def format_duration(cls, v):
        if v == 0 and not isinstance(v, bool):
            return False
        return v
    
    @field_validator("profile_picture", mode="after")
    @classmethod
    def format_profile_picture(cls, v):
        return get_full_url(v)
    
    class Config:
        from_attributes = True

class ForwardMessageRequest(BaseModel):
    messageId: int
    receiverMobile: Optional[Union[int, str]] = None
    receiverType: str = "user"  # "user" or "group"
    groupId: Optional[int] = None
    disappearing_duration: Optional[Union[int, bool]] = None

class GroupMessageReadRequest(BaseModel):
    messageId: List[int]  # Group message IDs to mark as read

class GroupMessageDeliveredRequest(BaseModel):
    messageId: List[int]  # Group message IDs to mark as delivered

class GroupMessageReadUser(BaseModel):
    id: int
    mobile: Union[int, str]
    name: Optional[str]
    read_at: datetime


class GroupMessageReadUsersResponse(BaseModel):
    message_id: int
    readers: List[GroupMessageReadUser]

class GroupMessageDeliveredUser(BaseModel):
    id: int
    mobile: Union[int, str]
    name: Optional[str]
    delivered_at: datetime


class GroupMessageDeliveredUsersResponse(BaseModel):
    message_id: int
    deliveries: List[GroupMessageDeliveredUser]
    
class GroupListItem(BaseModel):
    id: int
    name: str
    created_by: int
    created_at: datetime
    profile_picture: Optional[str] = None
    last_message: Optional[str] = None
    last_message_time: Optional[datetime] = None
    unread_count: int = 0
    disappearing_duration: Union[bool, int] = 0
    
    @field_validator("disappearing_duration", mode="before")
    @classmethod
    def format_duration(cls, v):
        if v == 0 and not isinstance(v, bool):
            return False
        return v
    
    @field_validator("profile_picture", mode="after")
    @classmethod
    def format_profile_picture(cls, v):
        return get_full_url(v)
    
    class Config:
        from_attributes = True

# Contact Schemas
class ContactListRequest(BaseModel):
    mobileNumbers: List[str]

class UpdateContactRequest(BaseModel):
    contactMobile: str
    contactName: str

class ContactResponse(BaseModel):
    id: Optional[int] = None  # None if not registered
    mobile: Union[int, str]
    name: Optional[str]
    profile_picture: Optional[str]
    about: Optional[str] = None
    available: bool  # True if registered user, False if not registered
    
    @field_validator("profile_picture", mode="after")
    @classmethod
    def format_profile_picture(cls, v):
        return get_full_url(v)
    
    class Config:
        from_attributes = True

# Device Schemas
class LinkedDeviceRequest(BaseModel):
    sessionToken: Optional[str] = ""
    userId: str

class LinkedDeviceResponse(BaseModel):
    id: int
    user_id: int
    qr_session_id: Optional[str] = None
    device_name: Optional[str] = None
    device_os: Optional[str] = None
    device_browser: Optional[str] = None
    device_type: str = "web"
    ip_address: Optional[str] = None
    is_active: bool = True
    last_active: Optional[datetime] = None
    linked_at: datetime
    session_token: Optional[str] = None
    device_info: Optional[dict] = None
    
    class Config:
        from_attributes = True

class LinkedDeviceListResponse(BaseModel):
    total: int
    devices: List[LinkedDeviceResponse]

# Disappearing Messages
class SetDisappearingMessagesRequest(BaseModel):
    id: int  # Chat ID or Group ID
    type: str  # "user" or "group"
    duration: Union[bool, int]  # 0 or False: Disabled, 86400: 24 Hours, 604800: 7 Days, 2592000: 30 Days

# Clear Chat
class ClearChatRequest(BaseModel):
    userId: int

class DeleteChatRequest(BaseModel):
    chatId: int

# Active Users
class ActiveUserResponse(BaseModel):
    id: int
    mobile: Union[int, str]
    name: Optional[str]
    
    class Config:
        from_attributes = True

class CustomerListResponse(BaseModel):
    total_count: int
    users: List[ProfileResponse]
    page: int
    limit: int
    
    class Config:
        from_attributes = True


# Note Schemas
class NoteCreate(BaseModel):
    title: str
    content: Optional[str] = None
    userId: int

class NoteUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    noteId: int

class NoteResponse(BaseModel):
    id: int
    user_id: int
    title: str
    content: Optional[str]
    image_url: Optional[List[str]] = None
    created_at: datetime
    updated_at: datetime
    
    @field_validator("image_url", mode="before")
    @classmethod
    def format_image_url(cls, v):
        if not v:
            return []
        if isinstance(v, str):
            full_urls = get_full_url(v)
            return full_urls.split(",") if full_urls else []
        return v
    
    class Config:
        from_attributes = True

class NoteListItem(BaseModel):
    id: int
    title: str
    content: Optional[str]
    image_url: Optional[List[str]] = None
    updated_at: datetime
    
    @field_validator("image_url", mode="before")
    @classmethod
    def format_image_url(cls, v):
        if not v:
            return []
        if isinstance(v, str):
            full_urls = get_full_url(v)
            return full_urls.split(",") if full_urls else []
        return v
    
    class Config:
        from_attributes = True

# Call Schemas
class CallCreateRequest(BaseModel):
    receiverId: int
    callType: str = "audio"  # audio, video

class CallResponse(BaseModel):
    id: int
    caller_id: int
    receiver_id: int
    call_type: str
    status: str
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    created_at: datetime
    
    class Config:
        from_attributes = True

class CallHistoryResponse(BaseModel):
    calls: List[CallResponse]
    total: int

# Block User Schemas
class BlockUserRequest(BaseModel):
    userId: int

class BlockedUserResponse(BaseModel):
    id: int # BlockedUser record ID
    user_id: int # The ID of the user that was blocked
    name: Optional[str]
    mobile: Union[int, str]
    profile_picture: Optional[str]
    blocked_at: datetime
    
    @field_validator("profile_picture", mode="after")
    @classmethod
    def format_profile_picture(cls, v):
        return get_full_url(v)
    
    class Config:
        from_attributes = True

class BlockListResponse(BaseModel):
    total_count: int
    users: List[BlockedUserResponse]

# Starred Message Schemas
class StarMessageRequest(BaseModel):
    messageId: int

class StarredMessageResponse(BaseModel):
    id: int
    message: MessageResponse
    created_at: datetime
    
    class Config:
        from_attributes = True

class GetStarredMessagesResponse(BaseModel):
    messages: List[StarredMessageResponse]
    total: int

# App Lock Schemas
class AppLockSetupRequest(BaseModel):
    pin: str

class AppLockVerifyRequest(BaseModel):
    pin: str

class AppLockToggleRequest(BaseModel):
    enabled: bool

# Mark All As Read Schema
class MarkAllAsReadRequest(BaseModel):
    chatId: Optional[int] = None
    groupId: Optional[int] = None
    chat_mobile: Optional[Union[int, str]] = None
    global_mark: Optional[bool] = Field(None, alias="global")
