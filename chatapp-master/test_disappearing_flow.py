import requests
import time
import json

BASE_URL = "https://chatapp.webspidy.in"

def test_disappearing_group():
    # 1. Login
    user_a = "tester_disappearing"
    secret_a = "pass123"
    print(f"--- Logging in {user_a} ---")
    login_url = f"{BASE_URL}/directLogin?mobile={user_a}&secret_key={secret_a}&name=DisappearTest"
    res = requests.get(login_url, allow_redirects=False)
    
    if res.status_code not in [302, 307]:
        print(f"Login failed: {res.status_code}")
        return

    redirect_url = res.headers.get('Location')
    import urllib.parse as urlparse
    parsed = urlparse.urlparse(redirect_url)
    params = urlparse.parse_qs(parsed.query)
    token = params.get('token', [None])[0]
    user_id = params.get('user_id', [None])[0]
    
    headers = {"Authorization": f"Bearer {token}"}
    
    # 2. Create Group with 5 second duration
    print("\n--- Creating group with 5s duration ---")
    # multipart/form-data
    files = {
        'groupName': (None, 'Temp Group'),
        'createdBy': (None, str(user_id)),
        'users': (None, str(user_id)), # add self
        'disappearing_duration': (None, '5')
    }
    res = requests.post(f"{BASE_URL}/createGroup", headers={"Authorization": f"Bearer {token}"}, files=files)
    
    if res.status_code != 200:
        print(f"Group creation failed: {res.status_code} - {res.text}")
        return
    
    group_info = res.json()
    group_id = group_info['id']
    print(f"Group created: {group_id}, Duration: {group_info['disappearing_duration']}")

    # 3. Check group list immediately
    print("\n--- Checking group list (Immediate) ---")
    res = requests.get(f"{BASE_URL}/groupList", headers=headers)
    groups = res.json()
    found = any(g['id'] == group_id for g in groups)
    print(f"Group found in list: {found}")
    
    if not found:
        print("Wait, group should be there immediately!")

    # 4. Wait for 7 seconds
    print("\n--- Waiting for 10 seconds (duration is 5s) ---")
    time.sleep(10)

    # 5. Check group list again
    print("\n--- Checking group list (After wait) ---")
    res = requests.get(f"{BASE_URL}/groupList", headers=headers)
    groups = res.json()
    found = any(g['id'] == group_id for g in groups)
    print(f"Group found in list: {found}")
    
    if found:
        print("FAILED: Group still exists after duration!")
    else:
        print("SUCCESS: Group vanished as expected!")

if __name__ == "__main__":
    test_disappearing_group()
