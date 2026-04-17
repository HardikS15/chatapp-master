from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, Text, JSON, Enum as SQLEnum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base
import enum

class AccountStatus(str, enum.Enum):
    ACTIVE = "Active"
    INACTIVE = "Inactive"
    SUSPENDED = "Suspended"

class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    mobile = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=True)
    profile_picture = Column(String, nullable=True)
    about = Column(String, nullable=True)
    role = Column(String, default="user")
    role_id = Column(Integer, default=1)
    account_status = Column(String, default="Active")
    phone = Column(String, nullable=True)
    otp = Column(String, nullable=True)
    otp_expires_at = Column(DateTime, nullable=True)
    secret_code = Column(String(255), nullable=True)
    app_lock_pin = Column(String(6), nullable=True)
    is_app_lock_enabled = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    
    # Relationships
    sent_messages = relationship("Message", foreign_keys="Message.sender_id", back_populates="sender")
    received_messages = relationship("Message", foreign_keys="Message.receiver_id", back_populates="receiver")
    chats_as_user1 = relationship("Chat", foreign_keys="Chat.user1_id", back_populates="user1")
    chats_as_user2 = relationship("Chat", foreign_keys="Chat.user2_id", back_populates="user2")
    group_members = relationship("GroupMember", back_populates="user")
    linked_devices = relationship("LinkedDevice", back_populates="user")
    contacts = relationship("Contact", back_populates="user")
    notes = relationship("Note", back_populates="user")
    calls_made = relationship("Call", foreign_keys="Call.caller_id", back_populates="caller")
    calls_received = relationship("Call", foreign_keys="Call.receiver_id", back_populates="receiver")
    blocked_users = relationship("BlockedUser", foreign_keys="BlockedUser.blocker_id", back_populates="blocker", cascade="all, delete-orphan")
    blocked_by_users = relationship("BlockedUser", foreign_keys="BlockedUser.blocked_id", back_populates="blocked", cascade="all, delete-orphan")
    starred_messages = relationship("StarredMessage", back_populates="user", cascade="all, delete-orphan")

class CallStatus(str, enum.Enum):
    INITIATED = "initiated"
    RINGING = "ringing"
    ONGOING = "ongoing"
    ENDED = "ended"
    REJECTED = "rejected"
    MISSED = "missed"
    BUSY = "busy"

class CallType(str, enum.Enum):
    AUDIO = "audio"
    VIDEO = "video"

class Call(Base):
    __tablename__ = "calls"
    
    id = Column(Integer, primary_key=True, index=True)
    caller_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    receiver_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    call_type = Column(String, default="audio")  # audio, video
    status = Column(String, default="initiated")  # initiated, ringing, ongoing, ended, rejected, missed, busy
    started_at = Column(DateTime, nullable=True)
    ended_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    
    # Relationships
    caller = relationship("User", foreign_keys=[caller_id], back_populates="calls_made")
    receiver = relationship("User", foreign_keys=[receiver_id], back_populates="calls_received")

class Chat(Base):
    __tablename__ = "chats"
    
    id = Column(Integer, primary_key=True, index=True)
    user1_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    user2_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    disappearing_duration = Column(Integer, default=0)
    deleted_by_user1 = Column(Boolean, default=False)
    deleted_by_user2 = Column(Boolean, default=False)
    
    # Relationships
    user1 = relationship("User", foreign_keys=[user1_id], back_populates="chats_as_user1")
    user2 = relationship("User", foreign_keys=[user2_id], back_populates="chats_as_user2")
    messages = relationship("Message", back_populates="chat")

class Message(Base):
    __tablename__ = "messages"
    
    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(Integer, ForeignKey("chats.id"), nullable=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=True)
    sender_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    receiver_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    content = Column(Text, nullable=False)
    message_type = Column(String, default="text")  # text, image, file, etc.
    is_read = Column(Boolean, default=False)
    is_delivered = Column(Boolean, default=False)
    delivered_at = Column(DateTime, nullable=True)
    is_deleted = Column(Boolean, default=False)
    deleted_for_everyone = Column(Boolean, default=False)  # True when deleted for all participants
    deleted_by_sender = Column(Boolean, default=False)    # True when sender deleted for themselves only
    deleted_by_receiver = Column(Boolean, default=False)  # True when receiver deleted for themselves only
    deleted_at = Column(DateTime, nullable=True)
    is_edited = Column(Boolean, default=False)  # True when message has been edited
    edited_at = Column(DateTime, nullable=True)  # Timestamp of last edit
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    disappearing_duration = Column(Integer, default=0)
    reply_to_id = Column(Integer, ForeignKey("messages.id"), nullable=True)
    
    # Relationships
    sender = relationship("User", foreign_keys=[sender_id], back_populates="sent_messages")
    receiver = relationship("User", foreign_keys=[receiver_id], back_populates="received_messages")
    chat = relationship("Chat", back_populates="messages")
    group = relationship("Group", back_populates="messages")
    read_by = relationship("MessageRead", back_populates="message", cascade="all, delete-orphan")
    delivered_to_members = relationship("MessageDelivery", back_populates="message", cascade="all, delete-orphan")
    files = relationship("MessageFile", back_populates="message", cascade="all, delete-orphan")
    replied_to = relationship("Message", remote_side=[id])

