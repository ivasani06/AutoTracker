import requests
import sys

def verify():
    base = "http://127.0.0.1:5000"
    s = requests.Session()
    
    print("Logging in...")
    r = s.post(f"{base}/login", data={'username': 'admin', 'password': 'password'})
    if r.status_code != 200:
        print("Login failed")
        sys.exit(1)
        
    print("Fetching revenue stats...")
    r = s.get(f"{base}/api/stats/revenue")
    
    if r.status_code != 200:
        print(f"Failed to get stats: {r.status_code}")
        print(r.text)
        sys.exit(1)
        
    data = r.json()
    print("Revenue Data:")
    print(data)
    
    if 'labels' in data and 'paid' in data and 'unpaid' in data:
        print("SUCCESS: JSON structure correct.")
    else:
        print("FAILURE: JSON structure incorrect.")
        sys.exit(1)

if __name__ == "__main__":
    verify()
