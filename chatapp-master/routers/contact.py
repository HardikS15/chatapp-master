from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from database import get_db
from models import User, Contact
from schemas import ContactListRequest, ContactResponse, UpdateContactRequest
from auth import get_current_user
from utils import safe_mobile
import re

router = APIRouter(prefix="", tags=["Contact"])

def normalize_mobile(mobile: str) -> str:
    """Normalize mobile number by removing spaces, +, and country codes"""
    # Remove all non-digit characters
    digits = re.sub(r'\D', '', mobile)
    # Remove country code if present (assuming +91 for India)
    if digits.startswith('91') and len(digits) == 12:
        digits = digits[2:]
    return digits

@router.get("/contacts")
async def get_contacts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get User's Contacts (All Contacts with Availability Status)
    
    Retrieves ALL contacts saved by the authenticated user, both registered and non-registered.
    Each contact includes an `available` status field indicating whether they are registered 
    on this app (available=true) or not (available=false). This allows users to see all 
    their contacts and identify which ones can receive messages.
    
    **Authentication:** Required (Bearer token)
    
    **Response:** Array of contact objects, each containing:
    - `id` (int, nullable): User ID of the contact (null if not registered)
    - `mobile` (int): Contact's mobile number
    - `name` (str, nullable): Contact's display name
    - `profile_picture` (str, nullable): URL to contact's profile picture (null if not registered)
    - `available` (bool): True if contact is registered on app, False if not registered
    
    **Example Response:**
    ```json
    [
        {
            "id": 6,
            "mobile": 9326617645,
            "name": "Test User",
            "profile_picture": null,
            "available": true
        },
        {
            "id": null,
            "mobile": 8055257791,
            "name": null,
            "profile_picture": null,
            "available": false
        },
        {
            "id": null,
            "mobile": 8426073495,
            "name": null,
            "profile_picture": null,
            "available": false
        }
    ]
    ```
    
    **Note:**
    - Returns ALL saved contacts (both registered and non-registered)
    - `available: true` means contact is registered and can receive messages
    - `available: false` means contact is not registered on the app
    - Only contacts with `available: true` can receive messages via `/sendMessage`
    - Contacts are sorted: registered contacts first (available=true), then non-registered (available=false)
    - Within each group, contacts are sorted by mobile number
    - Contacts are synced and saved via `/contactList` endpoint
    """
    # Get all saved contacts for current user
    contacts = db.query(Contact).filter(Contact.user_id == current_user.id).all()
    
    contact_list = []
    for contact in contacts:
        # Check if contact is a registered user
        user = db.query(User).filter(User.mobile == contact.contact_mobile).first()
        
        if user:
            # Registered user - available for messaging
            contact_list.append(ContactResponse(
                id=user.id,
                mobile=safe_mobile(contact.contact_mobile),
                name=contact.contact_name or user.name,
                profile_picture=user.profile_picture,
                about=user.about,
                available=True
            ))
        else:
            # Non-registered user - not available for messaging
            contact_list.append(ContactResponse(
                id=None,
                mobile=safe_mobile(contact.contact_mobile),
                name=contact.contact_name,
                profile_picture=None,
                available=False
            ))
    
    # Sort contacts: registered (available=True) first, then non-registered (available=False)
    contact_list.sort(key=lambda x: (not x.available, x.mobile))
    
    return contact_list

@router.post("/contactList")
async def sync_contact_list(
    request: ContactListRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Sync Contact List and Save Contacts
    
    Syncs the user's contact list by matching mobile numbers with registered users.
    Saves ALL contacts to the database (even if not registered), but only returns 
    contacts that are registered users on this app. Mobile numbers are normalized 
    (removes spaces, +, country codes) before matching.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `mobileNumbers` (array[str]): List of mobile numbers to sync (can include registered and non-registered users)
    
    **Response:** Array of contact objects (ONLY registered users on this app), each containing:
    - `id` (int): User ID
    - `mobile` (int): User's mobile number
    - `name` (str, nullable): User's display name
    - `profile_picture` (str, nullable): URL to user's profile picture
    
    **Example Request:**
    ```json
    {
        "mobileNumbers": ["9876543210", "+91 7726828026", "123-456-7890", "9999999999"]
    }
    ```
    
    **Example Response:**
    ```json
    [
        {
            "id": 5,
            "mobile": 9876543210,
            "name": "Jane Doe",
            "profile_picture": "/uploads/profile_5_xyz789.jpg"
        },
        {
            "id": 3,
            "mobile": 7726828026,
            "name": "John Doe",
            "profile_picture": null
        }
    ]
    ```
    
    **Note:**
    - ALL contacts are saved to database (registered and non-registered)
    - Only registered users are returned in response
    - Mobile numbers are normalized before matching
    - Duplicate contacts are not added
    - Country codes (like +91) are automatically removed
    - Use `/contacts` endpoint to retrieve all saved contacts that are registered users
    """
    normalized_numbers = [normalize_mobile(num) for num in request.mobileNumbers]
    
    # Remove duplicates
    normalized_numbers = list(set(normalized_numbers))
    
    # Find users with matching mobile numbers (registered users only)
    registered_users = db.query(User).filter(User.mobile.in_(normalized_numbers)).all()
    registered_mobiles = {user.mobile for user in registered_users}
    
    # Save ALL contacts (both registered and non-registered)
    for mobile_num in normalized_numbers:
        # Check if contact already exists
        existing_contact = db.query(Contact).filter(
            Contact.user_id == current_user.id,
            Contact.contact_mobile == mobile_num
        ).first()
        
        if not existing_contact:
            # Find user if registered
            user = next((u for u in registered_users if u.mobile == mobile_num), None)
            
            # Save contact (even if user is not registered)
            contact = Contact(
                user_id=current_user.id,
                contact_mobile=mobile_num,
                contact_name=user.name if user else None  # Use registered name if available
            )
            db.add(contact)
    
    db.commit()
    
    # Return ONLY registered users (users on this app) with available status
    contact_list = [
        ContactResponse(
            id=user.id,
            mobile=safe_mobile(user.mobile),
            name=user.name,
            profile_picture=user.profile_picture,
            about=user.about,
            available=True
        )
        for user in registered_users
    ]
    
    return contact_list


@router.post("/updateContact")
async def update_contact(
    request: UpdateContactRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Update Contact Name Manually
    
    Updates the display name of a contact for the authenticated user.
    Normalization is applied to the mobile number before matching.
    
    **Authentication:** Required (Bearer token)
    
    **Request Body:**
    - `contactMobile` (str): Mobile number of the contact to update
    - `contactName` (str): New display name for the contact
    
    **Response:**
    - `success` (bool): Success status
    - `message` (str): Success message
    - `data` (dict): Object containing:
        - `contact_mobile`: The updated contact's mobile
        - `contact_name`: The new name
    """
    normalized_mobile = normalize_mobile(request.contactMobile)
    
    # Check if contact exists for this user
    contact = db.query(Contact).filter(
        Contact.user_id == current_user.id,
        Contact.contact_mobile == normalized_mobile
    ).first()
    
    if not contact:
        # If contact doesn't exist, create it
        contact = Contact(
            user_id=current_user.id,
            contact_mobile=normalized_mobile,
            contact_name=request.contactName
        )
        db.add(contact)
    else:
        # Update existing contact
        contact.contact_name = request.contactName
    
    db.commit()
    
    return {
        "success": True,
        "message": "Contact name updated successfully",
        "data": {
            "contact_mobile": normalized_mobile,
            "contact_name": request.contactName
        }
    }

