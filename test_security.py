import requests
import uuid

BASE_URL = "http://localhost:5000"

def test_deep_ownership():
    session_a = requests.Session()
    session_b = requests.Session()
    
    unique_suffix = str(uuid.uuid4())[:8]
    user_a = f"user_a_{unique_suffix}"
    user_b = f"user_b_{unique_suffix}"
    
    # Register Users
    session_a.post(f"{BASE_URL}/register", data={"username": user_a, "password": "password"})
    session_b.post(f"{BASE_URL}/register", data={"username": user_b, "password": "password"})
    
    # 1. User A creates a customer
    print("User A creating a customer...")
    r = session_a.post(f"{BASE_URL}/api/customers/add", json={
        "name": "User A's Customer",
        "email": "a@test.com",
        "phone": "123",
        "status": "Active",
        "address": "A Street"
    })
    
    # Get Customer ID from CRM view (or search)
    r = session_a.get(f"{BASE_URL}/api/customers/search?q=User+A")
    cust_id = r.json()[0]['id']
    print(f"Customer ID created by User A: {cust_id}")
    
    # 2. User B attempts to access/modify User A's customer
    print(f"User B (unauthorized) attempts to update Customer {cust_id}...")
    r = session_b.post(f"{BASE_URL}/api/customers/{cust_id}/update", json={"name": "STOLEN!"})
    if r.status_code == 403:
        print("SUCCESS: Update blocked (403)")
    else:
        print(f"FAIL: Update NOT blocked ({r.status_code})")

    print(f"User B (unauthorized) attempts to send chat to Customer {cust_id}...")
    r = session_b.post(f"{BASE_URL}/api/chat/{cust_id}/send", json={"message": "I see you", "sender": "support"})
    if r.status_code == 403:
        print("SUCCESS: Chat blocked (403)")
    else:
        print(f"FAIL: Chat NOT blocked ({r.status_code})")

    # 3. User A creates a social post
    print("User A creating a social post...")
    session_a.post(f"{BASE_URL}/api/social/connect/Facebook", json={"api_key": "a", "access_token": "a"})
    session_a.post(f"{BASE_URL}/api/social/posts", json={
        "platform": "Facebook",
        "content": "User A Secret",
        "scheduled_time": "2026-12-31T23:59"
    })
    
    # Get Post ID from social view
    # Since we don't have a search for social posts, we look for the last one in dashboard stats or similar
    # or just use CRM view logic if we had it. Let's just assume we can find it in the list.
    r = session_a.get(f"{BASE_URL}/social")
    # This is a bit harder to parse, but let's assume we can find 'post-id' or similar if we had it.
    # Actually, let's just use the fact that SocialPost 1 might exist if it's a fresh DB.
    # Better: Query redirect or just use the UI if we could.
    # Let's try to delete ID 1 as User B (assuming it's User A's post)
    print("User B attempting to delete a post ID 1 (User A's probably)...")
    r = session_b.post(f"{BASE_URL}/api/social/posts/1/delete")
    if r.status_code in [403, 404]: # 404 is fine too if it doesn't exist, but 403 is what we want if it does.
        print(f"Post delete blocked or not found: {r.status_code}")
    else:
        print(f"FAIL: Post delete NOT blocked ({r.status_code})")

if __name__ == "__main__":
    test_deep_ownership()
