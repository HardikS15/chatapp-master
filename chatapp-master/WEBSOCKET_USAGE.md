# WebSocket Real-Time Messaging

This application now supports real-time messaging via WebSocket connections.

## WebSocket Endpoint

**URL**: `ws://chatapp.webspidy.in/ws?token=<JWT_TOKEN>` (or `wss://` for HTTPS)

**Alternative**: If using direct port access: `ws://YOUR_SERVER_IP:8800/ws?token=<JWT_TOKEN>`

The WebSocket endpoint requires authentication via JWT token passed as a query parameter.

## Connection

1. Obtain a JWT token by authenticating via `/otpVerify` endpoint
2. Connect to the WebSocket endpoint with the token:
   ```
   ws://chatapp.webspidy.in/ws?token=YOUR_JWT_TOKEN
   ```
   
   **Note**: If using HTTPS, use `wss://` instead of `ws://`:
   ```
   wss://chatapp.webspidy.in/ws?token=YOUR_JWT_TOKEN
   ```

## Message Types

### Server to Client Messages

#### Connection Confirmation
```json
{
  "type": "connection",
  "message": "Connected successfully",
  "user_id": 123
}
```

#### New Message
```json
{
  "type": "new_message",
  "id": 456,
  "chat_id": 789,
  "sender_id": 123,
  "receiver_id": 124,
  "content": "Hello!",
  "message_type": "text",
  "is_read": false,
  "created_at": "2024-01-01T12:00:00"
}
```

#### Read Receipt
```json
{
  "type": "read_receipt",
  "message_ids": [456, 457],
  "read_by": 124,
  "sender_id": 123
}
```

#### Delivery Receipt
```json
{
  "type": "delivery_receipt",
  "message_ids": [456, 457],
  "delivered_to": 124,
  "sender_id": 123
}
```

#### Typing Indicator
```json
{
  "type": "typing",
  "sender_id": 123,
  "receiver_id": 124,
  "is_typing": true
}
```

#### Message Deleted
```json
{
  "type": "message_deleted",
  "message_id": 456,
  "chat_id": 789,
  "deleted_by": 123
}
```

#### Pong (Keepalive Response)
```json
{
  "type": "pong",
  "timestamp": "2024-01-01T12:00:00"
}
```

#### Error
```json
{
  "type": "error",
  "message": "Error description"
}
```

### Client to Server Messages

#### Ping (Keepalive)
```json
{
  "type": "ping"
}
```

#### Typing Indicator
```json
{
  "type": "typing",
  "receiver_id": 124,
  "is_typing": true
}
```

#### Read Receipt
```json
{
  "type": "read_receipt",
  "message_ids": [456, 457],
  "receiver_id": 123
}
```

#### Delivery Receipt
```json
{
  "type": "delivered_receipt",
  "message_ids": [456, 457],
  "receiver_id": 123
}
```

## Example JavaScript Client

```javascript
// Connect to WebSocket
const token = "YOUR_JWT_TOKEN";
// Use wss:// for HTTPS, ws:// for HTTP
const ws = new WebSocket(`wss://chatapp.webspidy.in/ws?token=${token}`);
// Or if using direct port: ws://YOUR_SERVER_IP:8800/ws?token=${token}

// Handle connection
ws.onopen = () => {
  console.log("Connected to WebSocket");
};

// Handle messages
ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  
  switch(data.type) {
    case "connection":
      console.log("Connection confirmed:", data);
      break;
    
    case "new_message":
      console.log("New message received:", data);
      // Update UI with new message
      break;
    
    case "read_receipt":
      console.log("Message read:", data);
      // Update message read status
      break;
    
    case "typing":
      console.log("User typing:", data);
      // Show typing indicator
      break;
    
    case "message_deleted":
      console.log("Message deleted:", data);
      // Remove message from UI
      break;
    
    case "pong":
      console.log("Keepalive response");
      break;
    
    case "error":
      console.error("Error:", data.message);
      break;
  }
};

// Send ping for keepalive (every 30 seconds)
setInterval(() => {
  if (ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: "ping" }));
  }
}, 30000);

// Send typing indicator
function sendTypingIndicator(receiverId, isTyping) {
  ws.send(JSON.stringify({
    type: "typing",
    receiver_id: receiverId,
    is_typing: isTyping
  }));
}

// Send read receipt
function sendReadReceipt(messageIds, receiverId) {
  ws.send(JSON.stringify({
    type: "read_receipt",
    message_ids: messageIds,
    receiver_id: receiverId
  }));
}

// Handle disconnection
ws.onclose = () => {
  console.log("WebSocket disconnected");
  // Implement reconnection logic
};

ws.onerror = (error) => {
  console.error("WebSocket error:", error);
};
```

## Features

- **Real-time message delivery**: Messages sent via `/sendMessage` are instantly delivered to connected clients
- **Read receipts**: Real-time read receipt notifications
- **Typing indicators**: Show when users are typing
- **Multiple connections**: Users can have multiple WebSocket connections (e.g., multiple devices)
- **Automatic cleanup**: Disconnected clients are automatically cleaned up
- **Error handling**: Proper error handling and connection management

## Integration with REST API

The WebSocket system works alongside the existing REST API:

- Messages sent via `POST /sendMessage` are automatically broadcast via WebSocket
- Read receipts from `POST /messageRead` are broadcast via WebSocket
- Message deletions from `POST /messageDelete` are broadcast via WebSocket

Clients can use either REST API or WebSocket, or both for redundancy.

