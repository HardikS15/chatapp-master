# Flutter WebRTC Calling Implementation Guide

This guide explains how to implement Audio and Video calls in the Flutter app using the existing FastAPI backend signaling.

## 1. Required Packages

Add these to your `pubspec.yaml`:

```yaml
dependencies:
  flutter_webrtc: ^0.10.0      # Core WebRTC for Peer-to-Peer media
  web_socket_channel: ^3.0.1   # For signaling communication with backend
  permission_handler: ^11.3.1  # To request Camera & Microphone access
  http: ^1.2.1                 # For Call History REST APIs
```

## 2. Platform Permissions

### Android (`AndroidManifest.xml`)
```xml
<uses-feature android:name="android.hardware.camera" />
<uses-feature android:name="android.hardware.camera.autofocus" />
<uses-permission android:name="android.permission.CAMERA" />
<uses-permission android:name="android.permission.RECORD_AUDIO" />
<uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />
<uses-permission android:name="android.permission.CHANGE_NETWORK_STATE" />
<uses-permission android:name="android.permission.MODIFY_AUDIO_SETTINGS" />
```

### iOS (`Info.plist`)
```xml
<key>NSCameraUsageDescription</key>
<string>Need camera access for video calls</string>
<key>NSMicrophoneUsageDescription</key>
<string>Need microphone access for audio calls</string>
```

---

## 3. Signaling Implementation (The Logic)

### Connecting to Signaling Server
Connect to the WebSocket with the user's JWT token.

```dart
final wsUrl = "wss://chatapp.webspidy.in/ws?token=$userToken";
final channel = WebSocketChannel.connect(Uri.parse(wsUrl));

channel.stream.listen((message) {
    final data = jsonDecode(message);
    handleSignalingMessage(data);
});
```

### Handling Events (signaling_service.dart)

The app must handle these JSON events from the server:

| Event Type | Action |
| :--- | :--- |
| `call_incoming` | Show "Incoming Call" screen (Accept/Reject buttons) |
| `call_offer` | Set Remote Description (SDP) and create Answer |
| `call_answer` | Set Remote Description (SDP) to start media |
| `ice_candidate` | Add candidate to the PeerConnection |
| `call_mute` | Update UI to show peer is muted/video off |
| `call_ended` | Stop PeerConnection and close screens |

---

## 4. WebRTC Peer Connection Setup

```dart
Map<String, dynamic> configuration = {
  "iceServers": [
    {"urls": "stun:stun.l.google.com:19302"}, // Public STUN server
  ]
};

RTCPeerConnection peerConnection = await createPeerConnection(configuration);

// Add local camera/mic stream to connection
MediaStream localStream = await navigator.mediaDevices.getUserMedia({
  'audio': true,
  'video': isVideoCall,
});
localStream.getTracks().forEach((track) {
  peerConnection.addTrack(track, localStream);
});
```

---

## 5. Call Flow (Step-by-Step)

### A. To Start a Call (Caller)
1. Send `{ "type": "call_initiate", "receiver_id": 123, "call_type": "audio" }` via WebSocket.
2. Wait for server to return `call_initiated`.
3. Create SDP Offer: `peerConnection.createOffer()`.
4. Set Local: `peerConnection.setLocalDescription(offer)`.
5. Send Offer: `{ "type": "call_offer", "call_id": ID, "receiver_id": 123, "sdp": offer.toMap() }`.

### B. To Receive a Call (Receiver)
1. Listen for `call_incoming`.
2. When Accepted, send `{ "type": "call_ringing", "call_id": ID, "caller_id": CALLER_ID }`.
3. Receive `call_offer` from Caller.
4. Set Remote: `peerConnection.setRemoteDescription(offerSDP)`.
5. Create Answer: `peerConnection.createAnswer()`.
6. Send Answer: `{ "type": "call_answer", "call_id": ID, "caller_id": CALLER_ID, "sdp": answer.toMap() }`.

### C. Muting (Either)
To mute your own audio/video and notify the other:
1. Local: `track.enabled = false`.
2. Sync: `{ "type": "call_mute", "call_id": ID, "peer_id": PEER_ID, "audio": true, "video": false }`.

### D. Ending a Call
1. Send `{ "type": "call_end", "call_id": ID, "peer_id": PEER_ID }`.
2. Both sides call `localStream.dispose()`, `peerConnection.close()`.

---

## 6. Accessing Call History

Use standard HTTP GET to fetch past calls for the user:

*   **URL:** `https://chatapp.webspidy.in/callList`
*   **Header:** `Authorization: Bearer <TOKEN>`
*   **Method:** `GET`

---

## Developer Support
For real-time testing and logs, use the Backend Tester:
[https://chatapp.webspidy.in/uploads/call-test.html](https://chatapp.webspidy.in/uploads/call-test.html)
