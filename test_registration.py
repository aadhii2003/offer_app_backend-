import requests
import json

# Test data without country and city names (only IDs)
test_data = {
    "company_name": "TechNova Solutions 3",
    "business_category": "IT Services", 
    "contact_number": "+919876543210",
    "contact_email": "admin3@technova.com",
    "trade_license": "TL-IND-987654",
    "password": "StrongPass@123",
    "country_id": 1,
    "city_id": 1
}

url = "http://localhost:8000/company/register"

try:
    response = requests.post(url, json=test_data)
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.json()}")
except Exception as e:
    print(f"Error: {e}")