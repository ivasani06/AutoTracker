from app import app, Bill

with app.app_context():
    count = Bill.query.count()
    print(f"Total Bills: {count}")
