import asyncio
import websockets
import json
import uuid
import sys

# Configuration
WS_URL = "wss://chatapp.webspidy.in/ws"
# Replace these with valid tokens for testing
TOKEN_A = "YOUR_TOKEN_A"
TOKEN_B = "YOUR_TOKEN_B"
USER_ID_A = 1
USER_ID_B = 2

async def test_signaling():
    print(f"Connecting User A (ID: {USER_ID_A}) and User B (ID: {USER_ID_B})...")
    
    try:
        async with websockets.connect(f"{WS_URL}?token={TOKEN_A}") as ws_a, \
                   websockets.connect(f"{WS_URL}?token={TOKEN_B}") as ws_b:
            
            print("Successfully connected both users.")
            
            # 1. User A initiates call to User B
            call_init = {
                "type": "call_initiate",
                "receiver_id": USER_ID_B,
                "call_type": "audio"
            }
            await ws_a.send(json.dumps(call_init))
            print("A -> Server: call_initiate")
            
            # 2. Wait for call_initiated on A and call_incoming on B
            resp_a = await ws_a.recv()
            resp_b = await ws_b.recv()
            
            data_a = json.loads(resp_a)
            data_b = json.loads(resp_b)
            
            print(f"Server -> A: {data_a['type']}")
            print(f"Server -> B: {data_b['type']}")
            
            if data_a['type'] != "call_initiated":
                print(f"Error: Expected call_initiated on A, got {data_a['type']}")
                return
            
            call_id = data_a['call_id']
            
            # 3. User B sends ringing
            call_ringing = {
                "type": "call_ringing",
                "call_id": call_id,
                "caller_id": USER_ID_A
            }
            await ws_b.send(json.dumps(call_ringing))
            print("B -> Server: call_ringing")
            
            resp_a = await ws_a.recv()
            data_a = json.loads(resp_a)
            print(f"Server -> A: {data_a['type']}")
            
            # 4. User B answers
            call_answer = {
                "type": "call_answer",
                "call_id": call_id,
                "caller_id": USER_ID_A
            }
            await ws_b.send(json.dumps(call_answer))
            print("B -> Server: call_answer")
            
            resp_a = await ws_a.recv()
            data_a = json.loads(resp_a)
            print(f"Server -> A: {data_a['type']}")
            
            # 5. User A sends offer (SDP)
            call_offer = {
                "type": "call_offer",
                "call_id": call_id,
                "receiver_id": USER_ID_B,
                "sdp": "v=0\r\no=- 472382903 2 IN IP4 127.0.0.1\r\ns=-\r\nt=0 0\r\na=audio:9 UDP/TLS/RTP/SAVPF 111",
                "target_id": USER_ID_B
            }
            await ws_a.send(json.dumps(call_offer))
            print("A -> Server: call_offer (SDP)")
            
            resp_b = await ws_b.recv()
            data_b = json.loads(resp_b)
            print(f"Server -> B: {data_b['type']} (SDP received)")
            
            # 6. User B sends ICE candidate
            ice_cand = {
                "type": "ice_candidate",
                "call_id": call_id,
                "caller_id": USER_ID_A,
                "candidate": "candidate:1 1 UDP 2122260223 192.168.1.1 50000 typ host",
                "sdpMid": "0",
                "sdpMLineIndex": 0,
                "target_id": USER_ID_A
            }
            await ws_b.send(json.dumps(ice_cand))
            print("B -> Server: ice_candidate")
            
            resp_a = await ws_a.recv()
            data_a = json.loads(resp_a)
            print(f"Server -> A: {data_a['type']} (ICE received)")
            
            # 7. End call
            call_end = {
                "type": "call_end",
                "call_id": call_id,
                "peer_id": USER_ID_B
            }
            await ws_a.send(json.dumps(call_end))
            print("A -> Server: call_end")
            
            resp_b = await ws_b.recv()
            data_b = json.loads(resp_b)
            print(f"Server -> B: {data_b['type']} (Call ended)")
            
            print("\nSignaling test PASSED!")
            
    except Exception as e:
        print(f"\nSignaling test FAILED: {e}")

if __name__ == "__main__":
    if TOKEN_A == "YOUR_TOKEN_A":
        print("Please provide valid JWT tokens in the script.")
    else:
        asyncio.run(test_signaling())
