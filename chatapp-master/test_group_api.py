import requests

BASE_URL = "http://127.0.0.1:8800"
mobile = 8697711811

# Auth
res = requests.post(f"{BASE_URL}/auth", json={"mobile": mobile})
res = requests.post(f"{BASE_URL}/otpVerify", json={"mobile": mobile, "otp": 123456})
token = res.json()["token"]
user_id = res.json()["user_id"]

headers = {"Authorization": f"Bearer {token}"}

# create group
# Note: createGroup now expects multipart/form-data
group_data = {
    "groupName": "Test API Group",
    "createdBy": str(user_id),
    "users": str(user_id) # Comma-separated string
}
# Optionally you could send a file here: files = {"file": open("test.jpg", "rb")}
res = requests.post(f"{BASE_URL}/createGroup", data=group_data, headers=headers)
print("Create Group Response:", res.status_code, res.json())

# get chat list
res = requests.get(f"{BASE_URL}/chatList", headers=headers)
print("Chat List Response:", res.status_code)
