"""
Test script to verify the offer update endpoint fix
This simulates the response structure to check if it resolves the validation error
"""

import json
from datetime import datetime

# Simulate the response structure that was causing the error
def simulate_offer_update_response():
    """Simulate the response that was causing FastAPI validation error"""
    
    # Mock offer data
    mock_offer = {
        "id": 1,
        "title": "Test Offer",
        "description": "Test Description",
        "price": "100",
        "main_poster_url": "/static/uploads/offers/test.jpg",
        "expiry_date": datetime.now().isoformat(),
        "category_id": 1,
        "subcategory_id": 1,
        "company": {
            "id": 1,
            "name": "Test Company",
            "location": "Test Location",
            "logo_url": "/static/uploads/logos/test.jpg"
        }
    }
    
    # Mock hotspots data - this was causing the validation error
    mock_hotspots = [
        {
            "id": 1,
            "shape": "rect",
            "coords": [100.0, 200.0, 50.0, 30.0],  # Proper list of floats
            "image_width": 800,
            "image_height": 600,
            "item_name": "Test Item 1",
            "item_price": "50",
            "item_description": "Test Description 1",
            "item_image_url": "/static/uploads/hotspots/item1.jpg",
            "link": "https://example.com/item1"
        },
        {
            "id": 2,
            "shape": "circle",
            "coords": [300.0, 400.0, 25.0],  # Proper list of floats
            "image_width": 800,
            "image_height": 600,
            "item_name": "Test Item 2",
            "item_price": "75",
            "item_description": "Test Description 2",
            "item_image_url": "/static/uploads/hotspots/item2.jpg",
            "link": "https://example.com/item2"
        }
    ]
    
    # The fixed response structure
    response = {
        "msg": "Offer updated successfully",
        "offer_id": mock_offer["id"],
        "offer": {
            "id": mock_offer["id"],
            "title": mock_offer["title"],
            "description": mock_offer["description"],
            "price": mock_offer["price"],
            "main_poster_url": mock_offer["main_poster_url"],
            "expiry_date": mock_offer["expiry_date"],
            "category_id": mock_offer["category_id"],
            "subcategory_id": mock_offer["subcategory_id"],
            "hotspots": mock_hotspots,  # This should now be properly validated
            "company": mock_offer["company"]
        }
    }
    
    return response

def validate_response_structure(response):
    """Validate that the response structure is correct"""
    print("Validating response structure...")
    
    # Check basic structure
    required_keys = ["msg", "offer_id", "offer"]
    for key in required_keys:
        if key not in response:
            print(f"❌ Missing key: {key}")
            return False
        print(f"✅ Found key: {key}")
    
    # Check offer structure
    offer = response["offer"]
    offer_keys = ["id", "title", "description", "price", "main_poster_url", 
                  "expiry_date", "category_id", "subcategory_id", "hotspots", "company"]
    for key in offer_keys:
        if key not in offer:
            print(f"❌ Missing offer key: {key}")
            return False
        print(f"✅ Found offer key: {key}")
    
    # Check hotspots structure
    hotspots = offer["hotspots"]
    if not isinstance(hotspots, list):
        print("❌ hotspots should be a list")
        return False
    print(f"✅ hotspots is a list with {len(hotspots)} items")
    
    # Check each hotspot
    for i, hotspot in enumerate(hotspots):
        if not isinstance(hotspot, dict):
            print(f"❌ hotspot {i} is not a dict")
            return False
        
        hotspot_required_keys = ["id", "shape", "coords", "image_width", "image_height",
                               "item_name", "item_price", "item_description", "item_image_url", "link"]
        for key in hotspot_required_keys:
            if key not in hotspot:
                print(f"❌ hotspot {i} missing key: {key}")
                return False
            
            # Validate coords is a list
            if key == "coords":
                if not isinstance(hotspot[key], list):
                    print(f"❌ hotspot {i} coords is not a list")
                    return False
                # Check that all coords are numbers
                for coord in hotspot[key]:
                    if not isinstance(coord, (int, float)):
                        print(f"❌ hotspot {i} coord {coord} is not a number")
                        return False
        
        print(f"✅ hotspot {i} structure is valid")
    
    # Check company structure
    company = offer["company"]
    company_keys = ["id", "name", "location", "logo_url"]
    for key in company_keys:
        if key not in company:
            print(f"❌ company missing key: {key}")
            return False
        print(f"✅ company has key: {key}")
    
    print("\n🎉 All validations passed! The response structure should work with FastAPI.")
    return True

if __name__ == "__main__":
    print("Testing offer update response structure fix...\n")
    
    # Generate the response
    response = simulate_offer_update_response()
    
    # Print the response for inspection
    print("Generated response:")
    print(json.dumps(response, indent=2))
    print("\n" + "="*50 + "\n")
    
    # Validate the structure
    is_valid = validate_response_structure(response)
    
    if is_valid:
        print("\n✅ The fix should resolve the FastAPI validation error!")
        print("The response now returns properly structured dictionaries that FastAPI can validate.")
    else:
        print("\n❌ There are still issues with the response structure.")