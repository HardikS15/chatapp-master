from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from typing import Optional, Union
from datetime import datetime, timedelta
from database import get_db
from sqlalchemy import or_, and_
from models import User, DirectLoginLog, Chat
from schemas import RegisterUserRequest, OTPVerifyRequest, OTPVerifyResponse, DirectLoginRequest, DirectLoginResponse
from auth import generate_otp, create_access_token
from utils import IST, to_ist, safe_mobile
import pytz
import urllib.parse

router = APIRouter(prefix="", tags=["Authentication"])

@router.post("/auth")
async def auth_user(request: RegisterUserRequest, db: Session = Depends(get_db)):
    """
    Register or Login User and Send OTP
    
    This endpoint handles both user registration and login. If the mobile number exists, 
    it updates the OTP for login. If the mobile number doesn't exist, it creates a new user 
    and sends an OTP for registration.
    
    **Request Body:**
    - `mobile` (int): Mobile number (10 digits, without country code)
    
    **Response:**
    - `message` (str): Success message
    - `mobile` (int): The mobile number that received OTP
    - `action` (str): Either "register" (new user) or "login" (existing user)
    
    **Example Request:**
    ```json
    {
        "mobile": 7726828026
    }
    ```
    
    **Example Response:**
    ```json
    {
        "message": "OTP sent successfully",
        "mobile": 7726828026,
        "action": "login"
    }
    ```
    
    **Note:** 
    - OTP is valid for 10 minutes
    - In development mode, OTP is always "123456"
    - In production, OTP is sent via SMS (not returned in response for security)
    """
    mobile_str = str(request.mobile)
    
    # Check if user exists
    user = db.query(User).filter(User.mobile == mobile_str).first()
    
    # Generate OTP
    otp = generate_otp()
    otp_expires_at = datetime.now(IST) + timedelta(minutes=10)
    
    if user:
        # User exists - Login flow: Update OTP
        user.otp = otp
        user.otp_expires_at = otp_expires_at
        action = "login"
    else:
        # User doesn't exist - Register flow: Create new user
        user = User(
            mobile=mobile_str,
            otp=otp,
            otp_expires_at=otp_expires_at,
            account_status="Active"
        )
        db.add(user)
        action = "register"
    
    db.commit()
    db.refresh(user)
    
    # In production, send OTP via SMS service
    # OTP is generated and stored, but not returned in response for security
    return {
        "message": "OTP sent successfully",
        "mobile": request.mobile,
        "action": action  # "register" or "login"
    }

@router.post("/otpVerify", response_model=OTPVerifyResponse)
async def verify_otp(request: OTPVerifyRequest, db: Session = Depends(get_db)):
    """
    Verify OTP and Get JWT Authentication Token
    
    Verifies the OTP sent to the user's mobile number and returns a JWT token for authentication.
    The token must be included in subsequent API requests in the Authorization header.
    
    **Request Body:**
    - `mobile` (int): Mobile number used for authentication
    - `otp` (str): 6-digit OTP code received via SMS
    
    **Response:**
    - `token` (str): JWT authentication token (use in Authorization: Bearer <token>)
    - `user_id` (int): Unique user ID
    - `mobile` (int): User's mobile number
    
    **Example Request:**
    ```json
    {
        "mobile": 7726828026,
        "otp": "123456"
    }
    ```
    
    **Example Response:**
    ```json
    {
        "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
        "user_id": 3,
        "mobile": 7726828026
    }
    ```
    
    **Error Responses:**
    - `404`: User not found
    - `400`: Invalid OTP or OTP expired
    
    **Note:**
    - OTP is cleared after successful verification
    - Token expires after configured hours (default: 8760 hours = 1 year)
    - Include token in header: `Authorization: Bearer <token>`
    """
    mobile_str = str(request.mobile)
    otp_str = str(request.otp)
    
    user = db.query(User).filter(User.mobile == mobile_str).first()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    if not user.otp or user.otp != otp_str:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid OTP"
        )
    
    if user.otp_expires_at and user.otp_expires_at < datetime.now(IST):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP has expired"
        )
    
    # Clear OTP after successful verification
    user.otp = None
    user.otp_expires_at = None
    db.commit()
    
    # Create JWT token
    mobile_val = safe_mobile(user.mobile)
        
    token_data = {
        "id": user.id,
        "mobile": mobile_val,
        "role": user.role,
        "role_id": user.role_id,
        "account_status": user.account_status
    }
    
    token = create_access_token(token_data)
    
    # is_new_user: True if old user (has name), False if new user (no name) as per request
    is_new_user = True if user.name else False
    
    return OTPVerifyResponse(
        token=token,
        user_id=user.id,
        mobile=mobile_val,
        is_new_user=is_new_user
    )

