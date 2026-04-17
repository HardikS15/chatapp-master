from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_
from database import get_db
from models import User, Message, Chat, MessageRead, Call, CallStatus, Group, GroupMember, MessageDelivery, BlockedUser
from auth import SECRET_KEY, ALGORITHM
from jose import JWTError, jwt
from websocket_manager import manager
from utils import to_ist_isoformat, IST, safe_mobile, get_full_url
from datetime import datetime
import json
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="", tags=["WebSocket"])

async def get_user_from_token(token: str, db: Session) -> User:
    """Verify WebSocket token and return user"""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("id")
        
        if user_id is None:
            raise ValueError("Invalid token: missing user ID")
        
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            raise ValueError("User not found")
        
        if user.account_status != "Active":
            raise ValueError("Account is not active")
        
        return user
    except JWTError:
        raise ValueError("Invalid token: JWT decode error")

import asyncio
from concurrent.futures import ThreadPoolExecutor

# Re-use pool for thread offloading
executor = ThreadPoolExecutor(max_workers=50)

def get_fresh_db():
    return next(get_db())

@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    token: str = Query(None),
    qr_session_id: str = Query(None)
):
    """WebSocket endpoint with optimized concurrency as per user request"""
    # Quick auth check outside the main loop
    db_auth = get_fresh_db()
    try:
        if not token:
            # Fallback auth detection
            auth_header = websocket.headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                token = auth_header.replace("Bearer ", "").strip()
            elif auth_header:
                token = auth_header.strip()
            
            if not token:
                query_string = str(websocket.url.query)
                if query_string and "token=" in query_string:
                    token = query_string.split("token=")[1].split("&")[0]
        
        if not token:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        user = await get_user_from_token(token, db_auth)
    except Exception as e:
        logger.error(f"WS Auth failed: {e}")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    finally:
        db_auth.close()
        
    await manager.connect(websocket, user.id, qr_session_id)
    
    # Pre-cache constant data
    user_id = user.id
    
    try:
        await manager.send_personal_message({
            "type": "connection",
            "message": "Connected successfully",
            "user_id": user_id
        }, websocket)
        
        while True:
            data = await websocket.receive_json()
            message_type = data.get("type")
            
            if message_type == "ping":
                await manager.send_personal_message({
                    "type": "pong",
                    "timestamp": to_ist_isoformat(datetime.now(IST))
                }, websocket)
                continue

            # Offload complex logic to non-blocking tasks
            asyncio.create_task(handle_ws_message(user_id, data, websocket))
            
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.error(f"WS Loop error: {e}")
    finally:
        manager.disconnect(websocket)

@router.websocket("/ws/qr/{qr_token}")
async def websocket_qr_endpoint(
    websocket: WebSocket,
    qr_token: str
):
    """WebSocket endpoint for QR code login"""
    try:
        await manager.connect_qr(websocket, qr_token)
        
        while True:
            data = await websocket.receive_json()
            # If the client wants to ping to keep alive
            message_type = data.get("type")
            if message_type == "ping":
                await manager.send_to_qr_local(qr_token, {
                    "type": "pong",
                    "timestamp": to_ist_isoformat(datetime.now(IST))
                })
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.error(f"WS QR Loop error: {e}")
    finally:
        manager.disconnect_qr(qr_token)

async def handle_ws_message(user_id: int, data: dict, websocket: WebSocket):
    """Worker to handle messages outside the receive loop for zero latency"""
    message_type = data.get("type")
    if not message_type:
        return

    db = get_fresh_db()
    try:
        if message_type == "typing":
            receiver_id = data.get("receiver_id")
            if receiver_id:
                # Optimized block check
                def check_blocked():
                    return db.query(BlockedUser).filter(
                        or_(
                            and_(BlockedUser.blocker_id == user_id, BlockedUser.blocked_id == receiver_id),
                            and_(BlockedUser.blocker_id == receiver_id, BlockedUser.blocked_id == user_id)
                        )
                    ).first()
                
                is_blocked = await asyncio.to_thread(check_blocked)
                if not is_blocked:
                    await manager.send_to_user({
                        "type": "typing",
                        "sender_id": user_id,
                        "receiver_id": receiver_id,
                        "is_typing": data.get("is_typing", False)
                    }, receiver_id)

        elif message_type == "read_receipt":
            message_ids = data.get("message_ids", [])
            if message_ids:
                notification_data = await asyncio.to_thread(process_read_receipt_bulk, user_id, message_ids, db)
                for s_id, receipt in notification_data:
                    await manager.send_to_user(receipt, s_id)

        elif message_type == "delivered_receipt":
            message_ids = data.get("message_ids", [])
            if message_ids:
                notification_data = await asyncio.to_thread(process_delivery_receipt_bulk, user_id, message_ids, db)
                for s_id, receipt in notification_data:
                    await manager.send_to_user(receipt, s_id)

        elif message_type.startswith("call_") or message_type in ["ice_candidate", "accepted", "answer", "offer", "ringing"]:
            # Handle call logic (existing logic offloaded to thread)
            await handle_call_messages(user_id, data, db, websocket)

    except Exception as e:
        logger.error(f"Worker error for {message_type}: {e}")
    finally:
        db.close()

