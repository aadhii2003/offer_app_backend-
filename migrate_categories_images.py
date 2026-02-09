"""
Migration script to add image_url columns to categories and subcategories tables
"""
import sqlite3
import os
from pathlib import Path

def migrate_database():
    # Database path
    db_path = "d4d_test.db"
    
    if not os.path.exists(db_path):
        print(f"Database file {db_path} not found!")
        return False
    
    try:
        # Connect to database
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Check if image_url column exists in categories table
        cursor.execute("PRAGMA table_info(categories)")
        columns = [column[1] for column in cursor.fetchall()]
        
        if 'image_url' not in columns:
            print("Adding image_url column to categories table...")
            cursor.execute("ALTER TABLE categories ADD COLUMN image_url TEXT")
            print("✓ Added image_url column to categories table")
        else:
            print("✓ image_url column already exists in categories table")
        
        # Check if image_url column exists in subcategories table
        cursor.execute("PRAGMA table_info(subcategories)")
        columns = [column[1] for column in cursor.fetchall()]
        
        if 'image_url' not in columns:
            print("Adding image_url column to subcategories table...")
            cursor.execute("ALTER TABLE subcategories ADD COLUMN image_url TEXT")
            print("✓ Added image_url column to subcategories table")
        else:
            print("✓ image_url column already exists in subcategories table")
        
        # Commit changes
        conn.commit()
        conn.close()
        
        print("\n✅ Migration completed successfully!")
        return True
        
    except Exception as e:
        print(f"❌ Migration failed: {str(e)}")
        return False

if __name__ == "__main__":
    print("Starting database migration for category/subcategory images...")
    success = migrate_database()
    if success:
        print("Migration successful! You can now use image uploads for categories and subcategories.")
    else:
        print("Migration failed. Please check the error above.")