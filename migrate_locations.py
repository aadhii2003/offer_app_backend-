#!/usr/bin/env python
"""
Migration script to add country and city tables and populate them with existing location data.
This script should be run once to migrate the existing data to the new location structure.
"""

import os
import sys
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models import Base, Country, City, Company, Branch
from app.database import get_db

# Load database URL
from dotenv import load_dotenv
load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

def populate_countries_and_cities():
    # Create database engine and session
    engine = create_engine(DATABASE_URL)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    
    try:
        # Create the tables if they don't exist
        Base.metadata.create_all(bind=engine)
        
        # Define some common countries and their cities
        # We'll extract unique countries and cities from existing location data
        existing_companies = db.query(Company).filter(Company.location.isnot(None)).all()
        
        # Dictionary to store country and city mappings
        country_map = {}
        city_map = {}
        
        # Process existing company locations to extract countries and cities
        for company in existing_companies:
            if company.location:
                # Assuming location is in format "city, country" or just "country"
                location_parts = [part.strip() for part in company.location.split(",")]
                
                if len(location_parts) >= 2:
                    city_name = location_parts[0]
                    country_name = location_parts[1]
                elif len(location_parts) == 1:
                    city_name = ""
                    country_name = location_parts[0]
                else:
                    continue
                
                # Create or get country
                if country_name.lower() not in country_map:
                    country = db.query(Country).filter(Country.name.ilike(country_name)).first()
                    if not country:
                        country = Country(name=country_name)
                        db.add(country)
                        db.flush()  # Get the ID
                    country_map[country_name.lower()] = country
                
                # Create or get city
                city_key = f"{city_name.lower()}_{country_name.lower()}"
                if city_key not in city_map:
                    country = country_map[country_name.lower()]
                    city = db.query(City).filter(
                        City.name.ilike(city_name),
                        City.country_id == country.id
                    ).first()
                    
                    if not city and city_name:  # Only create city if it's not empty
                        city = City(name=city_name, country_id=country.id)
                        db.add(city)
                        db.flush()  # Get the ID
                        city_map[city_key] = city
        
        # Now update companies with country_id and city_id
        for company in existing_companies:
            if company.location:
                location_parts = [part.strip() for part in company.location.split(",")]
                
                if len(location_parts) >= 2:
                    city_name = location_parts[0]
                    country_name = location_parts[1]
                elif len(location_parts) == 1:
                    city_name = ""
                    country_name = location_parts[0]
                else:
                    continue
                
                # Set country_id
                country_key = country_name.lower()
                if country_key in country_map:
                    company.country_id = country_map[country_key].id
                
                # Set city_id if city exists
                city_key = f"{city_name.lower()}_{country_name.lower()}"
                if city_key in city_map and city_name:
                    company.city_id = city_map[city_key].id
        
        # Process existing branches similarly
        existing_branches = db.query(Branch).filter(Branch.country.isnot(None)).all()
        for branch in existing_branches:
            if branch.country:
                # For branches, country and city are separate fields
                country_name = branch.country
                city_name = branch.city if branch.city else ""
                
                # Create or get country
                if country_name.lower() not in country_map:
                    country = db.query(Country).filter(Country.name.ilike(country_name)).first()
                    if not country:
                        country = Country(name=country_name)
                        db.add(country)
                        db.flush()  # Get the ID
                    country_map[country_name.lower()] = country
                
                # Create or get city if it exists
                if city_name:
                    city_key = f"{city_name.lower()}_{country_name.lower()}"
                    if city_key not in city_map:
                        country = country_map[country_name.lower()]
                        city = db.query(City).filter(
                            City.name.ilike(city_name),
                            City.country_id == country.id
                        ).first()
                        
                        if not city:
                            city = City(name=city_name, country_id=country.id)
                            db.add(city)
                            db.flush()  # Get the ID
                            city_map[city_key] = city
                    
                    # Set country_id and city_id for branch
                    branch.country_id = country_map[country_name.lower()].id
                    if city_name and city_key in city_map:
                        branch.city_id = city_map[city_key].id
                else:
                    # Set only country_id for branch
                    branch.country_id = country_map[country_name.lower()].id
        
        # Commit all changes
        db.commit()
        print("Migration completed successfully!")
        print(f"Created {len(country_map)} countries and {len(city_map)} cities")
        
    except Exception as e:
        db.rollback()
        print(f"Error during migration: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    populate_countries_and_cities()