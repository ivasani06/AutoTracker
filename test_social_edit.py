from app import app, db, SocialPost, User
from datetime import datetime
import json

def test_social_api():
    # Setup context
    with app.app_context():
        # Ensure we have a user to "login" as (mocking login for internal test or using test_client)
        user = User.query.first()
        if not user:
            print("No user found, seeding...")
            # create temp user if needed, but app should have one
            return

        # 1. Create a Post via direct DB (to skip auth for setup)
        post = SocialPost(platform='Twitter', content='To be edited', scheduled_time=datetime.now(), status='Scheduled')
        db.session.add(post)
        db.session.commit()
        post_id = post.id
        print(f"Created post {post_id}")

    # Use test client for API calls
    client = app.test_client()
    
    # Mock Login (Flask-Login 'login_user' doesn't work easily in basic test client without session mocking)
    # Alternatively, we can temporarily disable @login_required or use a helper. 
    # For now, let's just try to call the function directly if possible, OR 
    # use the app context to simulate the logic.
    
    # Actually, proper way is to login via post request first then use client
    with client:
        # Login
        client.post('/login', data={'username': 'admin', 'password': 'password'}) 
        
        # 2. Update Post
        print("Testing Update...")
        resp = client.post(f'/api/social/posts/{post_id}/update', json={
            'content': 'Edited Content',
            'scheduled_time': '2026-12-31T23:59'
        })
        print(f"Update Status: {resp.status_code}, Resp: {resp.json}")
        
        # Verify DB
        with app.app_context():
            p = SocialPost.query.get(post_id)
            print(f"DB Content: {p.content}")
            if p.content == 'Edited Content':
                print("[PASS] Update Success")
            else:
                print("[FAIL] Update Failed")

        # 3. Delete Post
        print("Testing Delete...")
        resp = client.post(f'/api/social/posts/{post_id}/delete')
        print(f"Delete Status: {resp.status_code}, Resp: {resp.json}")
        
        # Verify DB
        with app.app_context():
            p = SocialPost.query.get(post_id)
            if not p:
                print("[PASS] Delete Success")
            else:
                print("[FAIL] Delete Failed")

if __name__ == "__main__":
    test_social_api()
