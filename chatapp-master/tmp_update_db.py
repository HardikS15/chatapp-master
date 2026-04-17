from sqlalchemy import create_engine, text
from database import DATABASE_URL

db_url = "postgresql://chatapp:chatapp123@localhost:5434/chatapp_db"
engine = create_engine(db_url)
with engine.connect() as conn:
    with conn.begin():
        try:
            conn.execute(text("ALTER TABLE chats ADD COLUMN deleted_by_user1 BOOLEAN DEFAULT FALSE;"))
            print("deleted_by_user1 added")
        except Exception as e:
            print("deleted_by_user1 error:", e)

        try:
            conn.execute(text("ALTER TABLE chats ADD COLUMN deleted_by_user2 BOOLEAN DEFAULT FALSE;"))
            print("deleted_by_user2 added")
        except Exception as e:
            print("deleted_by_user2 error:", e)
    print("Columns added!")
