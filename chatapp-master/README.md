# Chat App - WhatsApp-like Chat Application

A full-featured chat application built with FastAPI, PostgreSQL, and Docker, implementing all APIs from the Postman collection.

## Features

- **User Authentication**: OTP-based registration and verification with JWT tokens
- **One-on-One Chat**: Create chats, send messages, view chat history
- **Group Chat**: Create groups, manage members and admins
- **Message Management**: Read receipts, delete messages, message info
- **Profile Management**: Update profile with name and profile picture
- **Contact Management**: Sync contacts and view contact list
- **Device Linking**: Link multiple devices to an account
- **QR Code Generation**: Generate QR codes for device linking
- **Active Users**: View list of active users

## Tech Stack

- **Backend**: FastAPI (Python)
- **Database**: PostgreSQL
- **ORM**: SQLAlchemy
- **Authentication**: JWT (JSON Web Tokens)
- **Containerization**: Docker & Docker Compose

## Project Structure

```
.
├── main.py                 # FastAPI application entry point
├── database.py             # Database configuration
├── models.py              # SQLAlchemy models
├── schemas.py             # Pydantic schemas
├── auth.py                # Authentication utilities
├── requirements.txt       # Python dependencies
├── Dockerfile             # Docker image configuration
├── docker-compose.yml     # Docker Compose configuration
├── routers/               # API route handlers
│   ├── auth.py           # Authentication routes
│   ├── profile.py        # Profile management routes
│   ├── chat.py           # Chat and message routes
│   ├── message.py        # Message info routes
│   ├── group.py          # Group management routes
│   ├── contact.py        # Contact management routes
│   ├── device.py         # Device linking routes
│   ├── qr.py             # QR code generation
│   └── user.py           # User routes
└── uploads/               # Uploaded files directory
```

## Getting Started

### Prerequisites

- Docker and Docker Compose installed
- (Optional) Python 3.11+ if running locally

### Installation

1. Clone the repository or navigate to the project directory:
```bash
cd /home/chatapp/public_html
```

2. Start the application using Docker Compose:
```bash
docker-compose up -d
```

This will:
- Start PostgreSQL database
- Build and start the FastAPI application
- Expose the API on port 8800

### Access the API

- **API Base URL**: `http://localhost:8800`
- **API Documentation**: `http://localhost:8800/docs` (Swagger UI)
- **Alternative Docs**: `http://localhost:8800/redoc` (ReDoc)

## API Endpoints

### Authentication
- `POST /registerUser` - Register user and send OTP
- `POST /otpVerify` - Verify OTP and get JWT token

### Profile
- `POST /profileUpdate` - Update profile (name, profile picture)
- `GET /getmyprofile` - Get current user's profile

### Chat
- `POST /createChat` - Create a new chat (requires auth)
- `POST /getChats` - Get chat messages (requires auth)
- `GET /chatList` - Get list of all chats (requires auth)
- `POST /sendMessage` - Send a message (requires auth)
- `POST /clearChat` - Clear chat messages

### Messages
- `POST /messageRead` - Mark messages as read (requires auth)
- `POST /messageDelete` - Delete a message
- `GET /messageInfo` - Get message information

### Groups
- `POST /createGroup` - Create a new group
- `POST /groupInfo` - Get group information
- `POST /groupSetting` - Update group settings

### Contacts
- `GET /contacts` - Get user's contacts (requires auth)
- `POST /contactList` - Sync contact list (requires auth)

### Devices
- `POST /linkedDevice` - Link a device
- `GET /getLinkedDevice` - Get linked devices (requires auth)

### Other
- `GET /generateqr` - Generate QR code
- `GET /activeusers` - Get active users (requires auth)

## Environment Variables

Create a `.env` file (optional, defaults are set):

```env
DATABASE_URL=postgresql://chatapp:chatapp123@localhost:5432/chatapp_db
SECRET_KEY=your-secret-key-change-in-production-minimum-32-characters-long
JWT_ALGORITHM=HS256
JWT_EXPIRATION_HOURS=8760
```

## Database

The application uses PostgreSQL with the following main tables:
- `users` - User accounts
- `chats` - One-on-one chats
- `messages` - Chat messages
- `message_reads` - Message read receipts
- `groups` - Group chats
- `group_members` - Group membership
- `linked_devices` - Linked devices
- `contacts` - User contacts

Tables are automatically created on first run.

## Development

### Running Locally (without Docker)

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Set up PostgreSQL database and update `DATABASE_URL` in `.env`

3. Run the application:
```bash
uvicorn main:app --host 0.0.0.0 --port 8800 --reload
```

### Testing with Postman

Import the provided `postman.json` file into Postman to test all endpoints.

## Notes

- OTP is currently generated but not sent via SMS (for development). In production, integrate with an SMS service.
- File uploads are stored in the `uploads/` directory
- JWT tokens expire after 8760 hours (1 year) by default
- Some endpoints marked as "noauth" in Postman should require authentication in production for security

## License

This project is provided as-is for development purposes.