def process_read_receipt_bulk(user_id: int, message_ids: list, db: Session):
    """Perform bulk database updates for read receipts"""
    messages = db.query(Message).filter(Message.id.in_(message_ids)).all()
    sender_notifications = {}
    
    for message in messages:
        authorized = False
        if message.group_id:
            membership = db.query(GroupMember).filter(
                GroupMember.group_id == message.group_id,
                GroupMember.user_id == user_id,
                GroupMember.is_removed == False
            ).first()
            if membership: authorized = True
        elif message.receiver_id == user_id:
            authorized = True
            
        if authorized:
            if not message.group_id:
                message.is_read = True
            
            existing = db.query(MessageRead).filter(
                MessageRead.message_id == message.id, MessageRead.user_id == user_id
            ).first()
            if not existing:
                db.add(MessageRead(message_id=message.id, user_id=user_id))
            
            if message.sender_id != user_id:
                s_id = message.sender_id
                if s_id not in sender_notifications:
                    sender_notifications[s_id] = (message.group_id, [])
                sender_notifications[s_id][1].append(message.id)
    
    db.commit()
    
    results = []
    for s_id, (g_id, m_ids) in sender_notifications.items():
        results.append((s_id, {
            "type": "read_receipt",
            "message_ids": m_ids,
            "read_by": user_id,
            "sender_id": s_id,
            "group_id": g_id
        }))
    return results

def process_delivery_receipt_bulk(user_id: int, message_ids: list, db: Session):
    """Perform bulk database updates for delivery receipts"""
    messages = db.query(Message).filter(Message.id.in_(message_ids)).all()
    sender_notifications = {}
    now = datetime.now(IST)
    
    for message in messages:
        authorized = False
        if message.group_id:
            membership = db.query(GroupMember).filter(
                GroupMember.group_id == message.group_id,
                GroupMember.user_id == user_id,
                GroupMember.is_removed == False
            ).first()
            if membership: authorized = True
        elif message.receiver_id == user_id:
            authorized = True
            
        if authorized:
            if not message.is_delivered:
                message.is_delivered = True
                message.delivered_at = now
            
            existing = db.query(MessageDelivery).filter(
                MessageDelivery.message_id == message.id, MessageDelivery.user_id == user_id
            ).first()
            if not existing:
                db.add(MessageDelivery(message_id=message.id, user_id=user_id))
            
            if message.sender_id != user_id:
                s_id = message.sender_id
                if s_id not in sender_notifications:
                    sender_notifications[s_id] = (message.group_id, [])
                sender_notifications[s_id][1].append(message.id)
    
    db.commit()
    
    results = []
    for s_id, (g_id, m_ids) in sender_notifications.items():
        results.append((s_id, {
            "type": "delivery_receipt",
            "message_ids": m_ids,
            "delivered_to": user_id,
            "sender_id": s_id,
            "group_id": g_id
        }))
    return results

