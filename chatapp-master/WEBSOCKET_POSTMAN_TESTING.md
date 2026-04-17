# Testing WebSocket in Postman

Postman supports WebSocket connections. Here's how to test the chat app's WebSocket endpoint.

## Prerequisites

1. **Get a JWT Token**: First, you need to authenticate and get a JWT token
   - Use `POST /otpVerify` endpoint to get your JWT token
   - Copy the token from the response

## Step-by-Step Guide

### 1. Create a New WebSocket Request

1. Open Postman
2. Click **New** → **WebSocket Request**
3. Or use the dropdown next to "New" and select **WebSocket Request**

### 2. Enter WebSocket URL

**⚠️ IMPORTANT: Apache proxy doesn't support WebSocket yet. Use direct port access:**

**Option 1: Direct Port Access (USE THIS NOW - Works Immediately):**
```
ws://163.61.38.78:8800/ws?token=YOUR_JWT_TOKEN
```

**For HTTPS (if you have SSL on port 8800):**
```
wss://163.61.38.78:8800/ws?token=YOUR_JWT_TOKEN
```

**Note:** See `WEBSOCKET_CPANEL_FIX.md` for instructions on configuring Apache for domain access.

**Option 2: Domain Access (After Apache Configuration):**
```
ws://chatapp.webspidy.in/ws?token=YOUR_JWT_TOKEN
```

**For HTTPS (if SSL is configured):**
```
wss://chatapp.webspidy.in/ws?token=YOUR_JWT_TOKEN
```

Replace `YOUR_JWT_TOKEN` with the actual token you got from `/otpVerify`.

**Example (Direct Port - Use This Now):**
```
ws://163.61.38.78:8800/ws?token=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpZCI6MywibW9iaWxlIjo3NzI2ODI4MDI2LCJyb2xlIjoidXNlciIsInJvbGVfaWQiOjEsImFjY291bnRfc3RhdHVzIjoiQWN0aXZlIiwiZXhwIjoxNzk4MTY1NzI4LCJpYXQiOjE3NjY2Mjk3Mjh9.YmPtLrim-GBs0EVn_4SQtpOn-wKCMvC_4U6SBTcM81A
```

**Note:** See `WEBSOCKET_FIX.md` for details on configuring Apache for WebSocket support.

### 3. Connect

1. Click the **Connect** button
2. You should see a connection confirmation message in the Messages panel

### 4. Expected Connection Response

After connecting, you should receive:
```json
{
  "type": "connection",
  "message": "Connected successfully",
  "user_id": 123
}
```

### 5. Test Different Message Types

#### A. Ping (Keepalive)
Send a ping to test the connection:
```json
{
  "type": "ping"
}
```

**Expected Response:**
```json
{
  "type": "pong",
  "timestamp": "2024-01-01T12:00:00"
}
```

#### B. Typing Indicator
Send a typing indicator:
```json
{
  "type": "typing",
  "receiver_id": 124,
  "is_typing": true
}
```

Replace `receiver_id` with the ID of the user you want to notify.

#### C. Read Receipt
Mark messages as read:
```json
{
  "type": "read_receipt",
  "message_ids": [456, 457],
  "receiver_id": 123
}
```

Replace `message_ids` with actual message IDs and `receiver_id` with the sender's ID.

### 6. Test Real-Time Message Reception

To test receiving messages in real-time:

1. **Keep the WebSocket connection open** in Postman
2. **Open another Postman tab** (or use a different tool)
3. **Send a message** using the REST API:
   - `POST http://chatapp.webspidy.in/sendMessage` (or `https://` if SSL is configured)
   - Headers: `Authorization: Bearer YOUR_JWT_TOKEN`
   - Body:
     ```json
     {
       "receiverId": 124,
       "content": "Hello from REST API!",
       "messageType": "text"
     }
     ```
4. **Check the WebSocket tab** - you should see the message appear:
   ```json
   {
     "type": "new_message",
     "id": 789,
     "chat_id": 456,
     "sender_id": 123,
     "receiver_id": 124,
     "content": "Hello from REST API!",
     "message_type": "text",
     "is_read": false,
     "created_at": "2024-01-01T12:00:00"
   }
   ```

