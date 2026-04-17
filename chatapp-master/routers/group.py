from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.orm import Session
from sqlalchemy import desc, or_, and_, text, func, not_
from typing import List, Union, Any, Optional
from pydantic import BaseModel
from database import get_db
from models import Group, GroupMember, User, Message, MessageFile, MessageRead
from schemas import (
    CreateGroupRequest,
    GroupInfoRequest,
    GroupResponse,
    GroupSettingRequest,
    GroupMemberInfo,
    GroupListItem,
    GroupMemberResponse,
    AddGroupMemberByMobileRequest,
    SetDisappearingMessagesRequest,
    LeaveGroupRequest,
    DeleteGroupRequest,
    ToggleGroupAdminRequest,
    GroupSharedContentRequest,
    GetChatsByMobileResponse,
    MessageResponseWithMobile,
    MessageFileResponse,
)
from auth import get_current_user
from utils import to_ist, to_ist_isoformat, safe_mobile
from websocket_manager import manager
import os
import uuid

router = APIRouter(prefix="", tags=["Group"])

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)


class RemoveGroupMemberRequest(BaseModel):
    groupId: int
    memberId: int


class AddGroupMemberRequest(BaseModel):
    groupId: int
    memberIds: List[int]

@router.post("/createGroup", response_model=GroupResponse)
async def create_group(
    groupName: str = Form(..., description="Name of the group"),
    createdBy: int = Form(..., description="ID of the user creating the group (becomes admin)"),
    users: str = Form(..., description="Comma-separated list of user IDs, e.g. '5,7,9'"),
    disappearing_duration: Union[int, str, bool] = Form(0, description="Disappearing message duration in seconds (0 = disabled)"),
    profile_picture: UploadFile = File(None, description="Optional group profile picture (jpg, jpeg, png, gif, webp, max 5MB)"),
    db: Session = Depends(get_db),
):
    """
    Create a New Group with Optional Profile Picture Upload

    Creates a new group chat. Accepts multipart/form-data so a profile picture
    can be uploaded at the same time as group creation.

    **Request (multipart/form-data):**
    - `groupName` (str): Name of the group
    - `createdBy` (int): ID of the user creating the group (becomes admin)
    - `users` (str): Comma-separated user IDs to add, e.g. `"5,7,9"`
    - `disappearing_duration` (int, optional): 0 / 86400 / 604800 / 2592000 (default: 0)
    - `profile_picture` (file, optional): Profile picture image file (jpg, jpeg, png, gif, webp)

    **Response:**
    - `id` (int): Group ID
    - `name` (str): Group name
    - `created_by` (int): ID of group creator
    - `profile_picture` (str, nullable): URL path to group profile picture
    - `members` (array): List of group members
      - `id` (int): User ID
      - `name` (str): User name
      - `is_admin` (bool): Whether user is admin
    - `created_at` (datetime): Group creation timestamp

    **Error Responses:**
    - `400`: Invalid file type / file too large / invalid users format
    - `404`: Creator or some users not found

    **Note:**
    - Creator is automatically added as admin
    - All specified users are added as regular members
    - Profile picture is optional; if not provided, `profile_picture` will be null
    """
    ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
    MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB

    # Parse user IDs from comma-separated string
    try:
        user_ids = [int(uid.strip()) for uid in users.split(",") if uid.strip()]
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid users format. Provide comma-separated integers e.g. '5,7,9'",
        )

    if not user_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one user ID is required",
        )

    # Verify creator exists
    creator = db.query(User).filter(User.id == createdBy).first()
    if not creator:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Creator not found")

    # Verify all users exist
    db_users = db.query(User).filter(User.id.in_(user_ids)).all()
    if len(db_users) != len(user_ids):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Some users not found")

    # Handle optional profile picture upload
    profile_picture_path = None
    if profile_picture and profile_picture.filename:
        ext = os.path.splitext(profile_picture.filename.lower())[1]
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid file type. Allowed types: {', '.join(ALLOWED_EXTENSIONS)}",
            )
        file_content = await profile_picture.read()
        if len(file_content) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File too large. Maximum size is {MAX_FILE_SIZE // (1024 * 1024)}MB",
            )
        unique_filename = f"group_pic_{uuid.uuid4().hex[:10]}{ext}"
        file_path = os.path.join(UPLOAD_DIR, unique_filename)
        with open(file_path, "wb") as buf:
            buf.write(file_content)
        profile_picture_path = f"/uploads/{unique_filename}"

    # Parse disappearing_duration if it's a string (for form data)
    parsed_duration = 0
    if isinstance(disappearing_duration, str):
        if disappearing_duration.lower() == "false":
            parsed_duration = 0
        else:
            try:
                parsed_duration = int(disappearing_duration)
            except ValueError:
                parsed_duration = 0
    elif disappearing_duration is False:
        parsed_duration = 0
    elif disappearing_duration is True:
        parsed_duration = 1
    else:
        parsed_duration = int(disappearing_duration) if disappearing_duration is not None else 0

    # Create group
    new_group = Group(
        name=groupName,
        created_by=createdBy,
        disappearing_duration=parsed_duration,
        profile_picture=profile_picture_path,
    )
    db.add(new_group)
    db.flush()

    # Add creator as admin
    db.add(GroupMember(group_id=new_group.id, user_id=createdBy, is_admin=True))

    # Add other members
    for user_id in user_ids:
        if user_id != createdBy:
            db.add(GroupMember(group_id=new_group.id, user_id=user_id, is_admin=False))

    db.commit()
    db.refresh(new_group)

    # Build members info (exclude removed)
    members_with_users = (
        db.query(GroupMember, User)
        .join(User, GroupMember.user_id == User.id)
        .filter(
            GroupMember.group_id == new_group.id,
            GroupMember.is_removed == False,
        ).all()
    )
    members_info = [
        {
            "id": m.user_id,
            "is_admin": m.is_admin,
            "name": u.name,
            "mobile": safe_mobile(u.mobile),
            "profile_picture": u.profile_picture,
            "about": u.about,
        }
        for m, u in members_with_users
    ]

    # Build response
    resp = GroupResponse(
        id=new_group.id,
        name=new_group.name,
        created_by=new_group.created_by,
        members=members_info,
        created_at=to_ist(new_group.created_at),
        disappearing_duration=new_group.disappearing_duration,
        profile_picture=new_group.profile_picture,
    )

    # Notify all members via WebSocket
    all_member_ids = list(set([createdBy] + user_ids))
    for m_id in all_member_ids:
        await manager.send_to_user({
            "type": "new_group",
            "group_id": new_group.id,
            "name": new_group.name,
            "profile_picture": new_group.profile_picture
        }, m_id)

    return resp

