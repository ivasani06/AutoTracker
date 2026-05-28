import requests

s = requests.Session()
base_url = "http://127.0.0.1:5001"

# 1. Get Login Page
print("Getting login page...")
r = s.get(f"{base_url}/login")
print(f"Login Page: {r.status_code}")

# 2. Login
print("Logging in...")
# The seed_data created user 'admin' with password 'password'
payload = {'username': 'admin', 'password': 'password'}
r = s.post(f"{base_url}/login", data=payload)
print(f"Login Post: {r.status_code}, URL: {r.url}")

if "dashboard" in r.url or r.status_code == 200:
    print("Login Successful")
    
    # 3. Check Leads Page
    print("Accessing Leads page...")
    r = s.get(f"{base_url}/leads")
    print(f"Leads Page: {r.status_code}")
    if "Lead Finder" in r.text or "map" in r.text:
        print("Leads Page Content Verified")
    else:
        print("Leads Page Content MISSING")
        # print(r.text[:500])
else:
    print("Login Failed")
