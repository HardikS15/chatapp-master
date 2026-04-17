from fastapi import APIRouter, Depends, HTTPException, status, Form, File, UploadFile
from sqlalchemy.orm import Session
from database import get_db
from models import Note, User
from schemas import NoteResponse, NoteListItem
from typing import List, Optional
import os
import uuid

router = APIRouter(prefix="", tags=["Notes"])

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Allowed image file types
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB

def is_valid_image_file(filename: str) -> bool:
    """Check if file is a valid image"""
    if not filename:
        return False
    ext = os.path.splitext(filename.lower())[1]
    return ext in ALLOWED_EXTENSIONS

@router.post("/notes/create", response_model=NoteResponse)
async def create_note(
    title: str = Form(...),
    content: Optional[str] = Form(None),
    userId: int = Form(...),
    image: List[UploadFile] = File([], description="Multiple images for the note"),
    db: Session = Depends(get_db)
):
    """
    Create a new note for a user with optional image.
    """
    user = db.query(User).filter(User.id == userId).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    image_urls = []
    if image:
        for img in image:
            if img and img.filename:
                # Validate file type
                if not is_valid_image_file(img.filename):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Invalid file type. Allowed types: {', '.join(ALLOWED_EXTENSIONS)}"
                    )
                
                # Read file content to check size
                file_content = await img.read()
                file_size = len(file_content)
                
                # Validate file size
                if file_size > MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"File too large. Maximum size is {MAX_FILE_SIZE / (1024*1024)}MB"
                    )
                
                # Generate unique filename
                file_extension = os.path.splitext(img.filename)[1].lower()
                unique_filename = f"note_{userId}_{uuid.uuid4().hex[:8]}{file_extension}"
                file_path = os.path.join(UPLOAD_DIR, unique_filename)
                
                # Save file
                with open(file_path, "wb") as buffer:
                    buffer.write(file_content)
                
                image_urls.append(f"/uploads/{unique_filename}")
        
    image_url_str = ",".join(image_urls) if image_urls else None
    
    note = Note(
        user_id=userId,
        title=title,
        content=content,
        image_url=image_url_str
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return note

@router.get("/notes/list/{user_id}", response_model=List[NoteListItem])
async def list_notes(user_id: int, db: Session = Depends(get_db)):
    """
    Get all notes for a specific user.
    Includes title and a snippet of the content.
    """
    notes = db.query(Note).filter(Note.user_id == user_id).order_by(Note.updated_at.desc()).all()
    return notes

@router.get("/notes/{note_id}", response_model=NoteResponse)
async def get_note(note_id: int, db: Session = Depends(get_db)):
    """
    Get detailed information about a specific note by ID.
    """
    note = db.query(Note).filter(Note.id == note_id).first()
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    return note

@router.put("/notes/update", response_model=NoteResponse)
async def update_note(
    noteId: int = Form(...),
    title: Optional[str] = Form(None),
    content: Optional[str] = Form(None),
    existing_images: Optional[str] = Form(None, description="Comma-separated URLs of existing images to keep"),
    image: List[UploadFile] = File([], description="New images to upload and add to the note"),
    db: Session = Depends(get_db)
):
    """
    Update an existing note's title, content, or images.
    
    - `existing_images`: Comma-separated URLs of old images to KEEP (e.g. "/uploads/note_1_abc.jpg,/uploads/note_1_xyz.jpg").
      Any old image NOT included here will be deleted from disk.
    - `image`: New image files to upload and append.
    
    Final image list = kept existing images + newly uploaded images.
    If neither param is provided, images remain unchanged.
    """
    note = db.query(Note).filter(Note.id == noteId).first()
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    
    if title is not None:
        note.title = title
    if content is not None:
        note.content = content

    # Determine if the client sent any image-related data
    has_new_uploads = any(img and img.filename for img in image) if image else False
    images_field_sent = existing_images is not None or has_new_uploads

    if images_field_sent:
        # Parse the list of existing image URLs the client wants to keep.
        # Normalize: frontend may send full URLs (https://chatapp.webspidy.in/uploads/x.jpg)
        # but DB stores relative paths (/uploads/x.jpg). Strip the base URL prefix.
        from utils import BASE_URL as _BASE_URL
        kept_urls = []
        if existing_images:
            for url in existing_images.split(","):
                url = url.strip()
                if not url:
                    continue
                # Convert full URL → relative path
                if url.startswith(_BASE_URL):
                    url = url[len(_BASE_URL):]
                # Ensure leading slash
                if not url.startswith("/"):
                    url = "/" + url
                kept_urls.append(url)

        # Upload new images
        new_urls = []
        if image:
            for img in image:
                if img and img.filename:
                    # Validate file type
                    if not is_valid_image_file(img.filename):
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"Invalid file type. Allowed types: {', '.join(ALLOWED_EXTENSIONS)}"
                        )

                    # Read file content to check size
                    file_content = await img.read()
                    file_size = len(file_content)

                    # Validate file size
                    if file_size > MAX_FILE_SIZE:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"File too large. Maximum size is {MAX_FILE_SIZE / (1024*1024)}MB"
                        )

                    # Generate unique filename
                    file_extension = os.path.splitext(img.filename)[1].lower()
                    unique_filename = f"note_{note.user_id}_{uuid.uuid4().hex[:8]}{file_extension}"
                    file_path = os.path.join(UPLOAD_DIR, unique_filename)

                    # Save file
                    with open(file_path, "wb") as buffer:
                        buffer.write(file_content)

                    new_urls.append(f"/uploads/{unique_filename}")

        # Delete old images that are NOT in the kept list
        if note.image_url:
            old_urls = [u.strip() for u in note.image_url.split(",") if u.strip()]
            for old_url in old_urls:
                if old_url not in kept_urls:
                    old_file_path = old_url.strip("/").replace("uploads/", UPLOAD_DIR + "/")
                    if os.path.exists(old_file_path):
                        try:
                            os.remove(old_file_path)
                        except Exception:
                            pass

        # Merge: kept existing + newly uploaded
        final_urls = kept_urls + new_urls
        note.image_url = ",".join(final_urls) if final_urls else None

    db.commit()
    db.refresh(note)
    return note

@router.delete("/notes/delete/{note_id}")
async def delete_note(note_id: int, db: Session = Depends(get_db)):
    """
    Delete a note by ID.
    """
    note = db.query(Note).filter(Note.id == note_id).first()
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    
    # Delete associated images if exist
    if note.image_url:
        old_urls = note.image_url.split(',')
        for old_url in old_urls:
            old_file_path = old_url.strip("/").replace("uploads/", UPLOAD_DIR + "/")
            if os.path.exists(old_file_path):
                try:
                    os.remove(old_file_path)
                except Exception:
                    pass
                
    db.delete(note)
    db.commit()
    return {"message": "Note deleted successfully"}