class MessageDelivery(Base):
    __tablename__ = "message_deliveries"
    
    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(Integer, ForeignKey("messages.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    delivered_at = Column(DateTime, server_default=func.now())
    
    # Relationships
    message = relationship("Message", back_populates="delivered_to_members")
    user = relationship("User")

class MessageRead(Base):
    __tablename__ = "message_reads"
    
    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(Integer, ForeignKey("messages.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    read_at = Column(DateTime, server_default=func.now())
    
    # Relationships
    message = relationship("Message", back_populates="read_by")
    user = relationship("User")

class MessageFile(Base):
    __tablename__ = "message_files"
    
    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(Integer, ForeignKey("messages.id", ondelete="CASCADE"), nullable=False)
    file_path = Column(String, nullable=False)  # Path to the file in uploads directory
    file_name = Column(String, nullable=False)  # Original filename
    file_type = Column(String, nullable=False)  # image, video, file
    file_size = Column(Integer, nullable=False)  # File size in bytes
    mime_type = Column(String, nullable=True)  # MIME type of the file
    thumbnail_path = Column(String, nullable=True)  # Path to blurred thumbnail (for images and videos)
    is_seen = Column(Boolean, default=False)  # Track if file has been viewed/seen
    seen_at = Column(DateTime, nullable=True)  # Timestamp when file was seen
    created_at = Column(DateTime, server_default=func.now())
    
    # Relationships
    message = relationship("Message", back_populates="files")

class Group(Base):
    __tablename__ = "groups"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    profile_picture = Column(String, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    disappearing_duration = Column(Integer, default=0)
    
    # Relationships
    members = relationship("GroupMember", back_populates="group")
    messages = relationship("Message", back_populates="group")

class GroupMember(Base):
    __tablename__ = "group_members"
    
    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    is_admin = Column(Boolean, default=False)
    is_removed = Column(Boolean, default=False)
    joined_at = Column(DateTime, server_default=func.now())
    cleared_at = Column(DateTime, nullable=True)
    
    # Relationships
    group = relationship("Group", back_populates="members")
    user = relationship("User", back_populates="group_members")

class LinkedDevice(Base):
    __tablename__ = "linked_devices"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    session_token = Column(String, nullable=True)   # JWT token issued at QR login
    qr_session_id = Column(String, nullable=True, unique=True)  # UUID from QR
    device_name = Column(String, nullable=True)     # e.g., "Chrome on Windows"
    device_os = Column(String, nullable=True)       # e.g., "Windows 11"
    device_browser = Column(String, nullable=True)  # e.g., "Chrome 120"
    device_type = Column(String, default="web")     # "web", "mobile", etc.
    ip_address = Column(String, nullable=True)
    is_active = Column(Boolean, default=True)
    last_active = Column(DateTime, server_default=func.now(), onupdate=func.now())
    linked_at = Column(DateTime, server_default=func.now())
    device_info = Column(JSON, nullable=True)       # extra info (legacy support)
    
    # Relationships
    user = relationship("User", back_populates="linked_devices")

class Contact(Base):
    __tablename__ = "contacts"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    contact_mobile = Column(String, nullable=False)
    contact_name = Column(String, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    
    # Relationships
    user = relationship("User", back_populates="contacts")

class Note(Base):
    __tablename__ = "notes"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String, nullable=False)
    content = Column(Text, nullable=True)
    image_url = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    
    # Relationships
    user = relationship("User", back_populates="notes")

class BlockedUser(Base):
    __tablename__ = "blocked_users"
    
    id = Column(Integer, primary_key=True, index=True)
    blocker_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    blocked_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    
    # Relationships
    blocker = relationship("User", foreign_keys=[blocker_id], back_populates="blocked_users")
    blocked = relationship("User", foreign_keys=[blocked_id], back_populates="blocked_by_users")
class StarredMessage(Base):
    __tablename__ = "starred_messages"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    message_id = Column(Integer, ForeignKey("messages.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    
    # Relationships
    user = relationship("User", back_populates="starred_messages")
    message = relationship("Message")

class DirectLoginLog(Base):
    __tablename__ = "direct_login_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    mobile = Column(String, nullable=False)
    channel = Column(String, nullable=True)        # e.g. "webspidy.in", "crm.example.com"
    ip_address = Column(String, nullable=True)     # caller's IP
    receiver_phone = Column(String, nullable=True) # target chat opened
    login_at = Column(DateTime, server_default=func.now())
    
    # Relationships
    user = relationship("User")

class DeletedGroupMessage(Base):
    __tablename__ = "deleted_group_messages"
    
    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(Integer, ForeignKey("messages.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    deleted_at = Column(DateTime, server_default=func.now())
    
    # Relationships
    message = relationship("Message")
    user = relationship("User")

