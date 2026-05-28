from app import app, db
import sqlite3
import os

def check_schema():
    with app.app_context():
        instance_db = os.path.join(app.root_path, 'instance', 'autotracker.db')
        root_db     = os.path.join(app.root_path, 'autotracker.db')
        db_path = instance_db if os.path.exists(instance_db) else root_db
        print(f"Checking DB: {db_path}")
        
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        
        tables = ['customer', 'bill', 'subscription', 'bank_account']
        for table in tables:
            print(f"\nTable: {table}")
            cur.execute(f"PRAGMA table_info({table})")
            for row in cur.fetchall():
                print(f"  {row[1]} ({row[2]})")
        
        conn.close()

if __name__ == "__main__":
    check_schema()
