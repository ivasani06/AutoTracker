import requests
import time

def verify():
    base_url = "http://127.0.0.1:5000"
    print(f"Checking {base_url}...")
    
    # Wait for server
    for i in range(10):
        try:
            r = requests.get(base_url)
            if r.status_code == 200:
                print("Server is UP!")
                break
        except:
            time.sleep(1)
            print("Waiting for server...")
    else:
        print("Server failed to start.")
        return

    # Check key endpoints (Redirect to login is expected for protected routes)
    endpoints = [
        "/",
        "/crm",
        "/bills",
        "/subscriptions",
        "/social",
        "/chat",
        "/leads",
        "/api/stats/notifications"
    ]
    
    for ep in endpoints:
        try:
            r = requests.get(base_url + ep)
            # Should be 200 (Login) or 302 (Redirect) or 200 (Dashboard if auth disabled, but auth is enabled)
            # Since requests doesn't follow redirects by default unless configured, let's check.
            # Actually requests DOES follow redirects by default.
            # So if we are not logged in, we should hit /login (200).
            print(f"[{r.status_code}] {ep} -> {r.url}")
        except Exception as e:
            print(f"[FAIL] {ep}: {e}")

if __name__ == "__main__":
    verify()
