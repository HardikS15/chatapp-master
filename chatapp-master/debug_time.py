from sqlalchemy import create_engine, text, func, Column, Integer, String, DateTime
from sqlalchemy.orm import sessionmaker, declarative_base
from datetime import datetime
import os

DATABASE_URL = "postgresql://chatapp:chatapp123@localhost:5434/chatapp_db"
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class Group(Base):
    __tablename__ = "groups"
    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime)
    disappearing_duration = Column(Integer)

def check_time():
    db = SessionLocal()
    try:
        py_now = datetime.now()
        db_now = db.query(func.now()).scalar()
        
        print(f"Python Now: {py_now}")
        print(f"DB Now (func.now()): {db_now}")
        
        group = db.query(Group).first()
        if group:
            print(f"Group ID {group.id} Created At: {group.created_at}")
            print(f"Duration: {group.disappearing_duration}")
            
            # Check the comparison value used in the query
            test_query = db.query(
                Group.created_at + text("disappearing_duration * interval '1 second'"),
                func.now()
            ).filter(Group.id == group.id).first()
            if test_query:
                print(f"Calculated Expiry: {test_query[0]}")
                print(f"Is Expiry > Now? {test_query[0] > test_query[1]}")
        else:
            print("No groups found to test.")
    finally:
        db.close()

if __name__ == "__main__":
    check_time()