@router.post("/groupInfo", response_model=GroupResponse)
async def get_group_info(
    request: GroupInfoRequest,
    db: Session = Depends(get_db)
):
    """
    Get Group Information
    
    Retrieves detailed information about a specific group including all members 
    and their admin status.
    
    **Request Body:**
    - `id` (int): Group ID
    
    **Response:**
    - `id` (int): Group ID
    - `name` (str): Group name
    - `created_by` (int): ID of group creator
    - `members` (array): List of group members with details
    - `created_at` (datetime): Group creation timestamp
    
    **Example Request:**
    ```json
    {
        "id": 10
    }
    ```
    
    **Example Response:**
    ```json
    {
        "id": 10,
        "name": "Project Team",
        "created_by": 3,
        "members": [
            {"id": 3, "name": "John", "is_admin": true},
            {"id": 5, "name": "Jane", "is_admin": false}
        ],
        "created_at": "2024-01-01T12:00:00"
    }
    ```
    
    **Error Responses:**
    - `404`: Group not found
    """
    group = db.query(Group).filter(Group.id == request.id).first()
    
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found"
        )
    
    # Get members info (exclude removed members)
    members_with_users = (
        db.query(GroupMember, User)
        .join(User, GroupMember.user_id == User.id)
        .filter(
            GroupMember.group_id == group.id,
            GroupMember.is_removed == False,
        ).all()
    )
    members_info = [
        {
            "id": m.user_id,
            "is_admin": m.is_admin,
            "name": u.name,
            "mobile": safe_mobile(u.mobile),
            "profile_picture": u.profile_picture,
            "about": u.about
        }
        for m, u in members_with_users
    ]
    
    return GroupResponse(
        id=group.id,
        name=group.name,
        created_by=group.created_by,
        members=members_info,
        created_at=to_ist(group.created_at),
        disappearing_duration=group.disappearing_duration,
        profile_picture=group.profile_picture,
    )

