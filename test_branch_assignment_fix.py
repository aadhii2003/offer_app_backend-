#!/usr/bin/env python3
"""
Test script to verify the branch assignment fix
Tests both single and multiple branch scenarios
"""

import requests
import json
from pathlib import Path

# Configuration
BASE_URL = "http://localhost:8000"
LOGIN_ENDPOINT = f"{BASE_URL}/auth/login"
CREATE_OFFER_ENDPOINT = f"{BASE_URL}/company/add-offer-with-hotspots"

# Test credentials (you'll need to adjust these)
TEST_COMPANY_EMAIL = "company@example.com"
TEST_COMPANY_PASSWORD = "password123"

def login():
    """Login and get auth token"""
    response = requests.post(LOGIN_ENDPOINT, data={
        "email": TEST_COMPANY_EMAIL,
        "password": TEST_COMPANY_PASSWORD
    })
    
    if response.status_code == 200:
        return response.json()["access_token"]
    else:
        print(f"Login failed: {response.text}")
        return None

def create_test_hotspots():
    """Create sample hotspots data"""
    return json.dumps([
        {
            "shape": "rect",
            "coords": [0.1, 0.1, 0.3, 0.3],
            "image_width": 800,
            "image_height": 600,
            "item_name": "Test Item",
            "item_price": "100",
            "item_description": "Test description"
        }
    ])

def test_single_branch(token, branch_id):
    """Test creating offer with single branch"""
    print(f"\n=== Testing Single Branch (ID: {branch_id}) ===")
    
    # Create a dummy image file
    dummy_image = Path("dummy_poster.jpg")
    dummy_image.write_bytes(b"fake image data")
    
    with open(dummy_image, "rb") as f:
        files = {
            "main_poster": ("poster.jpg", f, "image/jpeg")
        }
        
        data = {
            "title": "Single Branch Test Offer",
            "description": "Testing single branch assignment",
            "expiry_date": "2026-12-31T23:59:59Z",
            "category_id": 1,
            "branch_ids": str(branch_id),  # Single ID as string
            "hotspots": create_test_hotspots()
        }
        
        response = requests.post(
            CREATE_OFFER_ENDPOINT,
            headers={"Authorization": f"Bearer {token}"},
            data=data,
            files=files
        )
        
        print(f"Status: {response.status_code}")
        if response.status_code == 200:
            result = response.json()
            print(f"Response: {json.dumps(result, indent=2)}")
        else:
            print(f"Error: {response.text}")
    
    dummy_image.unlink()  # Clean up

def test_multiple_branches(token, branch_ids):
    """Test creating offer with multiple branches"""
    print(f"\n=== Testing Multiple Branches (IDs: {branch_ids}) ===")
    
    # Create a dummy image file
    dummy_image = Path("dummy_poster.jpg")
    dummy_image.write_bytes(b"fake image data")
    
    with open(dummy_image, "rb") as f:
        files = {
            "main_poster": ("poster.jpg", f, "image/jpeg")
        }
        
        data = {
            "title": "Multi Branch Test Offer",
            "description": "Testing multiple branch assignment",
            "expiry_date": "2026-12-31T23:59:59Z",
            "category_id": 1,
            "branch_ids": ",".join(map(str, branch_ids)),  # Comma-separated IDs
            "hotspots": create_test_hotspots()
        }
        
        response = requests.post(
            CREATE_OFFER_ENDPOINT,
            headers={"Authorization": f"Bearer {token}"},
            data=data,
            files=files
        )
        
        print(f"Status: {response.status_code}")
        if response.status_code == 200:
            result = response.json()
            print(f"Response: {json.dumps(result, indent=2)}")
        else:
            print(f"Error: {response.text}")
    
    dummy_image.unlink()  # Clean up

def test_company_wide(token):
    """Test creating company-wide offer (no branches)"""
    print(f"\n=== Testing Company-Wide Offer ===")
    
    # Create a dummy image file
    dummy_image = Path("dummy_poster.jpg")
    dummy_image.write_bytes(b"fake image data")
    
    with open(dummy_image, "rb") as f:
        files = {
            "main_poster": ("poster.jpg", f, "image/jpeg")
        }
        
        data = {
            "title": "Company Wide Test Offer",
            "description": "Testing company-wide offer",
            "expiry_date": "2026-12-31T23:59:59Z",
            "category_id": 1,
            "hotspots": create_test_hotspots()
            # No branch_ids field - should create company-wide offer
        }
        
        response = requests.post(
            CREATE_OFFER_ENDPOINT,
            headers={"Authorization": f"Bearer {token}"},
            data=data,
            files=files
        )
        
        print(f"Status: {response.status_code}")
        if response.status_code == 200:
            result = response.json()
            print(f"Response: {json.dumps(result, indent=2)}")
        else:
            print(f"Error: {response.text}")
    
    dummy_image.unlink()  # Clean up

def main():
    print("Testing Branch Assignment Fix")
    print("=" * 50)
    
    # Login
    token = login()
    if not token:
        print("Failed to login. Please check credentials.")
        return
    
    print("Login successful!")
    
    # Test different scenarios
    test_single_branch(token, 1)      # Single branch
    test_multiple_branches(token, [1, 3])  # Multiple branches
    test_company_wide(token)          # Company-wide
    
    print("\n" + "=" * 50)
    print("Test completed!")

if __name__ == "__main__":
    main()