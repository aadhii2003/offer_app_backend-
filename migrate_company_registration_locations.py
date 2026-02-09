from sqlalchemy import create_engine, text
from app.database import SQLALCHEMY_DATABASE_URL
from app.models import Base
from app import models  # Import all models

def add_location_columns_to_company_registrations():
    engine = create_engine(SQLALCHEMY_DATABASE_URL)
    
    # Add country_id column
    with engine.connect() as conn:
        # Check if columns already exist
        result = conn.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'company_registrations' 
            AND column_name IN ('country_id', 'city_id')
        """))
        
        existing_columns = [row[0] for row in result.fetchall()]
        
        # Add country_id column if it doesn't exist
        if 'country_id' not in existing_columns:
            print("Adding country_id column to company_registrations...")
            conn.execute(text("ALTER TABLE company_registrations ADD COLUMN country_id INTEGER NULL"))
            conn.execute(text("ALTER TABLE company_registrations ADD CONSTRAINT fk_company_registrations_country_id FOREIGN KEY (country_id) REFERENCES countries(id)"))
        
        # Add city_id column if it doesn't exist
        if 'city_id' not in existing_columns:
            print("Adding city_id column to company_registrations...")
            conn.execute(text("ALTER TABLE company_registrations ADD COLUMN city_id INTEGER NULL"))
            conn.execute(text("ALTER TABLE company_registrations ADD CONSTRAINT fk_company_registrations_city_id FOREIGN KEY (city_id) REFERENCES cities(id)"))
        
        conn.commit()
        print("Migration completed successfully!")

if __name__ == "__main__":
    add_location_columns_to_company_registrations()