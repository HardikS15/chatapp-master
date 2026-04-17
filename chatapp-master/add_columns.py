from sqlalchemy import text
from database import engine

def migrate():
    columns_to_add = [
        ("qr_session_id", "VARCHAR"),
        ("device_name", "VARCHAR"),
        ("device_os", "VARCHAR"),
        ("device_browser", "VARCHAR"),
        ("device_type", "VARCHAR DEFAULT 'web'"),
        ("ip_address", "VARCHAR"),
        ("is_active", "BOOLEAN DEFAULT TRUE"),
        ("last_active", "TIMESTAMP DEFAULT CURRENT_TIMESTAMP"),
    ]
    
    with engine.connect() as conn:
        for col_name, col_type in columns_to_add:
            print(f"Adding column {col_name}...")
            try:
                conn.execute(text(f"ALTER TABLE linked_devices ADD COLUMN {col_name} {col_type}"))
                conn.commit()
                print(f"Successfully added {col_name}")
            except Exception as e:
                print(f"Could not add {col_name} (it might already exist): {e}")

if __name__ == "__main__":
    migrate()