async def handle_call_messages(user_id: int, data: dict, db: Session, websocket: WebSocket):
    """Offloaded call signaling logic"""
    message_type = data.get("type")
    
    # Unified target identification: find who we are sending this to
    # CRITICAL: We MUST NOT use caller_id as a target if it's the sender's own ID
    receiver_id = data.get("receiver_id") or data.get("receiverId") or data.get("peer_id") or data.get("target_id")
    
    # Track group_id context if provided so server knows user is in the room
    group_id_ctx = data.get("group_id")
    if group_id_ctx:
        await manager.join_room(str(group_id_ctx), websocket)
        
    # FIX: Also track call_id context for 1-on-1 calls so implicit drops broadcast user_left
    if data.get("call_id"):
        await manager.join_room(f"call_{data.get('call_id')}", websocket)
    
    # If no direct receiver_id, check caller_id but ONLY if it's not the sender
    caller_id = data.get("caller_id")
    target_id = receiver_id
    if not target_id and caller_id:
        try:
            if int(caller_id) != user_id:
                target_id = caller_id
        except (ValueError, TypeError):
            pass

    call_id = data.get("call_id")
    
    logger.info(f"Signaling: User {user_id} sending {message_type} to Target {target_id} (Call: {call_id})")
    
    if message_type == "call_initiate":
        receiver_id = data.get("receiver_id")
        if not receiver_id: return

        # FIX 1: Resolve receiver by user_id OR mobile number
        result = await asyncio.to_thread(initiate_call_db, user_id, receiver_id, data.get("call_type", "audio"), db)
        if "error" in result:
            await manager.send_personal_message({"type": "error", "message": result["error"]}, websocket)
        else:
            resolved_receiver_id = result["resolved_receiver_id"]

            # Notify receiver
            incoming_payload = {
                "type": "call_incoming",
                "call_id": result["call_id"],
                "caller_id": user_id,
                "caller_name": result["caller_name"],
                "caller_mobile": result["caller_mobile"],
                "call_type": result["call_type"]
            }
            if "receiver_type" in data:
                incoming_payload["receiver_type"] = data["receiver_type"]

            # --- Group call enrichment: fetch group_image and participants from DB ---
            group_id = data.get("group_id")
            if group_id:
                incoming_payload["group_id"] = group_id
                incoming_payload["group_name"] = data.get("group_name")

                def fetch_group_info(gid):
                    group = db.query(Group).filter(Group.id == gid).first()
                    if not group:
                        return None, []
                    members = (
                        db.query(User)
                        .join(GroupMember, GroupMember.user_id == User.id)
                        .filter(
                            GroupMember.group_id == gid,
                            GroupMember.is_removed == False
                        )
                        .all()
                    )
                    return group, members

                group_obj, group_members = await asyncio.to_thread(fetch_group_info, group_id)

                if group_obj:
                    # Override group_name from DB if not provided in payload
                    if not incoming_payload.get("group_name"):
                        incoming_payload["group_name"] = group_obj.name
                    # Full URL for group image
                    incoming_payload["group_image"] = get_full_url(group_obj.profile_picture)

                # Participants array (optional better UX)
                participants = [
                    {
                        "id": u.id,
                        "name": u.name or f"User {u.id}",
                        "image": get_full_url(u.profile_picture)
                    }
                    for u in group_members
                ]
                incoming_payload["participants"] = participants
                # Also send as group_call_incoming for Flutter compatibility
                incoming_payload["type"] = "group_call_incoming"

                # FIX 2: Fan-out group call_incoming to EVERY member except the caller
                logger.info(f"Group call from {user_id}: fanning out to {len(group_members)} members in group {group_id}")
                for member in group_members:
                    if member.id != user_id:
                        await manager.send_to_user(incoming_payload, member.id)
            else:
                # --- End group call enrichment --- (individual call)
                await manager.send_to_user(incoming_payload, resolved_receiver_id)

            # Response to caller
            await manager.send_personal_message({
                "type": "call_initiated",
                "call_id": result["call_id"],
                "receiver_id": resolved_receiver_id
            }, websocket)

    elif message_type == "call_ringing":
        if call_id and target_id:
            await asyncio.to_thread(update_call_status, call_id, CallStatus.RINGING, db)
            data["sender_id"] = user_id
            await manager.send_to_user(data, target_id)

    elif message_type == "call_offer":
        if target_id:
            data["sender_id"] = user_id
            # Keep description fallback if missing
            if "description" not in data and "sdp" in data:
                data["description"] = data["sdp"]
            await manager.send_to_user(data, target_id)

    elif message_type == "call_answer":
        if call_id and target_id:
            await asyncio.to_thread(update_call_status, call_id, CallStatus.ONGOING, db, started=True)
            data["sender_id"] = user_id
            if "description" not in data and "sdp" in data:
                data["description"] = data["sdp"]
            await manager.send_to_user(data, target_id)

    elif message_type == "call_accepted":
        if target_id:
            # Ensure sender_id is present so receiver knows who accepted
            if "sender_id" not in data: data["sender_id"] = user_id
            await manager.send_to_user(data, target_id)

    elif message_type == "ice_candidate":
        if target_id:
            data["sender_id"] = user_id
            await manager.send_to_user(data, target_id)

    elif message_type in ["call_reject", "call_end", "call_missed"]:
        if target_id and call_id:
            status_map = {"call_reject": CallStatus.REJECTED, "call_end": CallStatus.ENDED, "call_missed": CallStatus.MISSED}
            await asyncio.to_thread(update_call_status, call_id, status_map[message_type], db, ended=True)
            data["sender_id"] = user_id
            data["done_by"] = user_id
            await manager.send_to_user(data, target_id)
            await manager.leave_room(f"call_{call_id}", websocket)

    elif message_type in ["participant_added", "join_room"]:
        group_id = str(data.get("group_id") or data.get("room_id") or data.get("call_id") or data.get("target_id", ""))
        
        # If target_id is present in participant_added, forward the raw full JSON directly to that user
        if target_id and message_type == "participant_added":
            data["sender_id"] = user_id
            await manager.send_to_user(data, target_id)
            return

        if group_id:
            logger.info(f"User {user_id} joining room {group_id}")
            await manager.join_room(group_id, websocket)
            
            def get_user_name():
                u = db.query(User).filter(User.id == user_id).first()
                return u.name if u else f"User {user_id}"
            user_name = await asyncio.to_thread(get_user_name)
            
            participant_ids = manager.get_room_participants(group_id)
            
            # Broadcast participant_added to everyone else in the room
            await manager.send_to_room(group_id, {
                "type": "participant_added",
                "user_id": user_id,
                "user_name": user_name,
                "total_participants": len(participant_ids),
                "participants_list": participant_ids,
                "group_id": group_id
            }, exclude_websocket=websocket)
            
            # Initial Sync: Send participants_list to the user who just joined
            participants_data = []
            if participant_ids:
                def get_users():
                    return db.query(User).filter(User.id.in_(participant_ids)).all()
                users_in_room = await asyncio.to_thread(get_users)
                for u in users_in_room:
                    participants_data.append({"id": u.id, "name": u.name or f"User {u.id}"})
            
            await manager.send_personal_message({
                "type": "participants_list",
                "participants": participants_data,
                "total_participants": len(participant_ids),
                "group_id": group_id
            }, websocket)

    elif message_type in ["user_left", "leave_room"]:
        group_id = str(data.get("group_id") or data.get("room_id") or data.get("call_id") or data.get("target_id", ""))
        if group_id:
            logger.info(f"User {user_id} leaving room {group_id}")
            await manager.leave_room(group_id, websocket)
            
            participant_ids = manager.get_room_participants(group_id)
            
            await manager.send_to_room(group_id, {
                "type": "user_left",
                "user_id": user_id,
                "total_participants": len(participant_ids),
                "group_id": group_id
            })

    elif message_type == "call_end_for_all":
        if target_id:
            logger.info(f"Routing call_end_for_all from {user_id} to {target_id}")
            await manager.send_to_user({"type": "call_end_for_all", "call_id": call_id, "done_by": user_id}, target_id)
            
    # Generic fallback for ALL signaling types (important for Mesh/Flutter/Custom)
    elif target_id:
        if "sender_id" not in data: data["sender_id"] = user_id
        await manager.send_to_user(data, target_id)

