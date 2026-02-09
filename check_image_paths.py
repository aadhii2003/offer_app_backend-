#!/usr/bin/env python3
"""
Script to check image paths in the database and verify they're accessible
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.database import get_db
from app import models
from sqlalchemy.orm import Session

def check_image_paths():
    db_gen = get_db()
    db: Session = next(db_gen)
    
    try:
        # Get some sample offers with images
        offers = db.query(models.Offer).filter(
            models.Offer.main_poster_url.isnot(None)
        ).limit(5).all()
        
        print("=== Sample Offer Image Paths ===")
        for offer in offers:
            print(f"Offer ID: {offer.id}")
            print(f"Title: {offer.title}")
            print(f"Main Poster URL: {offer.main_poster_url}")
            
            # Check if file exists
            if offer.main_poster_url:
                # Remove 'static/' prefix to check actual file path
                file_path = offer.main_poster_url
                if file_path.startswith('static/'):
                    file_path = file_path[7:]  # Remove 'static/'
                
                full_path = os.path.join(os.getcwd(), file_path)
                exists = os.path.exists(full_path)
                print(f"File Path: {full_path}")
                print(f"Exists: {exists}")
                
                # Test URL construction
                if offer.main_poster_url.startswith('static/'):
                    url = '/' + offer.main_poster_url  # Should be /static/uploads/offers/filename.jpg
                else:
                    url = '/static/' + offer.main_poster_url  # Fallback
                
                print(f"Suggested URL: {url}")
            print("-" * 50)
            
        # Check hotspot images
        print("\n=== Sample Hotspot Image Paths ===")
        hotspots = db.query(models.OfferHotspot).filter(
            models.OfferHotspot.item_image_url.isnot(None)
        ).limit(5).all()
        
        for hotspot in hotspots:
            print(f"Hotspot ID: {hotspot.id}")
            print(f"Item Name: {hotspot.item_name}")
            print(f"Item Image URL: {hotspot.item_image_url}")
            
            if hotspot.item_image_url:
                # Check if file exists
                file_path = hotspot.item_image_url
                if file_path.startswith('static/'):
                    file_path = file_path[7:]
                
                full_path = os.path.join(os.getcwd(), file_path)
                exists = os.path.exists(full_path)
                print(f"File Path: {full_path}")
                print(f"Exists: {exists}")
                
                # Test URL construction
                if hotspot.item_image_url.startswith('static/'):
                    url = '/' + hotspot.item_image_url
                else:
                    url = '/static/' + hotspot.item_image_url
                    
                print(f"Suggested URL: {url}")
            print("-" * 50)
            
    except Exception as e:
        print(f"Error: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    check_image_paths()