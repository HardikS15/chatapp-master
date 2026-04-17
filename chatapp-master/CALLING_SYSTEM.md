# Calling System (WebRTC Signaling)

This document describes how to use the audio and video calling system in the Chat App.

## Signaling Overview

The calling system uses WebRTC for peer-to-peer communication. Since WebRTC requires a signaling channel to exchange network information (ICE candidates) and session descriptions (SDP), we use the existing WebSocket endpoint (`/ws`).

### Call States
- `initiated`: Call record created, awaiting receiver.
- `ringing`: Receiver has been notified and is "ringing".
- `ongoing`: Call accepted, media stream active.
- `ended`: Call concluded normally.
- `rejected`: Receiver declined the call.
- `missed`: Caller hung up before receiver answered, or receiver didn't answer.
- `busy`: Receiver is already in another call (not fully implemented in backend yet).

---

## WebSocket Signaling Flow

### 1. Initiate a Call (Caller)
Caller sends a `call_initiate` message.
```json
{
  "type": "call_initiate",
  "receiver_id": 5,
  "call_type": "audio" // or "video"
}
```
**Server Response (to Caller):**
```json
{
  "type": "call_initiated",
  "call_id": 123,
  "receiver_id": 5
}
```
**Server Message (to Receiver):**
```json
{
  "type": "call_incoming",
  "call_id": 123,
  "caller_id": 3,
  "caller_name": "John Doe",
  "caller_mobile": 9876543210,
  "call_type": "audio"
}
```

### 2. Ringing (Receiver)
Receiver acknowledges the call is ringing.
```json
{
  "type": "call_ringing",
  "call_id": 123,
  "caller_id": 3
}
```

### 3. Send Offer (Caller)
Once the call is initiated, the Caller creates an SDP offer and sends it.
```json
{
  "type": "call_offer",
  "call_id": 123,
  "receiver_id": 5,
  "sdp": { ... } // WebRTC SDP object
}
```

### 4. Send Answer (Receiver)
Receiver accepts the call and sends an SDP answer.
```json
{
  "type": "call_answer",
  "call_id": 123,
  "caller_id": 3,
  "sdp": { ... } // WebRTC SDP object
}
```
*Note: Status in DB updates to `ongoing` when answer is received.*

### 5. Exchange ICE Candidates (Both)
Both parties send ICE candidates as they are discovered.
```json
{
  "type": "ice_candidate",
  "call_id": 123,
  "receiver_id": 5, // or caller_id
  "candidate": { ... } // ICE candidate object
}
```

### 6. Reject Call (Receiver)
```json
{
  "type": "call_reject",
  "call_id": 123,
  "caller_id": 3,
  "reason": "rejected" // or "busy"
}
```

### 7. End Call (Either)
```json
{
  "type": "call_end",
  "call_id": 123,
  "peer_id": 5
}
```

### 8. Missed Call (Caller)
If the caller cancels before the receiver picks up.
```json
{
  "type": "call_missed",
  "call_id": 123,
  "receiver_id": 5
}
```

### 9. Mute/Unmute Audio or Video (Either)
Used to notify the other peer when audio or video is muted/unmuted.
```json
{
  "type": "call_mute",
  "call_id": 123,
  "peer_id": 5,
  "audio": true, // true if muted, false if unmuted
  "video": false 
}
```
**Server Message (to Peer):**
```json
{
  "type": "call_mute",
  "call_id": 123,
  "sender_id": 3,
  "audio": true,
  "video": false
}
```

---

## REST API (Call History)

### Get Call History
`GET /callList`
Returns a list of recent calls for the authenticated user.

### Delete Call Record
`DELETE /callDelete?callId=123`
Removes a specific call from history.

### Clear History
`DELETE /callClear`
Clears all call history for the user.
