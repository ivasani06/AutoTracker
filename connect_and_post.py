import requests
from datetime import datetime, timedelta

base_url = "http://127.0.0.1:5000"
s = requests.Session()

# Step 1: Register + Login
print("1. Registering user...")
s.post(f"{base_url}/register", data={"username": "admin", "password": "password"})

print("2. Logging in...")
r = s.post(f"{base_url}/login", data={"username": "admin", "password": "password"})
print(f"   Login: {'OK' if 'dashboard' in r.url else 'Already exists, trying login...'}")
if 'dashboard' not in r.url:
    r = s.post(f"{base_url}/login", data={"username": "admin", "password": "password"})
    print(f"   Login retry: {'OK' if 'dashboard' in r.url else 'FAILED'}")

# Step 2: Connect Twitter with real API keys
print("\n3. Connecting Twitter account...")
connect_data = {
    "api_key": "Qttem8R2yNiwoUq6F6UarJ7Yw",
    "api_secret": "zgas8FSUxu5HS0BOvr5j7pSOO08Mane45YSQydpJBUe6IFi5J6",
    "access_token": "2023956910228336641-aCvEvyKrRiMbfwalNZeZEMLE7gqAHR",
    "access_token_secret": "eShDlylPpmsb3NbjWhTEWmzzQW1bt0BYlS36eVMcVMJoh"
}

r = s.post(f"{base_url}/api/social/connect/Twitter", 
           json=connect_data,
           headers={"Content-Type": "application/json"})
result = r.json()
print(f"   Response: {result}")

if result.get("success"):
    print(f"   ✅ Twitter connected as @{result.get('username', 'unknown')}!")
    
    # Step 3: Schedule a post (1 minute from now so it posts quickly)
    post_time = datetime.now() + timedelta(minutes=1)
    post_data = {
        "platform": "Twitter",
        "content": "Hello from AutoTracker! 🚀 Testing automated social media scheduling. #AutoTracker #Python",
        "scheduled_time": post_time.strftime("%Y-%m-%dT%H:%M")
    }
    
    print(f"\n4. Scheduling tweet for {post_time.strftime('%H:%M')}...")
    r = s.post(f"{base_url}/api/social/posts",
               json=post_data,
               headers={"Content-Type": "application/json"})
    post_result = r.json()
    print(f"   Response: {post_result}")
    
    if post_result.get("success"):
        print(f"   ✅ Tweet scheduled! It will be posted at {post_time.strftime('%H:%M')}")
        print(f"   Content: \"{post_data['content']}\"")
        print(f"\n   The background scheduler checks every minute.")
        print(f"   Check your Twitter @Vasani_06 in about 1-2 minutes!")
    else:
        print(f"   ❌ Scheduling failed: {post_result}")
else:
    print(f"   ❌ Connection failed: {result}")
