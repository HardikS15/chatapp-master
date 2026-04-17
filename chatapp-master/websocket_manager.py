from typing import Dict, Set
from fastapi import WebSocket
import logging

logger = logging.getLogger(__name__)

class ConnectionManager:
    """Manages WebSocket connections for real-time messaging"""
    
    def __init__(self):
        # Map user_id to set of WebSocket connections (user can have multiple connections)
        self.active_connections: Dict[int, Set[WebSocket]] = {}
        # Map WebSocket to user_id for quick lookup
        self.websocket_to_user: Dict[WebSocket, int] = {}
        # Map QR tokens to "Waiting" WebSockets (before login)
        self.qr_connections: Dict[str, WebSocket] = {}
        # Map QR session IDs to "Main" WebSockets (after login)
        self.qr_to_main_websockets: Dict[str, Set[WebSocket]] = {}
        # Map WebSocket back to its QR session ID for cleanup
        self.websocket_to_qr: Dict[WebSocket, str] = {}
        
        # Map group_id/call_id to set of active WebSocket connections
        self.active_rooms: Dict[str, Set[WebSocket]] = {}
        # Track which rooms a WebSocket is in for cleanup
        self.websocket_to_rooms: Dict[WebSocket, Set[str]] = {}
        
        # Unique ID for this server instance
        import uuid
        self.instance_id: str = str(uuid.uuid4())[:8]
    
    async def connect(self, websocket: WebSocket, user_id: int, qr_session_id: str = None):
        """Accept a new WebSocket connection and associate it with a user"""
        await websocket.accept()
        
        if user_id not in self.active_connections:
            self.active_connections[user_id] = set()
        
        self.active_connections[user_id].add(websocket)
        self.websocket_to_user[websocket] = user_id

        if qr_session_id:
            if qr_session_id not in self.qr_to_main_websockets:
                self.qr_to_main_websockets[qr_session_id] = set()
            self.qr_to_main_websockets[qr_session_id].add(websocket)
            self.websocket_to_qr[websocket] = qr_session_id
        
        logger.info(f"User {user_id} connected (QR Session: {qr_session_id}). Total local user connections: {len(self.active_connections[user_id])}")
    
    def disconnect(self, websocket: WebSocket):
        """Remove a WebSocket connection"""
        user_id = self.websocket_to_user.get(websocket)
        qr_sid = self.websocket_to_qr.get(websocket)
        
        if user_id:
            if user_id in self.active_connections:
                self.active_connections[user_id].discard(websocket)
                if not self.active_connections[user_id]:
                    del self.active_connections[user_id]
            del self.websocket_to_user[websocket]

        if qr_sid:
            if qr_sid in self.qr_to_main_websockets:
                self.qr_to_main_websockets[qr_sid].discard(websocket)
                if not self.qr_to_main_websockets[qr_sid]:
                    del self.qr_to_main_websockets[qr_sid]
            del self.websocket_to_qr[websocket]

        # Cleanup room connections and broadcast implicit leaves
        rooms_to_leave = list(self.websocket_to_rooms.get(websocket, set()))
        if websocket in self.websocket_to_rooms:
            del self.websocket_to_rooms[websocket]

        for room_id in rooms_to_leave:
            if room_id in self.active_rooms:
                self.active_rooms[room_id].discard(websocket)
                if not self.active_rooms[room_id]:
                    del self.active_rooms[room_id]
                
                # Implicit broadcast user_left
                if user_id:
                    import asyncio
                    p_ids = self.get_room_participants(room_id)
                    message = {
                        "type": "user_left",
                        "user_id": user_id,
                        "total_participants": len(p_ids),
                        "group_id": room_id
                    }
                    try:
                        loop = asyncio.get_running_loop()
                        loop.create_task(self.send_to_room(room_id, message))
                    except RuntimeError:
                        pass # if not in an event loop

        logger.info(f"User {user_id} disconnected.")
    
    async def join_room(self, room_id: str, websocket: WebSocket):
        """Add a WebSocket to a room"""
        if room_id not in self.active_rooms:
            self.active_rooms[room_id] = set()
        self.active_rooms[room_id].add(websocket)
        
        if websocket not in self.websocket_to_rooms:
            self.websocket_to_rooms[websocket] = set()
        self.websocket_to_rooms[websocket].add(room_id)

    async def leave_room(self, room_id: str, websocket: WebSocket):
        """Remove a WebSocket from a room"""
        if room_id in self.active_rooms:
            self.active_rooms[room_id].discard(websocket)
            if not self.active_rooms[room_id]:
                del self.active_rooms[room_id]
                
        if websocket in self.websocket_to_rooms and room_id in self.websocket_to_rooms[websocket]:
            self.websocket_to_rooms[websocket].discard(room_id)

    def get_room_participants(self, room_id: str) -> list:
        """Get unique user IDs in a room"""
        participants = set()
        websockets = self.active_rooms.get(room_id, set())
        for ws in websockets:
            uid = self.websocket_to_user.get(ws)
            if uid: participants.add(uid)
        return list(participants)

    async def send_to_room(self, room_id: str, message: dict, exclude_websocket: WebSocket = None):
        """Send message to all websockets in a room"""
        websockets = self.active_rooms.get(room_id, set())
        if not websockets:
            return
            
        import asyncio
        async def send_and_handle(ws: WebSocket):
            if exclude_websocket and ws == exclude_websocket:
                return
            try:
                await ws.send_json(message)
            except Exception as e:
                # Synchronous disconnect might fail or be weird inside async, but let manager handle dropped connections naturally later
                pass

        await asyncio.gather(*(send_and_handle(ws) for ws in list(websockets)), return_exceptions=True)
    
    async def send_personal_message(self, message: dict, websocket: WebSocket):
        """Send a message to a specific WebSocket connection"""
        try:
            await websocket.send_json(message)
        except Exception as e:
            logger.error(f"Error sending message to WebSocket: {e}")
            self.disconnect(websocket)
            
    async def connect_qr(self, websocket: WebSocket, qr_token: str):
        await websocket.accept()
        self.qr_connections[qr_token] = websocket
        
    def disconnect_qr(self, qr_token: str):
        if qr_token in self.qr_connections:
            del self.qr_connections[qr_token]

    async def send_to_qr_local(self, qr_token: str, message: dict):
        # 1. Check waiting screen connections
        if qr_token in self.qr_connections:
            ws = self.qr_connections[qr_token]
            try:
                await ws.send_json(message)
            except Exception as e:
                self.disconnect_qr(qr_token)

        # 2. Check main chat connections linked to this QR session
        if qr_token in self.qr_to_main_websockets:
            import asyncio
            for ws in list(self.qr_to_main_websockets[qr_token]):
                try:
                    await ws.send_json(message)
                except Exception as e:
                    self.disconnect(ws)

    async def send_to_qr(self, qr_token: str, message: dict):
        from rabbitmq_manager import rabbitmq_manager
        packet = {
            "routing_type": "qr",
            "qr_token": qr_token,
            "payload": message
        }
        await rabbitmq_manager.publish(packet)
    
    async def send_to_user_local(self, message: dict, user_id: int):
        """Send only to local connections on this instance"""
        if user_id in self.active_connections:
            connections = list(self.active_connections[user_id])
            if not connections:
                return

            import asyncio
            async def send_and_handle(ws: WebSocket):
                try:
                    await ws.send_json(message)
                except Exception as e:
                    self.disconnect(ws)

            await asyncio.gather(*(send_and_handle(ws) for ws in connections), return_exceptions=True)

    async def send_to_user(self, message: dict, user_id: int):
        """Broadly send to user across all server instances with local priority"""
        # Always deliver locally first for near-zero signaling latency
        await self.send_to_user_local(message, user_id)
        
        from rabbitmq_manager import rabbitmq_manager
        packet = {
            "routing_type": "user",
            "target_id": user_id,
            "payload": message,
            "origin_instance": self.instance_id # Mark the sender instance
        }
        await rabbitmq_manager.publish(packet)

    async def broadcast_message(self, message: dict, sender_id: int, receiver_id: int):
        """Broadcast a message to both sender and receiver globally"""
        await self.send_to_user(message, receiver_id)
        if sender_id != receiver_id:
            await self.send_to_user(message, sender_id)
    
    async def process_rabbitmq_packet(self, packet: dict):
        """Handle incoming packet from RabbitMQ exchange"""
        r_type = packet.get("routing_type")
        payload = packet.get("payload")
        
        if r_type == "user":
            t_id = packet.get("target_id")
            # Only send if it's NOT from this instance (local send already happened)
            if t_id and packet.get("origin_instance") != self.instance_id:
                await self.send_to_user_local(payload, int(t_id))
        elif r_type == "qr":
            qr_token = packet.get("qr_token")
            if qr_token:
                await self.send_to_qr_local(qr_token, payload)

    def is_user_online(self, user_id: int) -> bool:
        """Check if a user has any active connections on THIS instance"""
        return user_id in self.active_connections and len(self.active_connections[user_id]) > 0
    
    def get_online_users(self) -> Set[int]:
        """Get set of all online user IDs on this instance"""
        return set(self.active_connections.keys())

# Global connection manager instance
manager = ConnectionManager()

