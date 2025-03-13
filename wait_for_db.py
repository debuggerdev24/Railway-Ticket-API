import os
import time
import psycopg2
from psycopg2 import OperationalError

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@db:5432/railway_db")

def wait_for_db():
    retries = 10
    delay = 2  # seconds
    for i in range(retries):
        try:
            conn = psycopg2.connect(DATABASE_URL)
            conn.close()
            print("Database is ready!")
            return
        except OperationalError as e:
            print(f"Waiting for database... ({i+1}/{retries}) - Error: {e}")
            time.sleep(delay)
    raise Exception("Database connection failed after retries")

if __name__ == "__main__":
    wait_for_db()