import requests
import json
import os
import jwt
from datetime import datetime, timedelta

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=1000)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, "4iHKFxOlgJDDx9JI5wNShjtADI2YD8aRXUShDGd1lwMw5L-nB1V1K2iC5wL9Yt9O", algorithm="HS256")
    return encoded_jwt

access_token = create_access_token(
    data={"sub": "8107721778", "role": "user", "role_id": 1, "account_status": "Active", "id": 22}
)

headers = {
    "Authorization": f"Bearer {access_token}",
    "Content-Type": "application/json",
    "accept": "application/json"
}
data = {
  "senderId": 22,
  "receiverId": 35,
  "page": 1,
  "role_id": 0
}
response = requests.post("http://localhost:8000/getChats", headers=headers, json=data)
print(response.status_code)
print(json.dumps(response.json(), indent=2))
