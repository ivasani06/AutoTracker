import requests

s = requests.Session()
base_url = "http://127.0.0.1:5000"

print("Logging in as user '111'...")
payload = {'username': '111', 'password': 'password'}
r = s.post(f"{base_url}/login", data=payload)

print(f"Login Status: {r.status_code}")
print(f"Current URL: {r.url}")

# Check if we were redirected to dashboard (success)
if "dashboard" in r.url or r.status_code == 200:
    print("Login appears successful.")
else:
    print("Login failed or redirected elsewhere.")

print("Checking customers API...")
r = s.get(f"{base_url}/api/customers/search?q=")
print(f"Resource Status: {r.status_code}")
try:
    data = r.json()
    print(f"Found {len(data)} customers.")
    for c in data:
        print(f"  - {c['name']} (Owner ID: {c.get('user_id')})")
except Exception as e:
    print(f"Error parsing JSON: {e}")
    # print(r.text[:500]) # Uncomment if needed for deeper debug
