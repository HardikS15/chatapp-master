import requests

API_URL = "http://localhost:8800" # Assuming the app is running on 8800
SECRET_KEY = "CHAT_WEB_DIRECT_LOGIN_@2024"

def test_direct_login(mobile):
    payload = {
        "mobile": mobile,
        "secret_key": SECRET_KEY
    }
    try:
        response = requests.post(f"{API_URL}/directLogin", json=payload)
        print(f"Status Code: {response.status_code}")
        print(f"Response: {response.json()}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    # Test with a new numeric mobile
    test_direct_login("9876543210")
    # Test with a string username (as requested by user)
    test_direct_login("test_user_789")
