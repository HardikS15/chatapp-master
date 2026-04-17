from database import SessionLocal
from models import Group, GroupMember
from sqlalchemy import text, func, or_

db = SessionLocal()
try:
    # Test background tasks query
    groups = db.query(Group).filter(
        Group.disappearing_duration > 0,
        Group.created_at + text("disappearing_duration * interval '1 second'") < func.now()
    ).all()
    print("Background query works! Found:", len(groups))

    # Test routers/group.py query
    from models import User
    current_user_id = 1
    groups_with_members = (
        db.query(Group, GroupMember)
        .join(GroupMember, Group.id == GroupMember.group_id)
        .filter(
            GroupMember.user_id == current_user_id,
            GroupMember.is_removed == False,
            or_(
                Group.disappearing_duration == 0,
                Group.created_at + text("groups.disappearing_duration * interval '1 second'") > func.now()
            )
        )
        .all()
    )
    print("Endpoint query works! Found:", len(groups_with_members))
except Exception as e:
    print("Error:", e)
finally:
    db.close()