@router.post("/groupSetting")
async def update_group_settings(
    request: GroupSettingRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Update Group Settings
    
    Updates group settings including name, admin assignments, and member management.
    Only group admins can update group settings.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `groupId` (int): ID of the group to update
    - `name` (str, optional): New group name
    - `admin` (array, optional): List of admin assignments
      - `id` (int): User ID
      - `isAdmin` (bool): Whether user should be admin
    - `addMembers` (array[int], optional): List of user IDs to add as members
    - `removeMembers` (array[int], optional): List of user IDs to remove from group
    
    **Response:**
    - `message` (str): Success message
    
    **Example Request:**
    ```json
    {
        "groupId": 10,
        "name": "Updated Team Name",
        "admin": [
            {"id": 5, "isAdmin": true}
        ],
        "addMembers": [11, 12],
        "removeMembers": [9]
    }
    ```
    
    **Example Response:**
    ```json
    {
        "message": "Group settings updated successfully"
    }
    ```
    
    **Error Responses:**
    - `403`: Only group admins can update settings
    - `404`: Group not found
    
    **Note:**
    - Group creator cannot be removed from group
    - All fields are optional - only provided fields are updated
    - Admin assignments can promote or demote members
    """
    group = db.query(Group).filter(Group.id == request.groupId).first()
    
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found"
        )
    
    # Check if user is admin
    user_member = db.query(GroupMember).filter(
        GroupMember.group_id == request.groupId,
        GroupMember.user_id == current_user.id,
        GroupMember.is_removed == False,
    ).first()
    
    if not user_member or not user_member.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only group admins can update settings"
        )
    
    # Update group name
    if request.name:
        group.name = request.name
    
    # Update group profile picture
    if request.profile_picture:
        group.profile_picture = request.profile_picture
    
    # Update admins
    if request.admin:
        for admin_info in request.admin:
            member = db.query(GroupMember).filter(
                GroupMember.group_id == request.groupId,
                GroupMember.user_id == admin_info.id,
                GroupMember.is_removed == False,
            ).first()
            if member:
                member.is_admin = admin_info.isAdmin
    
    # Add members
    if request.addMembers:
        existing_members = db.query(GroupMember).filter(
            GroupMember.group_id == request.groupId
        ).all()
        existing_member_ids = [m.user_id for m in existing_members if not m.is_removed]
        existing_removed = {m.user_id: m for m in existing_members if m.is_removed}
        
        for user_id in request.addMembers:
            if user_id in existing_member_ids:
                continue
            # If user was previously removed, restore them instead of creating duplicate
            if user_id in existing_removed:
                existing_removed[user_id].is_removed = False
                existing_removed[user_id].is_admin = False
            else:
                new_member = GroupMember(
                    group_id=request.groupId,
                    user_id=user_id,
                    is_admin=False
                )
                db.add(new_member)
    
    # Remove members
    if request.removeMembers:
        for user_id in request.removeMembers:
            if user_id != group.created_by:  # Cannot remove creator
                member = db.query(GroupMember).filter(
                    GroupMember.group_id == request.groupId,
                    GroupMember.user_id == user_id,
                    GroupMember.is_removed == False,
                ).first()
                if member:
                    member.is_removed = True
    
    # Update disappearing duration
    if request.disappearing_duration is not None:
        duration = 0
        if isinstance(request.disappearing_duration, bool):
            duration = 0 if request.disappearing_duration is False else 1
        else:
            duration = int(request.disappearing_duration)
            
        group.disappearing_duration = duration
        
        # Broadcast the change
        members = db.query(GroupMember).filter(
            GroupMember.group_id == request.groupId,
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
    
    db.commit()
    return {"message": "Group settings updated successfully"}


@router.get("/groupList", response_model=List[GroupListItem])
async def get_group_list(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Get Groups for Authenticated User
    
    Returns a list of all groups where the authenticated user is a member.
    
    **Authentication:** Required (Bearer token)
    
    **Response:** Array of group objects:
    - `id` (int): Group ID
    - `name` (str): Group name
    - `created_by` (int): User ID of group creator
    - `created_at` (datetime, IST): Group creation time
    
    **Example Response:**
    ```json
    [
        {
            "id": 10,
            "name": "Project Team",
            "created_by": 3,
            "created_at": "2026-01-28T18:30:00+05:30"
        },
        {
            "id": 11,
            "name": "Family",
            "created_by": 9,
            "created_at": "2026-01-20T09:15:00+05:30"
        }
    ]
    ```
    """
    groups_with_members = (
        db.query(Group, GroupMember)
        .join(GroupMember, Group.id == GroupMember.group_id)
        .filter(
            GroupMember.user_id == current_user.id,
            GroupMember.is_removed == False,
            or_(
                Group.disappearing_duration == 0,
                Group.created_at + text("groups.disappearing_duration * interval '1 second'") > func.now()
            )
        )
        .all()
    )
    
    # Pre-fetch unread counts for all groups in one query for optimization
    from sqlalchemy import exists, and_
    group_ids = [g.id for g, gm in groups_with_members]
    unread_counts = {}
    if group_ids:
        # We need to join with GroupMember to respect joined_at and cleared_at for the current user
        unread_results = (
            db.query(Message.group_id, func.count(Message.id))
            .join(GroupMember, and_(
                GroupMember.group_id == Message.group_id,
                GroupMember.user_id == current_user.id,
                GroupMember.is_removed == False  # CRITICAL: Only count for active membership
            ))
            .filter(
                Message.group_id.in_(group_ids),
                Message.is_deleted == False,
                Message.sender_id != current_user.id,
                # respect joined_at
                Message.created_at >= GroupMember.joined_at,
                # respect cleared_at
                or_(GroupMember.cleared_at == None, Message.created_at > GroupMember.cleared_at),
                # disappears filter
                or_(
                    Message.disappearing_duration == 0,
                    Message.created_at + text("INTERVAL '1 second' * messages.disappearing_duration") > func.now()
                ),
                # not already read
                ~exists().where(
                    and_(
                        MessageRead.message_id == Message.id,
                        MessageRead.user_id == current_user.id
                    )
                )
            )
            .group_by(Message.group_id)
            .all()
        )
        unread_counts = {g_id: count for g_id, count in unread_results}

    group_list: List[GroupListItem] = []

    for g, gm in groups_with_members:
        # Get last non-deleted message for this group (if any)
        msg_filter = [
            Message.group_id == g.id,
            Message.is_deleted == False,
            Message.created_at >= gm.joined_at,  # Also respect joined_at for last message
            or_(
                Message.disappearing_duration == 0,
                Message.created_at + text("disappearing_duration * interval '1 second'") > func.now()
            )
        ]
        
        if gm.cleared_at:
            msg_filter.append(Message.created_at > gm.cleared_at)

        last_message = (
            db.query(Message)
            .filter(*msg_filter)
            .order_by(desc(Message.created_at))
            .first()
        )

        # Use pre-fetched unread count (no longer need the individual re-calculation if optimized correctly)
        unread_count = unread_counts.get(g.id, 0)

        group_list.append(
            GroupListItem(
                id=g.id,
                name=g.name,
                created_by=g.created_by,
                created_at=to_ist(g.created_at),
                profile_picture=g.profile_picture,
                last_message=last_message.content if last_message else None,
                last_message_time=to_ist(last_message.created_at)
                if last_message
                else None,
                unread_count=unread_count,
                disappearing_duration=g.disappearing_duration,
            )
        )
    
    # Sort by ID descending (newest first)
    group_list.sort(key=lambda x: x.id, reverse=True)
    
    return group_list


@router.get("/groupContacts/{group_id}", response_model=List[GroupMemberResponse])
async def get_group_contacts(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Get Group Contacts (Members)
    
    Returns all members of a specific group with their basic profile information.
    Only users who are members of the group can access this endpoint.
    
    **Authentication:** Required (Bearer token)
    
    **Path Parameter:**
    - `group_id` (int): Group ID
    
    **Response:** Array of group member objects:
    - `id` (int): User ID
    - `mobile` (int): User mobile number
    - `name` (str, nullable): User name
    - `profile_picture` (str, nullable): Profile picture URL
    - `is_admin` (bool): Whether the member is admin in this group
    
    **Error Responses:**
    - `404`: Group not found
    - `403`: User is not a member of this group
    """
    group = db.query(Group).filter(Group.id == group_id).first()
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )
    
    # Ensure current user is a member of this group (not removed)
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
    
    # Get all members (exclude removed)
    members = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.is_removed == False,
    ).all()
    member_ids = [m.user_id for m in members]
    users = db.query(User).filter(User.id.in_(member_ids)).all()
    users_by_id = {u.id: u for u in users}
    
    return [
        GroupMemberResponse(
            id=m.user_id,
            mobile=safe_mobile(users_by_id[m.user_id].mobile) if m.user_id in users_by_id else None,
            name=users_by_id[m.user_id].name if m.user_id in users_by_id else None,
            profile_picture=users_by_id[m.user_id].profile_picture
            if m.user_id in users_by_id
            else None,
            about=users_by_id[m.user_id].about if m.user_id in users_by_id else None,
            is_admin=m.is_admin,
        )
        for m in members
        if m.user_id in users_by_id
    ]


@router.post("/removeGroupMember")
async def remove_group_member(
    request: RemoveGroupMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Remove a Member from a Group
    
    Removes a specific user from a group. Only group admins can remove members,
    and the group creator cannot be removed.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `groupId` (int): ID of the group
    - `memberId` (int): ID of the user to remove from the group
    
    **Response:**
    - `message` (str): Success message
    
    **Error Responses:**
    - `404`: Group not found or member not in group
    - `403`: Current user is not an admin of the group
    - `400`: Attempt to remove the group creator
    """
    group = db.query(Group).filter(Group.id == request.groupId).first()
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )
    
    # Check if current user is admin in this group (and not removed)
    admin_member = (
        db.query(GroupMember)
        .filter(
            GroupMember.group_id == request.groupId,
            GroupMember.user_id == current_user.id,
            GroupMember.is_admin == True,
            GroupMember.is_removed == False,
        )
        .first()
    )
    if not admin_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only group admins can remove members",
        )
    
    # Prevent removing group creator
    if request.memberId == group.created_by:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Group creator cannot be removed",
        )
    
    member = (
        db.query(GroupMember)
        .filter(
            GroupMember.group_id == request.groupId,
            GroupMember.user_id == request.memberId,
        )
        .first()
    )
    if not member or member.is_removed:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member not found in this group",
        )
    
    # Soft remove member
    member.is_removed = True
    
    # Get member name for system message
    removed_user = db.query(User).filter(User.id == request.memberId).first()
    removed_name = removed_user.name or str(removed_user.mobile) if removed_user else "Someone"
    
    # Add system message
    admin_name = current_user.name or str(current_user.mobile)
    system_msg = Message(
        group_id=group.id,
        sender_id=current_user.id,
        content=f"{admin_name} removed {removed_name}",
        message_type="system"
    )
    db.add(system_msg)
    db.commit()
    db.refresh(system_msg)
    
    # Notify remaining members
    remaining_members = db.query(GroupMember).filter(
        GroupMember.group_id == group.id,
        GroupMember.is_removed == False
    ).all()
    
    message_payload = {
        "type": "new_message",
        "id": system_msg.id,
        "group_id": group.id,
        "sender_id": current_user.id,
        "sender_name": "System",
        "content": system_msg.content,
        "message_type": "system",
        "created_at": to_ist_isoformat(system_msg.created_at)
    }
    
    for m in remaining_members:
        await manager.send_to_user(message_payload, m.user_id)
    
    return {"message": "Member removed from group successfully"}


