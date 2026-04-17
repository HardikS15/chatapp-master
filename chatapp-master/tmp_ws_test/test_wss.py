import asyncio
import websockets

async def test():
    token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpZCI6MzYsIm1vYmlsZSI6ODY5NzcxMTgxMSwicm9sZSI6InVzZXIiLCJyb2xlX2lkIjoxLCJhY2NvdW50X3N0YXR1cyI6IkFjdGl2ZSIsImV4cCI6MTgwMzM2MzQ2MiwiaWF0IjoxNzcxODI3NDYyfQ.c1K4L8Zz3G19J21tXW9z"
    uri = f"wss://chatapp.webspidy.in/ws?token={token}"
    try:
        async with websockets.connect(uri) as ws:
            await ws.send('{"type": "ping"}')
            print(await ws.recv())
            print("WSS WORKS!")
    except Exception as e:
        print("WSS ERROR:", e)

asyncio.run(test())
