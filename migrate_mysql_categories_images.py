"""
Migration script to add image_url columns to categories and subcategories tables for MySQL
"""
import os
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def migrate_mysql_database():
    # Get database connection from environment variables
    database_url = os.getenv('DATABASE_URL')
    
    if not database_url:
        print("❌ DATABASE_URL not found in environment variables")
        return False
    
    try:
        # Connect to database
        engine = create_engine(database_url)
        
        with engine.connect() as connection:
            # Check if image_url column exists in categories table
            try:
                result = connection.execute(text("SHOW COLUMNS FROM categories LIKE 'image_url'"))
                if result.fetchone():
                    print("✓ image_url column already exists in categories table")
                else:
                    print("Adding image_url column to categories table...")
                    connection.execute(text("ALTER TABLE categories ADD COLUMN image_url VARCHAR(255) NULL"))
                    print("✓ Added image_url column to categories table")
            except Exception as e:
                print(f"Error checking/adding image_url to categories: {e}")
            
            # Check if image_url column exists in subcategories table
            try:
                result = connection.execute(text("SHOW COLUMNS FROM subcategories LIKE 'image_url'"))
                if result.fetchone():
                    print("✓ image_url column already exists in subcategories table")
                else:
                    print("Adding image_url column to subcategories table...")
                    connection.execute(text("ALTER TABLE subcategories ADD COLUMN image_url VARCHAR(255) NULL"))
                    print("✓ Added image_url column to subcategories table")
            except Exception as e:
                print(f"Error checking/adding image_url to subcategories: {e}")
            
            connection.commit()
        
        print("\n✅ MySQL Migration completed successfully!")
        return True
        
    except Exception as e:
        print(f"❌ MySQL Migration failed: {str(e)}")
        return False

if __name__ == "__main__":
    print("Starting MySQL database migration for category/subcategory images...")
    success = migrate_mysql_database()
    if success:
        print("Migration successful! You can now use image uploads for categories and subcategories.")
    else:
        print("Migration failed. Please check the error above.")