@router.post("/addGroupMember")
async def add_group_member(
    request: AddGroupMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Add Members to a Group

    Adds one or more users to a group. Only group admins can add members.
    If a user was previously removed (soft-deleted with `is_removed=true`), they
    will be re-activated instead of creating a duplicate record.

    **Authentication:** Required (Bearer token)

    **Request Body:**
    - `groupId` (int): ID of the group
    - `memberIds` (array[int]): List of user IDs to add to the group

    **Response:**
    - `message` (str): Success message
    - `added` (int): Number of members actually added or re-activated

    **Error Responses:**
    - `404`: Group not found
    - `403`: Current user is not an admin of the group
    """
    group = db.query(Group).filter(Group.id == request.groupId).first()
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )

    # Check if current user is admin in this group (and not removed)
    admin_member = (
        db.query(GroupMember)
        .filter(
            GroupMember.group_id == request.groupId,
            GroupMember.user_id == current_user.id,
            GroupMember.is_admin == True,
            GroupMember.is_removed == False,
        )
        .first()
    )
    if not admin_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only group admins can add members",
        )

    # Load existing members (both active and removed)
    existing_members = db.query(GroupMember).filter(
        GroupMember.group_id == request.groupId
    ).all()
    existing_active_ids = {m.user_id for m in existing_members if not m.is_removed}
    existing_removed_by_user = {m.user_id: m for m in existing_members if m.is_removed}

    added_count = 0

    for user_id in request.memberIds:
        # Skip if already active member
        if user_id in existing_active_ids:
            continue

        # Reactivate removed member
        if user_id in existing_removed_by_user:
            member = existing_removed_by_user[user_id]
            member.is_removed = False
            # New members via this API are non-admin by default
            member.is_admin = False
            added_count += 1
            continue

        # Create new membership
        new_member = GroupMember(
            group_id=request.groupId,
            user_id=user_id,
            is_admin=False,
        )
        db.add(new_member)
        added_count += 1

    db.commit()

    # Add system messages for added users
    active_members = db.query(GroupMember).filter(
        GroupMember.group_id == group.id,
        GroupMember.is_removed == False
    ).all()
    
    admin_name = current_user.name or str(current_user.mobile)
    
    for user_id in request.memberIds:
        # Fetch user name
        u = db.query(User).filter(User.id == user_id).first()
        if u:
            u_name = u.name or str(u.mobile)
            system_msg = Message(
                group_id=group.id,
                sender_id=current_user.id,
                content=f"{admin_name} added {u_name}",
                message_type="system"
            )
            db.add(system_msg)
            db.commit()
            db.refresh(system_msg)
            
            payload = {
                "type": "new_message",
                "id": system_msg.id,
                "group_id": group.id,
                "sender_id": current_user.id,
                "sender_name": "System",
                "content": system_msg.content,
                "message_type": "system",
                "created_at": to_ist_isoformat(system_msg.created_at)
            }
            for m in active_members:
                await manager.send_to_user(payload, m.user_id)

    return {
        "message": "Members added to group successfully",
        "added": added_count,
    }


@router.post("/addGroupMemberByMobile")
async def add_group_member_by_mobile(
    request: AddGroupMemberByMobileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Add Members to a Group by Mobile Number

    Adds one or more users to a group using their mobile numbers. Only group admins can add members.
    If a user was previously removed, they will be re-activated. Unknown mobile numbers will be ignored.

    **Authentication:** Required (Bearer token)

    **Request Body:**
    - `groupId` (int): ID of the group
    - `mobileNumbers` (array[int]): List of mobile numbers to add

    **Response:**
    - `message` (str): Success message
    - `added` (int): Number of members added
    - `not_found` (int): Number of mobile numbers not found as registered users
    """
    group = db.query(Group).filter(Group.id == request.groupId).first()
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )

    # Check if current user is admin
    admin_member = (
        db.query(GroupMember)
        .filter(
            GroupMember.group_id == request.groupId,
            GroupMember.user_id == current_user.id,
            GroupMember.is_admin == True,
            GroupMember.is_removed == False,
        )
        .first()
    )
    if not admin_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only group admins can add members",
        )

    # Cast requested mobiles to strings because DB might store str
    request_mobiles = [str(m) for m in request.mobileNumbers]
    users_to_add = db.query(User).filter(User.mobile.in_(request_mobiles)).all()
    user_ids = [u.id for u in users_to_add]

    existing_members = db.query(GroupMember).filter(
        GroupMember.group_id == request.groupId
    ).all()
    existing_active_ids = {m.user_id for m in existing_members if not m.is_removed}
    existing_removed_by_user = {m.user_id: m for m in existing_members if m.is_removed}

    added_count = 0

    for user_id in user_ids:
        if user_id in existing_active_ids:
            continue
        if user_id in existing_removed_by_user:
            member = existing_removed_by_user[user_id]
            member.is_removed = False
            member.is_admin = False
            added_count += 1
            continue

        new_member = GroupMember(
            group_id=request.groupId,
            user_id=user_id,
            is_admin=False,
        )
        db.add(new_member)
        added_count += 1

    db.commit()

    return {
        "message": "Members added to group successfully",
        "added": added_count,
        "not_found": len(request.mobileNumbers) - len(user_ids),
    }


