import requests
import random
import string

API_URL = "http://localhost:8800"
INTERNAL_SECRET = "CHAT_WEB_DIRECT_LOGIN_@2024"
USER_SECRET = "123456"

def get_random_user():
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=10))

def set_secret(token, user_id, secret):
    headers = {"Authorization": f"Bearer {token}"}
    data = {"secret_code": secret}
    res = requests.post(f"{API_URL}/profileUpdate", data=data, headers=headers)
    print(f"Set Secret Status: {res.status_code}")
    try:
        print(f"Set Secret Response: {res.json()}")
    except:
        print(f"Set Secret Response (raw): {res.text}")

def test_flow():
    MOBILE = get_random_user()
    print(f"Testing with unique user: {MOBILE}")

    # 1. First login (New User)
    print("\n--- Step 1: First login (New User) ---")
    res1 = requests.post(f"{API_URL}/directLogin", json={"mobile": MOBILE, "secret_key": INTERNAL_SECRET})
    print(f"Status: {res1.status_code}")
    data1 = res1.json()
    print(f"Response: {data1}")
    token = data1.get("token")
    uid = data1.get("user_id")

    if not token:
        print("Failed to get token in Step 1")
        return

    # 2. Set secret
    print("\n--- Step 2: Setting User Secret ---")
    set_secret(token, uid, USER_SECRET)

    # 3. Subsequent login with WRONG secret
    print("\n--- Step 3: Login with WRONG secret ---")
    res2 = requests.post(f"{API_URL}/directLogin", json={"mobile": MOBILE, "secret_key": "000000"})
    print(f"Status: {res2.status_code}")
    print(f"Response: {res2.json()}")

    # 4. Subsequent login with CORRECT secret
    print("\n--- Step 4: Login with CORRECT secret ---")
    res3 = requests.post(f"{API_URL}/directLogin", json={"mobile": MOBILE, "secret_key": USER_SECRET})
    print(f"Status: {res3.status_code}")
    print(f"Response: {res3.json()}")

if __name__ == "__main__":
    test_flow()