@router.post("/directLogin", response_model=DirectLoginResponse)
async def direct_login(request: DirectLoginRequest, db: Session = Depends(get_db)):
    """
    Direct Login from External Dashboard
    
    This endpoint allows an external dashboard to directly log in a user by their mobile/username.
    If the user doesn't exist, it creates a new account automatically.
    
    **Request Body:**
    - `mobile` (int/str): The identifier for the user (mobile or username)
    - `secret_key` (str): A secret key to authorize this request
    
    **Response:**
    - `token` (str): JWT authentication token
    - `user_id` (int): User ID
    - `mobile` (int): User's mobile number
    - `redirect_url` (str): The URL to open in a new tab to auto-login
    """
    mobile_str = str(request.mobile)
    
    # Check if user exists
    user = db.query(User).filter(User.mobile == mobile_str).first()
    
    is_new_user = False
    if not user:
        # Create user and set their secret_code to the one provided by the developer
        user = User(
            mobile=mobile_str,
            name=request.name,
            secret_code=request.secret_key,
            account_status="Active"
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        is_new_user = True
    
    # CASE 2: User exists but for some reason has no secret code set
    elif not user.secret_code:
        user.secret_code = request.secret_key
        db.commit()
        db.refresh(user)
        
    # CASE 3: User exists and has a secret code, so verify it
    elif user.secret_code != request.secret_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user secret key"
        )
    
    # Create JWT token
    mobile_val = safe_mobile(user.mobile)
    token_data = {
        "id": user.id,
        "mobile": mobile_val,
        "role": user.role,
        "role_id": user.role_id,
        "account_status": user.account_status
    }
    token = create_access_token(token_data)
    
    # Construct redirect URL
    base_url = "https://chatapp.webspidy.in/web/direct_login.html"
    encoded_token = urllib.parse.quote(token)
    encoded_mobile = urllib.parse.quote(str(user.mobile))
    encoded_secret = urllib.parse.quote(str(user.secret_code or ""))
    
    redirect_url = f"{base_url}?token={encoded_token}&user_id={user.id}&mobile={encoded_mobile}&secret_key={encoded_secret}"
    
    return DirectLoginResponse(
        token=token,
        user_id=user.id,
        mobile=mobile_val,
        redirect_url=redirect_url,
        secret_code=user.secret_code,
        is_new_user=is_new_user
    )

@router.get("/directLogin")
async def direct_login_get(
    request: Request,
    mobile: str,
    secret_key: str,
    name: Optional[str] = None,
    channel: Optional[str] = None,
    receiver_phone: Optional[str] = None,
    text: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Direct Login via GET (Redirects user to Chat App)
    
    Params:
    - mobile: user mobile number
    - secret_key: user's secret key
    - name: (optional) user display name — set only if user has no name yet
    - channel: (optional) source website/app e.g. 'webspidy.in' — logged in DB
    - receiver_phone: (optional) auto-open this contact's chat after login
    - text: (optional) pre-fill message input with this text
    """
    mobile_str = str(mobile)
    user = db.query(User).filter(User.mobile == mobile_str).first()
    is_new_user = False
    
    if not user:
        # New user — create with name + secret
        user = User(
            mobile=mobile_str,
            name=name or None,
            secret_code=secret_key,
            account_status="Active"
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        is_new_user = True
    elif not user.secret_code:
        user.secret_code = secret_key
        # Set name only if user has no name yet
        if name and not user.name:
            user.name = name
        db.commit()
        db.refresh(user)
    elif user.secret_code != secret_key:
        raise HTTPException(status_code=401, detail="Invalid user secret key")
    else:
        # Existing user with valid key — set name only if still missing
        if name and not user.name:
            user.name = name
            db.commit()
            db.refresh(user)

    # --- Log channel ---
    ip = request.headers.get("X-Forwarded-For", request.client.host if request.client else None)
    log = DirectLoginLog(
        user_id=user.id,
        mobile=mobile_str,
        channel=channel or None,
        ip_address=ip,
        receiver_phone=receiver_phone or None
    )
    db.add(log)
    db.commit()

    # --- Sync receiver and chat session ---
    if receiver_phone:
        receiver_str = str(receiver_phone).strip()
        if receiver_str:
            # 1. Ensure receiver exists
            receiver = db.query(User).filter(User.mobile == receiver_str).first()
            if not receiver:
                receiver = User(
                    mobile=receiver_str,
                    name=None,
                    account_status="Active"
                )
                db.add(receiver)
                db.commit()
                db.refresh(receiver)
            
            # 2. Ensure chat session exists between user and receiver
            chat = db.query(Chat).filter(
                or_(
                    and_(Chat.user1_id == user.id, Chat.user2_id == receiver.id),
                    and_(Chat.user1_id == receiver.id, Chat.user2_id == user.id)
                )
            ).first()
            
            if not chat:
                chat = Chat(user1_id=user.id, user2_id=receiver.id)
                db.add(chat)
                db.commit()

    token_data = {
        "id": user.id,
        "mobile": safe_mobile(user.mobile),
        "role": user.role,
        "role_id": user.role_id,
        "account_status": user.account_status
    }
    token = create_access_token(token_data)
    
    base_url = "https://chatapp.webspidy.in/web/direct_login.html"
    encoded_token = urllib.parse.quote(token)
    encoded_mobile = urllib.parse.quote(str(user.mobile))
    encoded_secret = urllib.parse.quote(str(user.secret_code or ""))
    
    redirect_url = f"{base_url}?token={encoded_token}&user_id={user.id}&mobile={encoded_mobile}&secret_key={encoded_secret}"
    
    if receiver_phone:
        redirect_url += f"&receiver_phone={urllib.parse.quote(str(receiver_phone))}"
    if text:
        redirect_url += f"&text={urllib.parse.quote(str(text))}"
    
    return RedirectResponse(url=redirect_url)