### 7. Test with Two Connections (Two Users)

To test real-time messaging between two users:

1. **User 1**: Connect with token from user 1
   ```
   wss://chatapp.webspidy.in/ws?token=USER1_TOKEN
   ```

2. **User 2**: Connect with token from user 2 (in another Postman window or tab)
   ```
   wss://chatapp.webspidy.in/ws?token=USER2_TOKEN
   ```

3. **Send message from User 1** via REST API:
   - `POST /sendMessage` with `receiverId: USER2_ID`

4. **User 2's WebSocket** should receive the message immediately

5. **User 1's WebSocket** should also receive a confirmation

## Postman WebSocket Features

### Message History
- All sent and received messages are displayed in the Messages panel
- You can see the timestamp for each message
- Messages are color-coded (sent vs received)

### Auto-Reconnect
- Postman can automatically reconnect if the connection drops
- Enable this in the connection settings

### Save Messages
- You can save frequently used messages for quick testing
- Click the "+" button next to the message input

## Troubleshooting

### Connection Fails
- **Use Direct Port Access**: If domain doesn't work, use `ws://163.61.38.78:8800/ws?token=...`
- **Check the token**: Make sure your JWT token is valid and not expired
- **Check the URL**: 
  - For HTTP: Use `ws://163.61.38.78:8800/ws?token=...` (direct port) or `ws://chatapp.webspidy.in/ws?token=...` (after Apache config)
  - For HTTPS: Use `wss://chatapp.webspidy.in/ws?token=...` (note the `wss://`)
  - Don't use `http://` or `https://` - WebSocket requires `ws://` or `wss://`
- **Check server**: Verify the app is running (`docker compose -p chatapp ps`)
- **Check firewall**: Ensure port 8800 is open if using direct port access
- **Apache WebSocket Issue**: If using domain and getting 404, see `WEBSOCKET_FIX.md` for Apache configuration

### No Messages Received
- **Check token**: The token must belong to the receiver user
- **Check user IDs**: Make sure you're using correct user IDs
- **Check logs**: View app logs with `docker compose logs app`

### Authentication Error
- **Token expired**: Get a new token from `/otpVerify`
- **Invalid token**: Verify the token is correctly copied (no extra spaces)

## Example Test Flow

1. **Get Token 1**: `POST /otpVerify` → Copy token1
2. **Get Token 2**: `POST /otpVerify` (different user) → Copy token2
3. **Connect User 1**: `ws://localhost:8800/ws?token=token1`
4. **Connect User 2**: `ws://localhost:8800/ws?token=token2` (new tab)
5. **Send from User 1**: `POST /sendMessage` with `receiverId: user2_id`
6. **Check User 2 WebSocket**: Should receive message immediately
7. **Send typing from User 2**: `{"type": "typing", "receiver_id": user1_id, "is_typing": true}`
8. **Check User 1 WebSocket**: Should receive typing indicator

## Quick Reference

### WebSocket URL Format

**Using Domain (Recommended):**
```
ws://chatapp.webspidy.in/ws?token=<JWT_TOKEN>     (HTTP)
wss://chatapp.webspidy.in/ws?token=<JWT_TOKEN>    (HTTPS)
```

**Using Direct Port:**
```
ws://YOUR_SERVER_IP:8800/ws?token=<JWT_TOKEN>
```

**Note**: Replace `YOUR_SERVER_IP` with your actual server IP address if using direct port access.

### Message Types to Send

**Ping:**
```json
{"type": "ping"}
```

**Typing:**
```json
{"type": "typing", "receiver_id": 123, "is_typing": true}
```

**Read Receipt:**
```json
{"type": "read_receipt", "message_ids": [1, 2, 3], "receiver_id": 123}
```

### Message Types to Receive

- `connection` - Connection confirmation
- `new_message` - New message received
- `read_receipt` - Message read notification
- `typing` - Typing indicator
- `message_deleted` - Message deleted notification
- `pong` - Ping response
- `error` - Error message

