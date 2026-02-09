#!/usr/bin/env python
"""
Script to seed the database with initial country and city data.
This should be run after the migration to add some common countries and cities.
"""

import os
import sys
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models import Base, Country, City

# Load database URL
from dotenv import load_dotenv
load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

def seed_locations():
    # Create database engine and session
    engine = create_engine(DATABASE_URL)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    
    try:
        # Sample countries and major cities
        countries_cities = {
            "United Arab Emirates": [
                "Dubai", "Abu Dhabi", "Sharjah", "Ajman", "Fujairah", "Ras Al Khaimah", "Umm Al Quwain"
            ],
            "India": [
                "Mumbai", "Delhi", "Bangalore", "Hyderabad", "Chennai", "Kolkata", 
                "Pune", "Ahmedabad", "Jaipur", "Lucknow"
            ],
            "United States": [
                "New York", "Los Angeles", "Chicago", "Houston", "Phoenix", 
                "Philadelphia", "San Antonio", "San Diego", "Dallas", "San Jose"
            ],
            "United Kingdom": [
                "London", "Manchester", "Birmingham", "Liverpool", "Leeds", 
                "Glasgow", "Edinburgh", "Bristol", "Cardiff", "Belfast"
            ],
            "Saudi Arabia": [
                "Riyadh", "Jeddah", "Mecca", "Medina", "Dammam", "Khobar", 
                "Dhahran", "Tabuk", "Jizan", "Najran"
            ],
            "Qatar": [
                "Doha", "Al Rayyan", "Al Wakrah", "Umm Salal", "Al Khor"
            ],
            "Kuwait": [
                "Kuwait City", "Hawalli", "Salmiya", "Farwaniya", "Jahra"
            ],
            "Oman": [
                "Muscat", "Salalah", "Sohar", "Barka", "Nizwa"
            ]
        }
        
        print("Seeding countries and cities...")
        
        for country_name, cities in countries_cities.items():
            # Check if country already exists
            country = db.query(Country).filter(Country.name == country_name).first()
            
            if not country:
                country = Country(name=country_name)
                db.add(country)
                db.flush()  # Get the ID
                print(f"Added country: {country_name}")
            else:
                print(f"Country already exists: {country_name}")
            
            # Add cities for this country
            for city_name in cities:
                city = db.query(City).filter(
                    City.name == city_name,
                    City.country_id == country.id
                ).first()
                
                if not city:
                    city = City(name=city_name, country_id=country.id)
                    db.add(city)
                    print(f"  Added city: {city_name}")
                else:
                    print(f"  City already exists: {city_name}")
        
        db.commit()
        print("Seeding completed successfully!")
        
    except Exception as e:
        db.rollback()
        print(f"Error during seeding: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    seed_locations()