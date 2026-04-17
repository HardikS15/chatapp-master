import asyncio
import httpx
import websockets
import json

BASE_URL = "https://chatapp.webspidy.in"
WS_URL = "wss://chatapp.webspidy.in/ws"

async def test_websocket_flow():
    print("Testing Authentication...")
    async with httpx.AsyncClient() as client:
        # User 1 Setup
        mobile1 = 8697711811
        res = await client.post(f"{BASE_URL}/auth", json={"mobile": mobile1})
        print(f"Auth 1: {res.json()}")
        
        # Verify User 1
        res = await client.post(f"{BASE_URL}/otpVerify", json={"mobile": mobile1, "otp": 123456}) # Assuming hardcoded 123456 for DEV mode
        print(f"Verify 1: {res.json()}")
        if "token" not in res.json():
            print("Failed to get token for User 1")
            return
        token1 = res.json()["token"]
        
        # User 2 Setup
        mobile2 = 8697711822
        await client.post(f"{BASE_URL}/auth", json={"mobile": mobile2})
        res = await client.post(f"{BASE_URL}/otpVerify", json={"mobile": mobile2, "otp": 123456})
        print(f"Verify 2: {res.json()}")
        token2 = res.json()["token"]

        print("\nTesting WebSockets...")
        try:
            # Connect both websockets
            async with websockets.connect(f"{WS_URL}?token={token1}") as ws1, \
                       websockets.connect(f"{WS_URL}?token={token2}") as ws2:
                
                # Receive the connection messages
                msg1 = await ws1.recv()
                msg2 = await ws2.recv()
                print(f"WS1 Connected: {msg1}")
                print(f"WS2 Connected: {msg2}")
                
                # Send API Message User 1 -> User 2
                print("\nSending API message from User 1 to User 2...")
                res = await client.post(
                    f"{BASE_URL}/sendMessage",
                    headers={"Authorization": f"Bearer {token1}"},
                    json={
                        "receiverMobile": mobile2,
                        "content": "Hello, automated testing!",
                        "messageType": "text",
                        "receiverType": "user"
                    }
                )
                print(f"Send API Response: {res.json()}")
                
                # Check WS1 receives its own broadcast
                print("Checking WS1 for broadcast...")
                broadcast1 = await asyncio.wait_for(ws1.recv(), timeout=5.0)
                print(f"WS1 Received Broadcast: {broadcast1}")
                
                # Check WS2 receives the message
                print("Checking WS2 for incoming message...")
                incoming2 = await asyncio.wait_for(ws2.recv(), timeout=5.0)
                print(f"WS2 Received Message: {incoming2}")
                
                assert json.loads(incoming2)["content"] == "Hello, automated testing!"
                print("\n✅ WEBSOCKET TEST PASSED!")
                
        except Exception as e:
            print(f"WebSocket testing failed: {e}")

if __name__ == "__main__":
    asyncio.run(test_websocket_flow())