@router.post("/updateGroupProfilePicture")
async def update_group_profile_picture(
    groupId: int = Form(..., description="ID of the group whose profile picture will be updated"),
    profile_picture: UploadFile = File(None, description="Group profile picture image file (jpg, jpeg, png, gif, webp)"),
    group_name: str = Form(None, description="New name for the group"),
    disappearing_duration: Optional[Union[int, bool]] = Form(None, description="Disappearing Duration (0, 86400, 604800, 2592000)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Update Group Profile Picture and/or Group Name

    Updates the profile picture and/or name for a specific group. Only group admins 
    can update group settings. Old group profile pictures are automatically deleted
    when a new one is uploaded.

    **Authentication:** Required (Bearer token)

    **Request (multipart/form-data):**
    - `groupId` (int): ID of the group
    - `group_name` (str, optional): New name for the group
    - `profile_picture` (file, optional): Image file for the group profile picture
      - Allowed formats: jpg, jpeg, png, gif, webp
      - Maximum size: 5MB

    **Response:**
    - `message` (str): Success message
    - `groupId` (int): Group ID
    - `group_name` (str): Updated group name
    - `profile_picture` (str): URL path to the new group profile picture (if updated)

    **Error Responses:**
    - `404`: Group not found
    - `403`: Current user is not an admin of the group
    - `400`: Invalid file type or file too large or no update fields provided
    """
    group = db.query(Group).filter(Group.id == groupId).first()
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )

    # Check if current user is admin in this group (and not removed)
    admin_member = (
        db.query(GroupMember)
        .filter(
            GroupMember.group_id == groupId,
            GroupMember.user_id == current_user.id,
            GroupMember.is_admin == True,
            GroupMember.is_removed == False,
        )
        .first()
    )
    if not admin_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only group admins can update group settings",
        )

    if not group_name and (not profile_picture or not profile_picture.filename) and disappearing_duration is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least group_name, profile_picture, or disappearing_duration must be provided",
        )

    # Update group name if provided
    if group_name:
        group.name = group_name

    # Handle profile picture update if provided
    if profile_picture and profile_picture.filename:
        # Basic image validation
        ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
        MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB

        ext = os.path.splitext(profile_picture.filename.lower())[1]
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid file type. Allowed types: {', '.join(ALLOWED_EXTENSIONS)}",
            )

        file_content = await profile_picture.read()
        file_size = len(file_content)
        if file_size > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File too large. Maximum size is {MAX_FILE_SIZE / (1024*1024)}MB",
            )

        # Generate unique filename
        unique_filename = f"group_{groupId}_{uuid.uuid4().hex[:8]}{ext}"
        file_path = os.path.join(UPLOAD_DIR, unique_filename)

        # Save file
        with open(file_path, "wb") as buffer:
            buffer.write(file_content)

        # Delete old group profile picture if exists
        if group.profile_picture:
            old_file_path = group.profile_picture.replace("/uploads/", UPLOAD_DIR + "/")
            if os.path.exists(old_file_path):
                try:
                    os.remove(old_file_path)
                except Exception:
                    pass

        # Update group profile picture path
        group.profile_picture = f"/uploads/{unique_filename}"

    # Handle disappearing duration update if provided
    if disappearing_duration is not None:
        group.disappearing_duration = disappearing_duration
        
        # Broadcast setting change via WebSocket to all group members
        members = db.query(GroupMember).filter(
            GroupMember.group_id == group.id,
            GroupMember.is_removed == False
        ).all()
        
        update_data = {
            "type": "disappearing_messages_update",
            "id": group.id,
            "receiver_type": "group",
            "duration": disappearing_duration,
            "updated_by": current_user.id
        }
        for member in members:
            await manager.send_to_user(update_data, member.user_id)

    db.commit()

    return {
        "message": "Group updated successfully",
        "groupId": group.id,
        "group_name": group.name,
        "profile_picture": group.profile_picture,
        "disappearing_duration": group.disappearing_duration,
    }


@router.post("/setGroupDisappearingMessages", tags=["Group"])
async def set_group_disappearing_messages(
    request: SetDisappearingMessagesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Set Disappearing Messages Duration for a Group (Dedicated Endpoint)
    """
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
    
    group.disappearing_duration = request.duration
    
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
    
    db.commit()
    return {"message": "Group disappearing message settings updated successfully", "duration": request.duration}


@router.post("/leaveGroup")
async def leave_group(
    request: LeaveGroupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Leave a Group
    
    Removes the current user from the specified group. If the user is an admin 
    and the only admin, another member will be promoted.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `groupId` (int): ID of the group to leave
    
    **Response:**
    - `message` (str): Success message
    
    **Error Responses:**
    - `404`: Group not found or user not a member
    """
    group = db.query(Group).filter(Group.id == request.groupId).first()
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )
    
    member = (
        db.query(GroupMember)
        .filter(
            GroupMember.group_id == request.groupId,
            GroupMember.user_id == current_user.id,
            GroupMember.is_removed == False,
        )
        .first()
    )
    if not member:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="You are not a member of this group",
        )
    
    was_admin = member.is_admin
    was_creator = (current_user.id == group.created_by)
    
    member.is_removed = True
    member.is_admin = False
    
    # Notify remaining members
    remaining_members = db.query(GroupMember).filter(
        GroupMember.group_id == request.groupId,
        GroupMember.is_removed == False
    ).all()
    
    # 1. Send membership update notification
    leave_notification = {
        "type": "group_member_left",
        "groupId": group.id,
        "userId": current_user.id,
        "userName": current_user.name
    }
    
    # 2. Add system message to group history
    system_msg = Message(
        group_id=group.id,
        sender_id=current_user.id,
        content=f"{current_user.name or current_user.mobile} left the group",
        message_type="system"
    )
    db.add(system_msg)
    db.flush() # Get ID and timestamps

    # 3. Create a message payload for the system message
    message_payload = {
        "type": "new_message",
        "id": system_msg.id,
        "group_id": group.id,
        "sender_id": current_user.id,
        "sender_name": "System",
        "sender_mobile": safe_mobile(current_user.mobile),
        "sender_image": None,
        "content": system_msg.content,
        "message_type": "system",
        "created_at": to_ist_isoformat(system_msg.created_at),
        "disappearing_duration": 0
    }
    
    # Send both notifications to remaining members
    for m in remaining_members:
        await manager.send_to_user(leave_notification, m.user_id)
        await manager.send_to_user(message_payload, m.user_id)

    # 4. Handle Admin/Creator Transfer if necessary
    if was_creator or was_admin:
        # Check if the group still has an active admin
        has_other_admin = db.query(GroupMember).filter(
            GroupMember.group_id == group.id,
            GroupMember.is_admin == True,
            GroupMember.is_removed == False
        ).first() is not None

        if was_creator or not has_other_admin:
            # Find the best candidate for the new creator/admin: 
            # 1. Existing admins (if any)
            # 2. Regular members, ordered by join date
            replacement = db.query(GroupMember).filter(
                GroupMember.group_id == group.id,
                GroupMember.is_removed == False
            ).order_by(GroupMember.is_admin.desc(), GroupMember.joined_at.asc()).first()

            if replacement:
                needs_promo_msg = not replacement.is_admin
                replacement.is_admin = True
                
                # If the person leaving was the creator, transfer that status
                if was_creator:
                    group.created_by = replacement.user_id
                
                if needs_promo_msg:
                    # Add system message for promotion
                    promo_name = replacement.user.name or str(replacement.user.mobile)
                    promo_msg = Message(
                        group_id=group.id,
                        sender_id=current_user.id,
                        content=f"{promo_name} is now a group admin",
                        message_type="system"
                    )
                    db.add(promo_msg)
                    db.flush()

                    promo_payload = {
                        "type": "new_message",
                        "id": promo_msg.id,
                        "group_id": group.id,
                        "sender_id": current_user.id,
                        "sender_name": "System",
                        "content": promo_msg.content,
                        "message_type": "system",
                        "created_at": to_ist_isoformat(promo_msg.created_at),
                        "disappearing_duration": 0
                    }
                    for m in remaining_members:
                        await manager.send_to_user(promo_payload, m.user_id)

                # Always notify about potential admin change via WebSocket
                admin_change_notification = {
                    "type": "group_admin_updated",
                    "groupId": group.id,
                    "userId": replacement.user_id,
                    "isAdmin": True
                }
                for m in remaining_members:
                    await manager.send_to_user(admin_change_notification, m.user_id)
        
    db.commit()
    
    return {"message": "You have left the group successfully"}


@router.post("/leaveCommunity")
async def leave_community(
    request: LeaveGroupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Leave a Community (Alias for Leave Group)
    """
    return await leave_group(request, current_user, db)


@router.post("/exitCommunity")
async def exit_community(
    request: LeaveGroupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Exit a Community (Alias for Leave Group)
    """
    return await leave_group(request, current_user, db)


@router.post("/deleteGroup")
async def delete_group(
    request: DeleteGroupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Delete a Group
    
    Deletes the specified group for everyone. Only the group creator can delete a group.
    This also deletes all memberships and messages associated with the group.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `groupId` (int): ID of the group to delete
    
    **Response:**
    - `message` (str): Success message
    
    **Error Responses:**
    - `404`: Group not found
    - `403`: Only the group creator can delete the group
    """
    group = db.query(Group).filter(Group.id == request.groupId).first()
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )
    
    # Check if user is an admin of the group
    admin_member = db.query(GroupMember).filter(
        GroupMember.group_id == request.groupId,
        GroupMember.user_id == current_user.id,
        GroupMember.is_admin == True,
        GroupMember.is_removed == False
    ).first()
    
    if not admin_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only group admins can delete the group",
        )
    
    # Get all members to notify them before deletion
    members = db.query(GroupMember).filter(
        GroupMember.group_id == request.groupId,
        GroupMember.is_removed == False
    ).all()
    
    delete_notification = {
        "type": "group_deleted",
        "groupId": group.id,
        "name": group.name
    }
    for m in members:
        await manager.send_to_user(delete_notification, m.user_id)
    
    # Delete group messages
    db.query(Message).filter(Message.group_id == request.groupId).delete()
    
    # Delete group memberships
    db.query(GroupMember).filter(GroupMember.group_id == request.groupId).delete()
    
    # Delete group
    db.delete(group)
    db.commit()
    
    return {"message": "Group deleted successfully for all members"}


@router.post("/deleteGroupForUser")
async def delete_group_for_user(
    request: DeleteGroupRequest, # Reusing schema since it only needs groupId
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Delete Group Chat for Current User
    
    Removes the group from the current user's chat list. If the user is still a 
    member, they will automatically leave the group first (with notification 
    and system message). This does not delete the group for other users.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `groupId` (int): ID of the group to delete from your chat list
    
    **Response:**
    - `message` (str): Success message
    
    **Error Responses:**
    - `404`: Group not found
    """
    group = db.query(Group).filter(Group.id == request.groupId).first()
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )
    
    # 1. Find membership (active or already removed)
    member = (
        db.query(GroupMember)
        .filter(
            GroupMember.group_id == request.groupId,
            GroupMember.user_id == current_user.id,
        )
        .first()
    )
    if not member:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="You are not a member of this group",
        )
    
    # 2. If user is an active member, perform 'leave group' logic first
    if not member.is_removed:
        was_admin = member.is_admin
        was_creator = (current_user.id == group.created_by)
        
        # Mark as removed now so they don't count in remaining_members
        member.is_removed = True
        member.is_admin = False
            
        # Notify remaining members
        remaining_members = db.query(GroupMember).filter(
            GroupMember.group_id == request.groupId,
            GroupMember.is_removed == False
        ).all()
        
        # membership update notification
        leave_notification = {
            "type": "group_member_left",
            "groupId": group.id,
            "userId": current_user.id,
            "userName": current_user.name
        }
        
        # Add system message to group history
        system_msg = Message(
            group_id=group.id,
            sender_id=current_user.id,
            content=f"{current_user.name or current_user.mobile} left the group",
            message_type="system"
        )
        db.add(system_msg)
        db.flush() 

        # message payload for the system message
        message_payload = {
            "type": "new_message",
            "id": system_msg.id,
            "group_id": group.id,
            "sender_id": current_user.id,
            "sender_name": "System",
            "sender_mobile": safe_mobile(current_user.mobile),
            "sender_image": None,
            "content": system_msg.content,
            "message_type": "system",
            "created_at": to_ist_isoformat(system_msg.created_at),
            "disappearing_duration": 0
        }
        
        # Send both notifications to remaining members
        for m in remaining_members:
            await manager.send_to_user(leave_notification, m.user_id)
            await manager.send_to_user(message_payload, m.user_id)

        # Handle promotion/transfer logic
        if was_creator or was_admin:
            has_other_admin = db.query(GroupMember).filter(
                GroupMember.group_id == group.id,
                GroupMember.is_admin == True,
                GroupMember.is_removed == False
            ).first() is not None

            if was_creator or not has_other_admin:
                replacement = db.query(GroupMember).filter(
                    GroupMember.group_id == group.id,
                    GroupMember.is_removed == False
                ).order_by(GroupMember.is_admin.desc(), GroupMember.joined_at.asc()).first()

                if replacement:
                    needs_promo_msg = not replacement.is_admin
                    replacement.is_admin = True
                    
                    if was_creator:
                        group.created_by = replacement.user_id
                    
                    if needs_promo_msg:
                        promo_name = replacement.user.name or str(replacement.user.mobile)
                        promo_msg = Message(
                            group_id=group.id,
                            sender_id=current_user.id,
                            content=f"{promo_name} is now a group admin",
                            message_type="system"
                        )
                        db.add(promo_msg)
                        db.flush()

                        promo_payload = {
                            "type": "new_message",
                            "id": promo_msg.id,
                            "group_id": group.id,
                            "sender_id": current_user.id,
                            "sender_name": "System",
                            "content": promo_msg.content,
                            "message_type": "system",
                            "created_at": to_ist_isoformat(promo_msg.created_at),
                            "disappearing_duration": 0
                        }
                        for m in remaining_members:
                            await manager.send_to_user(promo_payload, m.user_id)

                    admin_change_notification = {
                        "type": "group_admin_updated",
                        "groupId": group.id,
                        "userId": replacement.user_id,
                        "isAdmin": True
                    }
                    for m in remaining_members:
                        await manager.send_to_user(admin_change_notification, m.user_id)
            
    # 3. Finalize removal and set cleared_at to now
    member.is_removed = True
    member.cleared_at = func.now()
    
    db.commit()
    
    return {"message": "Group left and deleted from your chat list successfully"}


@router.post("/clearGroupChatHistory")
async def clear_group_chat_history(
    request: GroupInfoRequest, # Reusing schema since it only needs id
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Clear Group Chat History for Current User
    
    Clears all messages in the specified group for the current user.
    The user remains a member of the group, but old messages will not be visible.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `id` (int): ID of the group to clear history for
    
    **Response:**
    - `message` (str): Success message
    
    **Error Responses:**
    - `404`: Group not found or user not a member
    """
    member = (
        db.query(GroupMember)
        .filter(
            GroupMember.group_id == request.id,
            GroupMember.user_id == current_user.id,
            GroupMember.is_removed == False,
        )
        .first()
    )
    if not member:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found or you are not a member",
        )
    
    member.cleared_at = func.now()
    db.commit()
    
    return {"message": "Group chat history cleared successfully"}


@router.post("/toggleGroupAdmin")
async def toggle_group_admin(
    request: ToggleGroupAdminRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Toggle Admin Status for a Group Member
    
    Promotes a member to admin or demotes an admin to a regular member.
    Only existing group admins can perform this action.
    Group creator's admin status cannot be changed.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `groupId` (int): ID of the group
    - `memberId` (int): ID of the member whose status is being changed
    - `isAdmin` (bool): True to make admin, False to remove admin
    
    **Response:**
    - `message` (str): Success message
    
    **Error Responses:**
    - `404`: Group or member not found
    - `403`: Current user is not an admin of the group
    - `400`: Cannot change admin status of the group creator
    """
    group = db.query(Group).filter(Group.id == request.groupId).first()
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )
    
    # Check if current user is admin in this group (and not removed)
    admin_member = (
        db.query(GroupMember)
        .filter(
            GroupMember.group_id == request.groupId,
            GroupMember.user_id == current_user.id,
            GroupMember.is_admin == True,
            GroupMember.is_removed == False,
        )
        .first()
    )
    if not admin_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only group admins can change admin status of members",
        )
    
    # Prevent changing admin status of group creator
    if request.memberId == group.created_by:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admin status of group creator cannot be changed",
        )
    
    # Find the member to update
    member = (
        db.query(GroupMember)
        .filter(
            GroupMember.group_id == request.groupId,
            GroupMember.user_id == request.memberId,
            GroupMember.is_removed == False,
        )
        .first()
    )
    if not member:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member not found in this group",
        )
    
    # Update status
    member.is_admin = request.isAdmin
    db.commit()
    
    # Notify group members via WebSocket
    update_data = {
        "type": "group_admin_toggle",
        "groupId": group.id,
        "memberId": request.memberId,
        "isAdmin": request.isAdmin,
        "updatedBy": current_user.id
    }
    
    members = db.query(GroupMember).filter(
        GroupMember.group_id == request.groupId,
        GroupMember.is_removed == False
    ).all()
    
    for m in members:
        await manager.send_to_user(update_data, m.user_id)
        
    status_text = "promoted to admin" if request.isAdmin else "removed from admin"
    
    # Add system message
    target_user = db.query(User).filter(User.id == request.memberId).first()
    target_name = target_user.name or str(target_user.mobile) if target_user else "Someone"
    admin_name = current_user.name or str(current_user.mobile)
    
    system_content = f"{admin_name} " + (f"made {target_name} an admin" if request.isAdmin else f"removed {target_name} as admin")
    
    system_msg = Message(
        group_id=group.id,
        sender_id=current_user.id,
        content=system_content,
        message_type="system"
    )
    db.add(system_msg)
    db.commit()
    db.refresh(system_msg)
    
    message_payload = {
        "type": "new_message",
        "id": system_msg.id,
        "group_id": group.id,
        "sender_id": current_user.id,
        "sender_name": "System",
        "content": system_msg.content,
        "message_type": "system",
        "created_at": to_ist_isoformat(system_msg.created_at)
    }
    
    for m in members:
        await manager.send_to_user(message_payload, m.user_id)
        
    return {"message": f"Member {status_text} successfully"}


@router.post("/groupSharedContent", response_model=GetChatsByMobileResponse)
async def get_group_shared_content(
    request: GroupSharedContentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get Shared Content (Media, Links, Docs) for a Group

    Returns messages filtered by content type (media, links, or docs) for a specific group.
    Only group members can access this information.

    **Authentication:** Required (Bearer token)

    **Request Body:**
    - `groupId` (int): ID of the group
    - `contentType` (str): One of "media", "links", "docs"
    - `page` (int, optional): Page number (default: 1, page size: 50)

    **Response:**
    - `messages` (array): List of filtered messages
    - `total` (int): Total count of matching items
    - `page` (int): Current page
    """
    # Verify group exists
    group = db.query(Group).filter(Group.id == request.groupId).first()
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found"
        )
    
    # Verify user is a member
    membership = db.query(GroupMember).filter(
        GroupMember.group_id == request.groupId,
        GroupMember.user_id == current_user.id,
        GroupMember.is_removed == False
    ).first()
    
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this group"
        )

    # Base query for messages
    query = db.query(Message).filter(
        Message.group_id == request.groupId,
        Message.is_deleted == False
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

    # Apply cleared_at filter if user cleared chat history
    if membership.cleared_at:
        query = query.filter(Message.created_at > membership.cleared_at)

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
            file=file_data
        ))

    return GetChatsByMobileResponse(
        messages=message_responses,
        total=total,
        page=request.page
    )
