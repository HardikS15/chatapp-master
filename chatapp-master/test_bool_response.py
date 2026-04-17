import requests
import json

BASE_URL = "https://chatapp.webspidy.in"

def test_boolean_response():
    # 1. Login
    user_a = "tester_bool"
    secret_a = "pass123"
    print(f"--- Logging in {user_a} ---")
    login_url = f"{BASE_URL}/directLogin?mobile={user_a}&secret_key={secret_a}&name=BoolTest"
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
    
    # 2. Create Group with Duration 0 (Off)
    print("\n--- Creating group with duration 0 (Off) ---")
    files = {
        'groupName': (None, 'Off Group'),
        'createdBy': (None, str(user_id)),
        'users': (None, str(user_id)),
        'disappearing_duration': (None, '0')
    }
    res = requests.post(f"{BASE_URL}/createGroup", headers=headers, files=files)
    group_info = res.json()
    print(f"Group Response duration: {group_info.get('disappearing_duration')} (Type: {type(group_info.get('disappearing_duration'))})")

    # 3. Create Group with 'false' string
    print("\n--- Creating group with duration 'false' string ---")
    files['disappearing_duration'] = (None, 'false')
    files['groupName'] = (None, 'False Group')
    res = requests.post(f"{BASE_URL}/createGroup", headers=headers, files=files)
    group_info = res.json()
    print(f"Group Response duration: {group_info.get('disappearing_duration')} (Type: {type(group_info.get('disappearing_duration'))})")

    # 4. Check groupList
    print("\n--- Checking groupList for boolean false ---")
    res = requests.get(f"{BASE_URL}/groupList", headers=headers)
    groups = res.json()
    for g in groups:
        if g['name'] in ['Off Group', 'False Group']:
            print(f"Group '{g['name']}' list duration: {g['disappearing_duration']} (Type: {type(g['disappearing_duration'])})")

if __name__ == "__main__":
    test_boolean_response()
