import requests
import time
import json
from sqlalchemy import create_engine, text

BASE_URL = "https://chatapp.webspidy.in"
DB_URL = "postgresql://chatapp:chatapp123@localhost:5434/chatapp_db"

def test_permanent_delete():
    # 1. Login
    user_a = "tester_purge"
    secret_a = "pass123"
    print(f"--- Logging in {user_a} ---")
    login_url = f"{BASE_URL}/directLogin?mobile={user_a}&secret_key={secret_a}&name=PurgeTest"
    res = requests.get(login_url, allow_redirects=False)
    
    redirect_url = res.headers.get('Location')
    import urllib.parse as urlparse
    params = urlparse.parse_qs(urlparse.urlparse(redirect_url).query)
    token = params.get('token', [None])[0]
    user_id = params.get('user_id', [None])[0]
    headers = {"Authorization": f"Bearer {token}"}
    
    # 2. Create Group with 5s duration
    print("\n--- Creating group with 5s duration ---")
    files = {
        'groupName': (None, 'Purge Group'),
        'createdBy': (None, str(user_id)),
        'users': (None, str(user_id)),
        'disappearing_duration': (None, '5')
    }
    res = requests.post(f"{BASE_URL}/createGroup", headers=headers, files=files)
    group_id = res.json()['id']
    print(f"Group {group_id} created.")

    # 3. Check DB immediately
    engine = create_engine(DB_URL)
    with engine.connect() as conn:
        count = conn.execute(text(f"SELECT count(*) FROM groups WHERE id = {group_id}")).scalar()
        print(f"Initial DB check: Group exists? {count > 0}")

    # 4. Wait 10s
    print("\n--- Waiting 10s ---")
    time.sleep(10)

    # 5. Call groupList (Triggers cleanup)
    print("\n--- Calling groupList to trigger cleanup ---")
    res = requests.get(f"{BASE_URL}/groupList", headers=headers)
    
    # 6. Check DB again
    with engine.connect() as conn:
        count = conn.execute(text(f"SELECT count(*) FROM groups WHERE id = {group_id}")).scalar()
        print(f"Final DB check: Group still in DB? {count > 0}")
        
        if count == 0:
            print("SUCCESS: Group permanently deleted from DB!")
        else:
            print(f"FAILED: Group still in DB (count={count})")

if __name__ == "__main__":
    test_permanent_delete()