def initiate_call_db(user_id, receiver_id, call_type, db):
    # FIX 1: Look up receiver by user_id first, then fall back to mobile number
    receiver = db.query(User).filter(User.id == receiver_id).first()
    if receiver is None:
        # receiver_id might be a mobile number string sent by Flutter
        receiver = db.query(User).filter(User.mobile == str(receiver_id)).first()
    if not receiver:
        return {"error": "Receiver not found"}

    resolved_receiver_id = receiver.id

    blocked = db.query(BlockedUser).filter(or_(and_(BlockedUser.blocker_id == user_id, BlockedUser.blocked_id == resolved_receiver_id), and_(BlockedUser.blocker_id == resolved_receiver_id, BlockedUser.blocked_id == user_id))).first()
    if blocked: return {"error": "Cannot initiate call (Blocked)"}

    caller = db.query(User).filter(User.id == user_id).first()
    new_call = Call(caller_id=user_id, receiver_id=resolved_receiver_id, call_type=call_type, status=CallStatus.INITIATED)
    db.add(new_call)
    db.commit()
    db.refresh(new_call)
    return {
        "call_id": new_call.id,
        "caller_name": caller.name or f"User {user_id}",
        "caller_mobile": safe_mobile(caller.mobile),
        "call_type": call_type,
        "resolved_receiver_id": resolved_receiver_id,  # always an int user_id
    }

def update_call_status(call_id, status, db, started=False, ended=False):
    call = db.query(Call).filter(Call.id == call_id).first()
    if call:
        call.status = status
        if started: call.started_at = datetime.now(IST)
        if ended: call.ended_at = datetime.now(IST)
        db.commit()
