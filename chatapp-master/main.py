from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
import os
from database import engine, Base
from routers import auth, profile, chat, message, group, contact, device, qr, user, websocket, note, call
import asyncio
from background_tasks import cleanup_disappearing_messages

# Create database tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Chat App API",
    description="WhatsApp-like chat application API",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files for uploads
if not os.path.exists("uploads"):
    os.makedirs("uploads")
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

# Important: Read web app frontend
app.mount("/web", StaticFiles(directory="web", html=True), name="web")

# Include routers
app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(chat.router)
app.include_router(message.router)
app.include_router(group.router)
app.include_router(contact.router)
app.include_router(device.router)
app.include_router(qr.router)
app.include_router(user.router)
app.include_router(websocket.router)
app.include_router(note.router)
app.include_router(call.router)

# IMPORTANT: Mount fronted last so API routes take precedence
app.mount("/", StaticFiles(directory="web", html=True), name="web")

@app.on_event("startup")
async def startup_event():
    # Start the background task for cleaning up disappearing messages
    asyncio.create_task(cleanup_disappearing_messages())
    
    # Initialize RabbitMQ for cross-instance sync
    from rabbitmq_manager import rabbitmq_manager
    from websocket_manager import manager
    rabbitmq_manager.set_callback(manager.process_rabbitmq_packet)
    asyncio.create_task(rabbitmq_manager.connect())

@app.get("/health")
async def health_check():
    return {"status": "healthy"}
