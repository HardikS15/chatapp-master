import requests
import json
import time

BASE_URL = "https://chatapp.webspidy.in"

def test_flow():
    # 1. Direct Login (Create/Login User A)
    user_a = "tester_alpha"
    secret_a = "pass123"
    print(f"--- Testing Direct Login for {user_a} ---")
    
    login_url = f"{BASE_URL}/directLogin?mobile={user_a}&secret_key={secret_a}&name=AlphaUser"
    res = requests.get(login_url, allow_redirects=False)
    
    if res.status_code == 307 or res.status_code == 302:
        redirect_url = res.headers.get('Location')
        print(f"Redirected to: {redirect_url}")
        
        # Extract token from redirect URL
        import urllib.parse as urlparse
        parsed = urlparse.urlparse(redirect_url)
        params = urlparse.parse_qs(parsed.query)
        token = params.get('token', [None])[0]
        user_id_a = params.get('user_id', [None])[0]
        
        if not token:
            print("FAILED: Token not found in redirect URL")
            return
        
        print(f"Token acquired. User ID: {user_id_a}")
    else:
        print(f"FAILED: Direct login status {res.status_code}")
        print(res.text)
        return

    headers = {"Authorization": f"Bearer {token}"}

    # 2. Verify Profile
    print("\n--- Verifying Profile ---")
    res = requests.get(f"{BASE_URL}/getmyprofile", headers=headers)
    print(f"Status: {res.status_code}")
    profile = res.json()
    print(f"Profile: {profile.get('mobile')} - {profile.get('name')}")

    # 3. Create/Ensure User B exists
    user_b = "tester_beta"
    secret_b = "pass456"
    print(f"\n--- Ensuring User B ({user_b}) exists ---")
    requests.get(f"{BASE_URL}/directLogin?mobile={user_b}&secret_key={secret_b}&name=BetaUser")

    # 4. Search for User B
    print("\n--- Searching for User B ---")
    res = requests.get(f"{BASE_URL}/customers?search={user_b}", headers=headers)
    search_results = res.json()
    print(f"Found {search_results.get('total_count')} users")
    
    # 5. Send Message to User B
    print("\n--- Sending Message to User B ---")
    msg_data = {
        "receiverMobile": user_b,
        "content": "Hello Beta, I am Alpha. This is a direct login test.",
        "messageType": "text"
    }
    res = requests.post(f"{BASE_URL}/sendMessage", headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"}, json=msg_data)
    print(f"Send Message Status: {res.status_code}")
    if res.status_code == 200:
        print("SUCCESS: Message sent successfully!")
        print(res.json())
    else:
        print(f"FAILED: {res.text}")

    # 6. Fetch Chats with User B
    print("\n--- Fetching Chats with User B ---")
    chat_req = {
        "mobile": user_b,
        "page": 1
    }
    res = requests.post(f"{BASE_URL}/getChatsByMobile", headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"}, json=chat_req)
    print(f"Status: {res.status_code}")
    if res.status_code == 200:
        messages = res.json().get('messages', [])
        print(f"Retrieved {len(messages)} messages")
        if messages:
            print(f"Last message: {messages[-1].get('content')}")
    else:
        print(f"FAILED: {res.text}")

if __name__ == "__main__":
    test_flow()
