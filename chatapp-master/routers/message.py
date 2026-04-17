from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from database import get_db
from models import Message, MessageRead, User
from schemas import MessageInfoResponse
from auth import get_current_user
from utils import to_ist

router = APIRouter(prefix="", tags=["Message"])

@router.get("/messageInfo", response_model=MessageInfoResponse)
async def get_message_info(
    id: int = Query(..., description="Message ID"),
    db: Session = Depends(get_db)
):
    """
    Get Detailed Information About a Message
    
    Retrieves comprehensive information about a specific message, including which users 
    have read it. Useful for displaying read receipts and message details.
    
    **Query Parameters:**
    - `id` (int): Message ID to retrieve information for
    
    **Response:**
    - `id` (int): Message ID
    - `sender_id` (int): ID of message sender
    - `receiver_id` (int, nullable): ID of message receiver (null for group messages)
    - `content` (str): Message content
    - `message_type` (str): Type of message (text, image, file, etc.)
    - `is_read` (bool): Whether message has been read
    - `created_at` (datetime): Message creation timestamp
    - `read_by` (array[int]): List of user IDs who have read this message
    
    **Example Request:**
    ```
    GET /messageInfo?id=456
    ```
    
    **Example Response:**
    ```json
    {
        "id": 456,
        "sender_id": 3,
        "receiver_id": 5,
        "content": "Hello!",
        "message_type": "text",
        "is_read": true,
        "created_at": "2024-01-01T12:00:00",
        "read_by": [5]
    }
    ```
    
    **Error Responses:**
    - `404`: Message not found
    
    **Note:**
    - `read_by` array contains user IDs who have marked the message as read
    - For group messages, `receiver_id` will be null
    """
    message = db.query(Message).filter(Message.id == id).first()
    
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found"
        )
    
    # Get list of users who read the message
    read_records = db.query(MessageRead).filter(MessageRead.message_id == id).all()
    read_by = [record.user_id for record in read_records]
    
    return MessageInfoResponse(
        id=message.id,
        sender_id=message.sender_id,
        receiver_id=message.receiver_id,
        content=message.content,
        message_type=message.message_type,
        is_read=message.is_read,
        created_at=to_ist(message.created_at),
        read_by=read_by
    )

