import asyncio
import os
from sqlalchemy.orm import Session
from sqlalchemy import text, func
from database import SessionLocal
from models import Message
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def cleanup_disappearing_messages():
    """
    Background task to permanently delete expired disappearing messages from the database
    and remove associated files from disk. Runs every 60 seconds.
    """
    logger.info("Starting disappearing messages cleanup worker...")
    while True:
        try:
            db = SessionLocal()
            try:
                # Find expired messages
                # Logic: duration > 0 AND (created_at + duration < NOW)
                expired_messages = db.query(Message).filter(
                    Message.disappearing_duration > 0,
                    Message.created_at + text("disappearing_duration * interval '1 second'") < func.now()
                ).all()
                
                if expired_messages:
                    count = len(expired_messages)
                    logger.info(f"Cleanup: Found {count} expired messages.")
                    
                    for msg in expired_messages:
                        # 1. Delete physical files
                        if msg.files:
                            for file_record in msg.files:
                                UPLOAD_DIR = "uploads"
                                filename = os.path.basename(file_record.file_path)
                                full_path = os.path.join(UPLOAD_DIR, filename)
                                
                                if os.path.exists(full_path):
                                    try:
                                        os.remove(full_path)
                                        logger.info(f"Deleted file: {full_path}")
                                    except Exception as fe:
                                        logger.error(f"Failed to delete file {full_path}: {fe}")
                                
                                if file_record.thumbnail_path:
                                    thumb_filename = os.path.basename(file_record.thumbnail_path)
                                    thumb_full_path = os.path.join(UPLOAD_DIR, thumb_filename)
                                    if os.path.exists(thumb_full_path):
                                        try:
                                            os.remove(thumb_full_path)
                                            logger.info(f"Deleted thumbnail: {thumb_full_path}")
                                        except Exception as te:
                                            logger.error(f"Failed to delete thumbnail {thumb_full_path}: {te}")
                        
                        # 2. Delete message from DB
                        # Cascade delete handles MessageFile and MessageRead entries
                        db.delete(msg)
                    
                    db.commit()
                    logger.info(f"Cleanup: Successfully deleted {count} messages and their files.")
                
                # Cleanup Expired Groups
                from models import Group, GroupMember
                expired_groups = db.query(Group).filter(
                    Group.disappearing_duration > 0,
                    Group.created_at + text("disappearing_duration * interval '1 second'") < func.now()
                ).all()

                if expired_groups:
                    group_count = len(expired_groups)
                    logger.info(f"Cleanup: Found {group_count} expired groups.")
                    
                    for group in expired_groups:
                        # Find all messages in this group
                        group_messages = db.query(Message).filter(Message.group_id == group.id).all()
                        for msg in group_messages:
                            # 1. Delete physical files
                            if msg.files:
                                for file_record in msg.files:
                                    UPLOAD_DIR = "uploads"
                                    filename = os.path.basename(file_record.file_path)
                                    full_path = os.path.join(UPLOAD_DIR, filename)
                                    if os.path.exists(full_path):
                                        try:
                                            os.remove(full_path)
                                        except Exception as fe:
                                            logger.error(f"Failed to delete file {full_path}: {fe}")
                                    
                                    if file_record.thumbnail_path:
                                        thumb_filename = os.path.basename(file_record.thumbnail_path)
                                        thumb_full_path = os.path.join(UPLOAD_DIR, thumb_filename)
                                        if os.path.exists(thumb_full_path):
                                            try:
                                                os.remove(thumb_full_path)
                                            except Exception as te:
                                                logger.error(f"Failed to delete thumbnail {thumb_full_path}: {te}")
                            
                            db.delete(msg)
                        
                        # Delete group members
                        db.query(GroupMember).filter(GroupMember.group_id == group.id).delete(synchronize_session=False)

                        # Delete group profile picture if exists
                        if group.profile_picture:
                            try:
                                full_path = os.path.join("uploads", os.path.basename(group.profile_picture))
                                if os.path.exists(full_path):
                                    os.remove(full_path)
                            except Exception as e:
                                logger.error(f"Failed to delete group profile pic {group.profile_picture}: {e}")
                        
                        # Delete group
                        db.delete(group)
                    
                    db.commit()
                    logger.info(f"Cleanup: Successfully deleted {group_count} groups and their contents.")
                
            except Exception as e:
                db.rollback()
                logger.error(f"Database error in cleanup loop: {e}")
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"Unexpected error in cleanup worker: {e}")
            
        # Wait for 1 minute before next run
        await asyncio.sleep(60)
