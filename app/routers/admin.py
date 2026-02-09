from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func
from .. import models, schemas, auth, dependencies
from ..database import get_db
from pydantic import BaseModel
from typing import Optional
from datetime import datetime, timedelta
import os
import uuid
from pathlib import Path

router = APIRouter(prefix="/admin", tags=["Admin"])

@router.post("/register-company")
def register_company(company: schemas.CompanyCreate, db: Session = Depends(get_db), admin=Depends(dependencies.require_admin)):
    # Debug logging
    print(f"DEBUG ADMIN: Received company data: {company.dict()}")
    
    # 1. Check if email exists in USERS table
    if db.query(models.User).filter(models.User.email == company.email).first():
        print(f"DEBUG ADMIN: Email already registered: {company.email}")
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # 2. Check if Company Name exists
    if db.query(models.Company).filter(models.Company.name == company.name).first():
        print(f"DEBUG ADMIN: Company name already taken: {company.name}")
        raise HTTPException(status_code=400, detail="Company Name already taken")

    hashed_pwd = auth.get_password_hash(company.password)
    
    # 3. Create USER Entry (Unified Login)
    new_user = models.User(
        email=company.email,
        hashed_password=hashed_pwd,
        role="company" # Set role to company
    )
    db.add(new_user)
    db.flush() # This generates the new_user.id
    
    # 4. Create COMPANY PROFILE Entry (Linked to User)
    new_company = models.Company(
        user_id=new_user.id, # Link to the user above
        name=company.name,
        email=company.email,
        country=company.country or "",  # Use empty string if None
        location=company.city or ""     # Use empty string if None
    )
    
    # Handle country_id and city_id if provided
    if hasattr(company, 'country_id') and company.country_id is not None:
        print(f"DEBUG ADMIN: Validating country_id: {company.country_id}")
        country_obj = db.query(models.Country).filter(models.Country.id == company.country_id).first()
        if not country_obj:
            print(f"DEBUG ADMIN: Invalid country ID: {company.country_id}")
            raise HTTPException(status_code=400, detail="Invalid country ID")
        new_company.country_id = company.country_id
    
    if hasattr(company, 'city_id') and company.city_id is not None:
        print(f"DEBUG ADMIN: Validating city_id: {company.city_id}")
        city_obj = db.query(models.City).filter(models.City.id == company.city_id).first()
        if not city_obj:
            print(f"DEBUG ADMIN: Invalid city ID: {company.city_id}")
            raise HTTPException(status_code=400, detail="Invalid city ID")
        # Verify that city belongs to the specified country
        if hasattr(company, 'country_id') and company.country_id is not None:
            if city_obj.country_id != company.country_id:
                print(f"DEBUG ADMIN: City {company.city_id} does not belong to country {company.country_id}")
                raise HTTPException(status_code=400, detail="City does not belong to the specified country")
        new_company.city_id = company.city_id

    db.add(new_company)
    
    db.commit()
    print(f"DEBUG ADMIN: Company registered successfully, ID: {new_company.id}")
    return {"msg": "Company registered successfully in User and Company tables"}

from typing import List

@router.get("/companies")
def get_all_companies(db: Session = Depends(get_db), admin=Depends(dependencies.require_admin)):
    # Fetch all companies
    companies = db.query(models.Company).all()
    
    # We need to combine data from Company table and User table
    result = []
    for comp in companies:
        # Access the linked user to get 'is_active' status
        is_active_status = comp.user.is_active if comp.user else False
        
        # Get active subscription
        sub = db.query(models.CompanySubscription).filter(
            models.CompanySubscription.company_id == comp.id
        ).order_by(models.CompanySubscription.expires_at.desc()).first()
        
        sub_info = None
        if sub:
            sub_info = {
                "plan_name": sub.plan.name if sub.plan else "Custom",
                "expires_at": sub.expires_at,
                "is_active": sub.expires_at > datetime.utcnow()
            }
        
        result.append({
            "id": comp.id,
            "name": comp.name,
            "email": comp.email,
            "country": comp.country,
            "location": comp.location,
            "is_active": is_active_status,
            "subscription": sub_info
        })
    return result

@router.get("/companies/{company_id}")
def get_company_details(
    company_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    company = db.query(models.Company).filter(models.Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    
    # Access the linked user to get additional info
    user = company.user
    if not user:
        raise HTTPException(status_code=404, detail="Linked User account not found")
    
    return {
        "id": company.id,
        "name": company.name,
        "email": company.email,
        "country": company.country,
        "location": company.location,
        "logo_url": company.logo_url,
        "description": company.description,
        "is_active": user.is_active
        # Note: User model doesn't have created_at field, so we omit it
    }


@router.put("/companies/{company_id}/logo")
def update_company_logo(
    company_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    # Verify company exists
    company = db.query(models.Company).filter(models.Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    
    # Validate file type
    allowed_extensions = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
    file_extension = Path(file.filename).suffix.lower()
    if file_extension not in allowed_extensions:
        raise HTTPException(status_code=400, detail="Invalid file type. Allowed: jpg, jpeg, png, gif, webp")
    
    # Validate file size (max 5MB)
    contents = file.file.read()
    if len(contents) > 5 * 1024 * 1024:  # 5MB in bytes
        raise HTTPException(status_code=400, detail="File too large. Maximum size: 5MB")
    file.file.seek(0)  # Reset file pointer
    
    # Create uploads directory if it doesn't exist
    uploads_dir = Path("uploads")
    uploads_dir.mkdir(exist_ok=True)
    
    # Generate unique filename
    unique_filename = f"company_logo_{company_id}_{uuid.uuid4().hex}{file_extension}"
    file_path = uploads_dir / unique_filename
    
    # Save the file
    with open(file_path, "wb") as buffer:
        buffer.write(contents)
    
    # Update company logo URL
    old_logo = company.logo_url
    company.logo_url = f"/uploads/{unique_filename}"
    db.commit()
    
    # Delete old logo file if it exists
    if old_logo and old_logo.startswith("/uploads/"):
        old_file_path = Path(".") / old_logo.lstrip("/")
        if old_file_path.exists():
            try:
                old_file_path.unlink()
            except OSError:
                pass  # Don't fail if old file can't be deleted
    
    return {
        "msg": "Company logo updated successfully",
        "logo_url": company.logo_url
    }

@router.get("/companies/{company_id}/offers")
def get_company_offers(
    company_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    # Verify company exists
    company = db.query(models.Company).filter(models.Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    
    # Get all offers for this company with main_posters and zones loaded
    offers = db.query(models.Offer).options(
        joinedload(models.Offer.main_posters),
        joinedload(models.Offer.zones)  # Load hotspots
    ).filter(models.Offer.company_id == company_id).all()
    
    return [
        {
            "id": offer.id,
            "title": offer.title,
            "description": offer.description,
            "price": offer.price,
            "start_date": offer.start_date.isoformat() if offer.start_date and hasattr(offer.start_date, 'isoformat') else offer.start_date,
            "expiry_date": offer.expiry_date.isoformat() if offer.expiry_date else None,
            "main_poster_url": offer.main_poster_url,
            "tags": offer.tags,
            "offer_link": offer.offer_link,
            # Include main posters data
            "main_posters": [
                {
                    "id": poster.id,
                    "poster_url": poster.poster_url,
                    "order_index": poster.order_index
                } for poster in offer.main_posters
            ],
            "category_id": offer.category_id,
            "subcategory_id": offer.subcategory_id,
            "created_at": offer.created_at.isoformat() if offer.created_at else None,
            "has_hotspots": len(offer.zones) > 0,
            "hotspot_count": len(offer.zones),
            # Include zone details for display purposes
            "zones": [
                {
                    "id": zone.id,
                    "shape": zone.shape,
                    "coords": zone.coords,
                    "item_name": zone.item_name,
                    "item_price": zone.item_price,
                    "item_image_url": zone.item_image_url,
                    "main_poster_id": zone.main_poster_id  # Which main poster this hotspot belongs to
                } for zone in offer.zones
            ]
        }
        for offer in offers
    ]


@router.get("/companies/{company_id}/branches")
def get_company_branches(
    company_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """
    Get all branches for a specific company.
    """
    # Verify company exists
    company = db.query(models.Company).filter(models.Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    
    # Get all branches for this company
    branches = db.query(models.Branch).filter(models.Branch.company_id == company_id).all()
    
    return [
        {
            "id": branch.id,
            "name": branch.name,
            "address": branch.address,
            "city": branch.city,
            "country": branch.country,
            "contact_person": branch.contact_person,
            "contact_email": branch.contact_email,
            "contact_phone": branch.contact_phone,
            "is_active": branch.is_active,
            "created_at": branch.created_at.isoformat() if branch.created_at else None
        }
        for branch in branches
    ]


@router.get("/branches/{branch_id}/offers")
def get_branch_offers(
    branch_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Get all offers for a specific branch"""
    offers = db.query(models.Offer).filter(models.Offer.branch_id == branch_id).all()
    return [
        {
            "id": offer.id,
            "title": offer.title,
            "description": offer.description,
            "price": offer.price,
            "expiry_date": offer.expiry_date.isoformat() if offer.expiry_date else None,
            "main_poster_url": offer.main_poster_url,
            "category_id": offer.category_id,
            "subcategory_id": offer.subcategory_id,
            "created_at": offer.created_at.isoformat() if offer.created_at else None,
            "has_hotspots": len(offer.zones) > 0,
            "hotspot_count": len(offer.zones)
        }
        for offer in offers
    ]


@router.get("/branches/{branch_id}")
def get_branch_details(
    branch_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Get details for a specific branch including company information"""
    branch = db.query(models.Branch).filter(models.Branch.id == branch_id).first()
    
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    
    return {
        "id": branch.id,
        "name": branch.name,
        "company_id": branch.company_id,
        "country": branch.country,
        "city": branch.city,
        "address": branch.address,
        "contact_person": branch.contact_person,
        "contact_phone": branch.contact_phone,
        "contact_email": branch.contact_email,
        "is_active": branch.is_active,
        "created_at": branch.created_at.isoformat() if branch.created_at else None
    }


@router.get("/branches/{branch_id}/reels")
def get_branch_reels(
    branch_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Get all reels for a specific branch"""
    reels = db.query(models.Reel).filter(models.Reel.branch_id == branch_id).all()
    return [
        {
            "id": reel.id,
            "title": reel.title,
            "description": reel.description,
            "video_url": reel.video_url,
            "thumbnail_url": reel.thumbnail_url,
            "created_at": reel.created_at.isoformat() if reel.created_at else None
        }
        for reel in reels
    ]


@router.get("/offers/{offer_id}")
def get_offer_details(
    offer_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Get detailed offer information including hotspots"""
    offer = db.query(models.Offer).options(
        joinedload(models.Offer.main_posters),
        joinedload(models.Offer.zones),
        joinedload(models.Offer.company)
    ).filter(models.Offer.id == offer_id).first()
    
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")
    
    # Convert hotspots to new format with main_poster_id
    hotspots_data = []
    for z in offer.zones:
        coords_list = []
        if z.coords:
            try:
                coords_list = [float(x) for x in z.coords.split(",")]
            except ValueError:
                coords_list = []

        # Standardize format: always include shape and coords for frontend
        hotspots_data.append({
            "id": z.id,
            "shape": z.shape or "rect",
            "coords": coords_list,
            "x": coords_list[0] if len(coords_list) >= 1 else 0,
            "y": coords_list[1] if len(coords_list) >= 2 else 0,
            "width": coords_list[2] if len(coords_list) >= 3 else 0,
            "height": coords_list[3] if len(coords_list) >= 4 else 0,
            "image_width": z.image_width,
            "image_height": z.image_height,
            "item_name": z.item_name,
            "item_price": z.item_price,
            "item_image_url": z.item_image_url,
            "item_description": z.item_description,
            "link": z.link,
            "main_poster_id": z.main_poster_id  # Add main poster association
        })
    
    # Convert main posters to response format
    main_posters_data = []
    for poster in offer.main_posters:
        main_posters_data.append({
            "id": poster.id,
            "poster_url": poster.poster_url,
            "order_index": poster.order_index
        })
    
    # Build response with all enhanced fields
    return {
        "id": offer.id,
        "title": offer.title,
        "description": offer.description,
        "price": offer.price,
        "start_date": offer.start_date.isoformat() if offer.start_date and hasattr(offer.start_date, 'isoformat') else offer.start_date,
        "expiry_date": offer.expiry_date.isoformat() if hasattr(offer.expiry_date, 'isoformat') else offer.expiry_date,
        "main_poster_url": offer.main_poster_url,
        "tags": offer.tags,
        "offer_link": offer.offer_link,
        "main_posters": main_posters_data,
        "category_id": offer.category_id,
        "subcategory_id": offer.subcategory_id,
        "created_at": offer.created_at.isoformat() if offer.created_at else None,
        "company": {
            "id": offer.company.id,
            "name": offer.company.name,
            "logo_url": offer.company.logo_url
        },
        # Hotspots: clickable areas on main poster that reveal item details
        "zones": hotspots_data,  # Using zones instead of hotspots for consistency
        "hotspots": hotspots_data,  # Keep hotspots for backward compatibility
        "images": [
            {"id": img.id, "url": img.image_url}
            for img in offer.images
        ]
    }


@router.delete("/offers/{offer_id}")
def delete_offer(
    offer_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Delete an offer and its associated zones, images, assignments and wishlists"""
    offer = db.query(models.Offer).filter(models.Offer.id == offer_id).first()
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")
    
    # Delete associated zones (hotspots)
    db.query(models.OfferHotspot).filter(models.OfferHotspot.offer_id == offer_id).delete()
    
    # Delete associated images
    db.query(models.OfferImage).filter(models.OfferImage.offer_id == offer_id).delete()
    
    # Delete branch assignments
    db.query(models.OfferBranchAssignment).filter(models.OfferBranchAssignment.offer_id == offer_id).delete()
    
    # Delete wishlist entries
    db.query(models.Wishlist).filter(models.Wishlist.offer_id == offer_id).delete()
    
    # Delete the offer itself
    db.delete(offer)
    db.commit()
    
    return {"message": "Offer deleted successfully"}


@router.get("/offers/{offer_id}/hotspot-at")
def get_hotspot_at_coordinates_admin(
    offer_id: int,
    x: float,
    y: float,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """
    Check if there's a hotspot at the given coordinates (x, y) on the offer image.
    Returns the hotspot details if found.
    Coordinates should be relative to image dimensions (e.g., 0-100 for percentage).
    """
    
    # Verify offer exists
    offer = db.query(models.Offer).filter(models.Offer.id == offer_id).first()
    
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")
    
    # Get all hotspots for this offer
    all_hotspots = db.query(models.OfferHotspot).filter(models.OfferHotspot.offer_id == offer_id).all()
    
    # Find hotspot at coordinates
    found_hotspot = None
    for hotspot in all_hotspots:
        coords = [float(c) for c in hotspot.coords.split(",")] if hotspot.coords else []
        
        if hotspot.shape == "rect" and len(coords) >= 4:
            x_coord, y_coord, width, height = coords[0], coords[1], coords[2], coords[3]
            
            # Check if coordinates fall within this hotspot (with tolerance)
            tolerance = 0.1  # Increased tolerance for better detection
            if (x_coord - tolerance <= x <= x_coord + width + tolerance and 
                y_coord - tolerance <= y <= y_coord + height + tolerance):
                found_hotspot = hotspot
                break
            
        elif hotspot.shape == "circle" and len(coords) >= 3:
            center_x, center_y, radius = coords[0], coords[1], coords[2]
            
            # Calculate distance from center
            distance = ((x - center_x) ** 2 + (y - center_y) ** 2) ** 0.5
            
            # Check if point is within circle
            if distance <= radius + 0.1:  # Increased tolerance
                found_hotspot = hotspot
                break
                
        elif hotspot.shape == "poly" and len(coords) >= 4 and len(coords) % 2 == 0:
            # Simple point-in-polygon check (ray casting algorithm)
            inside = False
            n = len(coords)
            p1x, p1y = coords[0], coords[1]
            for i in range(n + 1):
                p2x, p2y = coords[(i % n)], coords[((i + 1) % n)]
                if y > min(p1y, p2y):
                    if y <= max(p1y, p2y):
                        if x <= max(p1x, p2x):
                            if p1y != p2y:
                                xinters = (y - p1y) * (p2x - p1x) / (p2y - p1y) + p1x
                            if p1x == p2x or x <= xinters:
                                inside = not inside
                p1x, p1y = p2x, p2y
            
            if inside:
                found_hotspot = hotspot
                break
    
    if not found_hotspot:
        raise HTTPException(
            status_code=404,
            detail="No hotspot found at these coordinates"
        )
    
    # Convert coords back to list
    coords_list = [float(x) for x in found_hotspot.coords.split(",")] if found_hotspot.coords else []
    
    # Return hotspot details
    return {
        "hotspot_id": found_hotspot.id,
        "shape": found_hotspot.shape,
        "coords": coords_list,
        "image_width": found_hotspot.image_width,
        "image_height": found_hotspot.image_height,
        "item_name": found_hotspot.item_name,
        "item_price": found_hotspot.item_price,
        "item_description": found_hotspot.item_description,
        "item_image_url": found_hotspot.item_image_url,
        "link": found_hotspot.link,
        "offer_title": offer.title,
        "main_poster_url": offer.main_poster_url
    }


@router.get("/companies/{company_id}/reels")
def get_company_reels(
    company_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    # Verify company exists
    company = db.query(models.Company).filter(models.Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    
    # Get all reels for this company
    reels = db.query(models.Reel).filter(models.Reel.company_id == company_id).all()
    
    return [
        {
            "id": reel.id,
            "title": reel.title,
            "video_url": reel.video_url,
            "thumbnail_url": reel.thumbnail_url,
            "created_at": reel.created_at.isoformat() if reel.created_at else None
        }
        for reel in reels
    ]

@router.delete("/offers/{offer_id}")
def delete_offer(
    offer_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    # Find the offer
    offer = db.query(models.Offer).filter(models.Offer.id == offer_id).first()
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")
    
    # Delete the offer (cascade will delete related images and hotspots)
    db.delete(offer)
    db.commit()
    
    return {"msg": "Offer deleted successfully"}


class HotspotUpdate(BaseModel):
    item_name: Optional[str] = None
    item_price: Optional[str] = None
    item_description: Optional[str] = None
    item_image_url: Optional[str] = None
    x: Optional[float] = None
    y: Optional[float] = None
    width: Optional[float] = None
    height: Optional[float] = None


@router.delete("/hotspots/{hotspot_id}")
def delete_hotspot(
    hotspot_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Delete a specific hotspot"""
    hotspot = db.query(models.OfferHotspot).filter(models.OfferHotspot.id == hotspot_id).first()
    
    if not hotspot:
        raise HTTPException(status_code=404, detail="Hotspot not found")
    
    db.delete(hotspot)
    db.commit()
    
    return {"msg": "Hotspot deleted successfully"}


@router.put("/hotspots/{hotspot_id}")
def update_hotspot(
    hotspot_id: int,
    hotspot_data: HotspotUpdate,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Update a specific hotspot"""
    hotspot = db.query(models.OfferHotspot).filter(models.OfferHotspot.id == hotspot_id).first()
    
    if not hotspot:
        raise HTTPException(status_code=404, detail="Hotspot not found")
    
    # Update fields
    for field, value in hotspot_data.dict(exclude_unset=True).items():
        setattr(hotspot, field, value)
    
    db.commit()
    db.refresh(hotspot)
    
    # Convert hotspot to dict to avoid serialization issues
    hotspot_dict = {
        "id": hotspot.id,
        "offer_id": hotspot.offer_id,
        "shape": hotspot.shape,
        "coords": [float(c) for c in hotspot.coords.split(",")] if hotspot.coords else [],
        "image_width": hotspot.image_width,
        "image_height": hotspot.image_height,
        "item_name": hotspot.item_name,
        "item_price": hotspot.item_price,
        "item_description": hotspot.item_description,
        "item_image_url": hotspot.item_image_url,
        "link": hotspot.link
    }
    
    return {"msg": "Hotspot updated successfully", "hotspot": hotspot_dict}


@router.post("/offers/{offer_id}/hotspots")
def create_hotspot(
    offer_id: int,
    hotspot_data: HotspotUpdate,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Create a new hotspot for an offer"""
    # Verify offer exists
    offer = db.query(models.Offer).filter(models.Offer.id == offer_id).first()
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")
    
    # Create new hotspot
    hotspot = models.OfferHotspot(
        offer_id=offer_id,
        item_name=hotspot_data.item_name,
        item_price=hotspot_data.item_price,
        item_description=hotspot_data.item_description,
        item_image_url=hotspot_data.item_image_url,
        x=hotspot_data.x or 0,
        y=hotspot_data.y or 0,
        width=hotspot_data.width or 10,
        height=hotspot_data.height or 10
    )
    
    db.add(hotspot)
    db.commit()
    db.refresh(hotspot)
    
    # Convert hotspot to dict to avoid serialization issues
    hotspot_dict = {
        "id": hotspot.id,
        "offer_id": hotspot.offer_id,
        "shape": hotspot.shape,
        "coords": [float(c) for c in hotspot.coords.split(",")] if hotspot.coords else [],
        "image_width": hotspot.image_width,
        "image_height": hotspot.image_height,
        "item_name": hotspot.item_name,
        "item_price": hotspot.item_price,
        "item_description": hotspot.item_description,
        "item_image_url": hotspot.item_image_url,
        "link": hotspot.link
    }
    
    return {"msg": "Hotspot created successfully", "hotspot": hotspot_dict}

@router.delete("/reels/{reel_id}")
def delete_reel(
    reel_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    # Find the reel
    reel = db.query(models.Reel).filter(models.Reel.id == reel_id).first()
    if not reel:
        raise HTTPException(status_code=404, detail="Reel not found")
    
    # Delete the reel
    db.delete(reel)
    db.commit()
    
    return {"msg": "Reel deleted successfully"}

# 2. ENABLE / DISABLE COMPANY ACCESS
from ..schemas import CompanyStatusUpdate   # add this import

@router.put("/companies/{company_id}/status")
def change_company_status(
    company_id: int,
    payload: CompanyStatusUpdate,           # ← now comes from JSON body
    db: Session = Depends(get_db),
    admin=Depends(dependencies.require_admin)
):
    company = db.query(models.Company).filter(models.Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    
    user = company.user
    if not user:
        raise HTTPException(status_code=404, detail="Linked User account not found")
        
    user.is_active = payload.is_active      # ← use payload.is_active
    db.commit()
    
    status_msg = "activated" if payload.is_active else "disabled"
    return {"msg": f"Company '{company.name}' has been {status_msg}."}


# --- Category Management (Admin) ---
from sqlalchemy.orm import joinedload

@router.get('/categories')
def list_categories(db: Session = Depends(get_db), admin=Depends(dependencies.require_admin)):
    cats = db.query(models.Category)\
             .options(joinedload(models.Category.subcategories))\
             .all()
    
    # Convert to plain dicts (safe & reliable)
    result = []
    for cat in cats:
        result.append({
            "id": cat.id,
            "name": cat.name,
            "image_url": cat.image_url,
            "subcategories": [
                {"id": sub.id, "name": sub.name, "image_url": sub.image_url}
                for sub in cat.subcategories
            ]
        })
    return result


@router.post('/categories')
def create_category(cat: schemas.CategoryCreate, db: Session = Depends(get_db), admin=Depends(dependencies.require_admin)):
    if db.query(models.Category).filter(models.Category.name == cat.name).first():
        raise HTTPException(status_code=400, detail='Category already exists')
    new = models.Category(name=cat.name, image_url=cat.image_url)
    db.add(new)
    db.commit()
    db.refresh(new)
    return {'msg': 'Category created', 'id': new.id}


@router.post('/categories/{category_id}/subcategories')
def create_subcategory(category_id: int, sub: schemas.SubCategoryCreate, db: Session = Depends(get_db), admin=Depends(dependencies.require_admin)):
    # ensure category exists
    category = db.query(models.Category).filter(models.Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail='Category not found')
    # duplicate name check within same category
    if db.query(models.SubCategory).filter(models.SubCategory.name == sub.name, models.SubCategory.category_id == category_id).first():
        raise HTTPException(status_code=400, detail='Subcategory already exists')
    new = models.SubCategory(name=sub.name, category_id=category_id, image_url=sub.image_url)
    db.add(new)
    db.commit()
    db.refresh(new)
    return {'msg': 'Subcategory created', 'id': new.id}


@router.delete('/categories/{category_id}')
def delete_category(
    category_id: int, 
    db: Session = Depends(get_db), 
    admin=Depends(dependencies.require_admin)
):
    """Delete a category and all its subcategories"""
    category = db.query(models.Category).filter(models.Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail='Category not found')
    
    # Check if category has offers (prevent deletion if in use)
    offer_count = db.query(models.Offer).filter(models.Offer.category_id == category_id).count()
    if offer_count > 0:
        raise HTTPException(status_code=400, detail=f'Cannot delete category with {offer_count} associated offers')
    
    # Delete associated image file if exists
    if category.image_url:
        # Normalize the path to handle both formats
        normalized_path = category.image_url.lstrip("/")
        if normalized_path.startswith("static/uploads/categories/"):
            old_file_path = Path(".") / normalized_path
            if old_file_path.exists():
                try:
                    old_file_path.unlink()
                except OSError:
                    pass
    
    # Delete category (will cascade delete subcategories due to foreign key)
    db.delete(category)
    db.commit()
    
    return {'msg': 'Category deleted successfully'}


@router.delete('/subcategories/{subcategory_id}')
def delete_subcategory(
    subcategory_id: int, 
    db: Session = Depends(get_db), 
    admin=Depends(dependencies.require_admin)
):
    """Delete a subcategory"""
    subcategory = db.query(models.SubCategory).filter(models.SubCategory.id == subcategory_id).first()
    if not subcategory:
        raise HTTPException(status_code=404, detail='Subcategory not found')
    
    # Check if subcategory has offers (prevent deletion if in use)
    offer_count = db.query(models.Offer).filter(models.Offer.subcategory_id == subcategory_id).count()
    if offer_count > 0:
        raise HTTPException(status_code=400, detail=f'Cannot delete subcategory with {offer_count} associated offers')
    
    # Delete associated image file if exists
    if subcategory.image_url:
        # Normalize the path to handle both formats
        normalized_path = subcategory.image_url.lstrip("/")
        if normalized_path.startswith("static/uploads/subcategories/"):
            old_file_path = Path(".") / normalized_path
            if old_file_path.exists():
                try:
                    old_file_path.unlink()
                except OSError:
                    pass
    
    # Delete subcategory
    db.delete(subcategory)
    db.commit()
    
    return {'msg': 'Subcategory deleted successfully'}


@router.put('/categories/{category_id}')
def update_category(
    category_id: int, 
    cat: schemas.CategoryUpdate, 
    db: Session = Depends(get_db), 
    admin=Depends(dependencies.require_admin)
):
    """Update category name and/or image_url"""
    category = db.query(models.Category).filter(models.Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail='Category not found')
    
    # Check if name is being updated and if it conflicts with another category
    if cat.name is not None and cat.name != category.name:
        existing = db.query(models.Category).filter(
            models.Category.name == cat.name,
            models.Category.id != category_id
        ).first()
        if existing:
            raise HTTPException(status_code=400, detail='Category name already exists')
        category.name = cat.name
    
    # Update image_url if provided
    if cat.image_url is not None:
        category.image_url = cat.image_url
    
    db.commit()
    db.refresh(category)
    
    return {
        'msg': 'Category updated successfully',
        'id': category.id,
        'name': category.name,
        'image_url': category.image_url
    }


@router.put('/subcategories/{subcategory_id}')
def update_subcategory(
    subcategory_id: int,
    sub: schemas.SubCategoryUpdate,
    db: Session = Depends(get_db),
    admin=Depends(dependencies.require_admin)
):
    """Update subcategory name and/or image_url"""
    subcategory = db.query(models.SubCategory).filter(models.SubCategory.id == subcategory_id).first()
    if not subcategory:
        raise HTTPException(status_code=404, detail='Subcategory not found')
    
    # Check if name is being updated and if it conflicts within the same category
    if sub.name is not None and sub.name != subcategory.name:
        existing = db.query(models.SubCategory).filter(
            models.SubCategory.name == sub.name,
            models.SubCategory.category_id == subcategory.category_id,
            models.SubCategory.id != subcategory_id
        ).first()
        if existing:
            raise HTTPException(status_code=400, detail='Subcategory name already exists in this category')
        subcategory.name = sub.name
    
    # Update image_url if provided
    if sub.image_url is not None:
        subcategory.image_url = sub.image_url
    
    db.commit()
    db.refresh(subcategory)
    
    return {
        'msg': 'Subcategory updated successfully',
        'id': subcategory.id,
        'name': subcategory.name,
        'image_url': subcategory.image_url,
        'category_id': subcategory.category_id
    }


# ─────────────────────────────────────────────────────────────
# Category Image Management
# ─────────────────────────────────────────────────────────────

@router.post("/subcategories/{subcategory_id}/image")
def upload_subcategory_image(
    subcategory_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Upload image for a subcategory"""
    # Verify subcategory exists
    subcategory = db.query(models.SubCategory).filter(models.SubCategory.id == subcategory_id).first()
    if not subcategory:
        raise HTTPException(status_code=404, detail="Subcategory not found")
    
    # Upload the image
    image_url = upload_image_file(file, "subcategories")
    
    # Update subcategory with image URL
    old_image = subcategory.image_url
    subcategory.image_url = image_url
    db.commit()
    
    # Delete old image file if it exists
    if old_image and old_image.startswith("static/uploads/subcategories/"):
        old_file_path = Path(".") / old_image.lstrip("/")
        if old_file_path.exists():
            try:
                old_file_path.unlink()
            except OSError:
                pass
    
    return {
        "msg": "Subcategory image uploaded successfully",
        "image_url": image_url
    }


def upload_image_file(file: UploadFile, folder: str) -> str:
    """Helper function to upload image files"""
    # Validate file type
    allowed_extensions = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
    file_extension = Path(file.filename).suffix.lower()
    if file_extension not in allowed_extensions:
        raise HTTPException(status_code=400, detail="Invalid file type. Allowed: jpg, jpeg, png, gif, webp")
    
    # Validate file size (max 5MB)
    contents = file.file.read()
    if len(contents) > 5 * 1024 * 1024:  # 5MB in bytes
        raise HTTPException(status_code=400, detail="File too large. Maximum size: 5MB")
    file.file.seek(0)  # Reset file pointer
    
    # Create uploads directory if it doesn't exist
    uploads_dir = Path("static/uploads") / folder
    uploads_dir.mkdir(parents=True, exist_ok=True)
    
    # Generate unique filename
    unique_filename = f"{uuid.uuid4().hex}{file_extension}"
    file_path = uploads_dir / unique_filename
    
    # Save the file
    with open(file_path, "wb") as buffer:
        buffer.write(contents)
    
    return f"/static/uploads/{folder}/{unique_filename}"


@router.post("/categories/{category_id}/image")
def upload_category_image(
    category_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Upload image for a category"""
    # Verify category exists
    category = db.query(models.Category).filter(models.Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    
    # Upload the image
    image_url = upload_image_file(file, "categories")
    
    # Update category with image URL
    old_image = category.image_url
    category.image_url = image_url
    db.commit()
    
    # Delete old image file if it exists
    if old_image:
        # Normalize the path to handle both formats
        normalized_path = old_image.lstrip("/")
        if normalized_path.startswith("static/uploads/categories/"):
            old_file_path = Path(".") / normalized_path
            if old_file_path.exists():
                try:
                    old_file_path.unlink()
                except OSError:
                    pass  # Don't fail if old file can't be deleted
    
    return {
        "msg": "Category image uploaded successfully",
        "image_url": image_url
    }


@router.put("/categories/{category_id}/image")
def update_category_image(
    category_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Update image for a category (alias for upload)"""
    return upload_category_image(category_id, file, db, admin)


@router.delete("/categories/{category_id}/image")
def delete_category_image(
    category_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Delete image for a category"""
    # Verify category exists
    category = db.query(models.Category).filter(models.Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    
    # Delete old image file if it exists
    if category.image_url and category.image_url.startswith("static/uploads/categories/"):
        old_file_path = Path(".") / category.image_url
        if old_file_path.exists():
            try:
                old_file_path.unlink()
            except OSError:
                pass  # Don't fail if old file can't be deleted
    
    # Clear the image URL
    category.image_url = None
    db.commit()
    
    return {"msg": "Category image deleted successfully"}


# ─────────────────────────────────────────────────────────────
# SubCategory Image Management
# ─────────────────────────────────────────────────────────────

@router.post("/subcategories/{subcategory_id}/image")
def upload_subcategory_image(
    subcategory_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Upload image for a subcategory"""
    # Verify subcategory exists
    subcategory = db.query(models.SubCategory).filter(models.SubCategory.id == subcategory_id).first()
    if not subcategory:
        raise HTTPException(status_code=404, detail="Subcategory not found")
    
    # Upload the image
    image_url = upload_image_file(file, "subcategories")
    
    # Update subcategory with image URL
    old_image = subcategory.image_url
    subcategory.image_url = image_url
    db.commit()
    
    # Delete old image file if it exists
    if old_image:
        # Normalize the path to handle both formats
        normalized_path = old_image.lstrip("/")
        if normalized_path.startswith("static/uploads/subcategories/"):
            old_file_path = Path(".") / normalized_path
            if old_file_path.exists():
                try:
                    old_file_path.unlink()
                except OSError:
                    pass  # Don't fail if old file can't be deleted
    
    return {
        "msg": "Subcategory image uploaded successfully",
        "image_url": image_url
    }


@router.put("/subcategories/{subcategory_id}/image")
def update_subcategory_image(
    subcategory_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Update image for a subcategory (alias for upload)"""
    return upload_subcategory_image(subcategory_id, file, db, admin)


@router.delete("/subcategories/{subcategory_id}/image")
def delete_subcategory_image(
    subcategory_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Delete image for a subcategory"""
    # Verify subcategory exists
    subcategory = db.query(models.SubCategory).filter(models.SubCategory.id == subcategory_id).first()
    if not subcategory:
        raise HTTPException(status_code=404, detail="Subcategory not found")
    
    # Delete old image file if it exists
    if subcategory.image_url and subcategory.image_url.startswith("static/uploads/subcategories/"):
        old_file_path = Path(".") / subcategory.image_url
        if old_file_path.exists():
            try:
                old_file_path.unlink()
            except OSError:
                pass  # Don't fail if old file can't be deleted
    
    # Clear the image URL
    subcategory.image_url = None
    db.commit()
    
    return {"msg": "Subcategory image deleted successfully"}


from datetime import datetime, timedelta

@router.post("/plans")
def create_plan(
    plan: schemas.SubscriptionPlanCreate,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    # Check if plan name already exists
    exists = db.query(models.SubscriptionPlan).filter(models.SubscriptionPlan.name == plan.name).first()
    if exists:
        raise HTTPException(status_code=400, detail="Plan with this name already exists")

    new_plan = models.SubscriptionPlan(
        name=plan.name,
        price=plan.price,
        validity_days=plan.validity_days,
        max_offers=plan.max_offers,
        max_reels=plan.max_reels,
        max_branches=getattr(plan, 'max_branches', 1),  # Default to 1 if not provided
        is_active=True
    )
    db.add(new_plan)
    db.commit()
    db.refresh(new_plan)
    return {"msg": "Subscription plan created successfully", "plan": new_plan}


@router.put("/plans/{plan_id}")
def update_plan(
    plan_id: int,
    plan_data: schemas.SubscriptionPlanCreate,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Update an existing subscription plan"""
    # Check if plan exists
    existing_plan = db.query(models.SubscriptionPlan).filter(models.SubscriptionPlan.id == plan_id).first()
    if not existing_plan:
        raise HTTPException(status_code=404, detail="Subscription plan not found")
    
    # Check if another plan with the same name exists (excluding current plan)
    name_conflict = db.query(models.SubscriptionPlan).filter(
        models.SubscriptionPlan.name == plan_data.name,
        models.SubscriptionPlan.id != plan_id
    ).first()
    if name_conflict:
        raise HTTPException(status_code=400, detail="Another plan with this name already exists")
    
    # Update plan fields
    existing_plan.name = plan_data.name
    existing_plan.price = plan_data.price
    existing_plan.validity_days = plan_data.validity_days
    existing_plan.max_offers = plan_data.max_offers
    existing_plan.max_reels = plan_data.max_reels
    existing_plan.max_branches = getattr(plan_data, 'max_branches', 1)  # Default to 1 if not provided
    
    db.commit()
    db.refresh(existing_plan)
    
    return {"msg": "Subscription plan updated successfully", "plan": existing_plan}


@router.get("/plans")
def list_plans(
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """
    List all subscription plans with detailed information.
    
    Parameters:
    - include_inactive: Whether to include inactive plans (default: False)
    """
    query = db.query(models.SubscriptionPlan)
    
    # Filter by active status if not including inactive
    if not include_inactive:
        query = query.filter(models.SubscriptionPlan.is_active == True)
    
    # Order by name and then by price (free plans first)
    # Using case statement to handle NULL values since MariaDB doesn't support NULLS FIRST
    from sqlalchemy import case
    query = query.order_by(
        models.SubscriptionPlan.name,
        case((models.SubscriptionPlan.price.is_(None), 0), else_=1),
        models.SubscriptionPlan.price
    )
    
    plans = query.all()
    
    # Format response with additional statistics
    result = []
    for plan in plans:
        # Count how many companies are using this plan (active subscriptions)
        active_subscriptions = db.query(models.CompanySubscription)\
            .filter(
                models.CompanySubscription.plan_id == plan.id,
                models.CompanySubscription.expires_at > datetime.utcnow()
            ).count()
        
        result.append({
            "id": plan.id,
            "name": plan.name,
            "price": plan.price,
            "validity_days": plan.validity_days,
            "max_offers": plan.max_offers,
            "max_reels": plan.max_reels,
            "max_branches": plan.max_branches,
            "is_active": plan.is_active,
            "statistics": {
                "active_subscriptions": active_subscriptions
            }
        })
    
    # Group plans by name for better organization
    grouped_plans = {}
    for plan in result:
        if plan["name"] not in grouped_plans:
            grouped_plans[plan["name"]] = []
        grouped_plans[plan["name"]].append(plan)
    
    # Sort plans within each group by price
    for name in grouped_plans:
        grouped_plans[name].sort(key=lambda x: x["price"] or "")  # Free plans first
    
    return {
        "plans": result,
        "grouped_plans": grouped_plans,
        "total": len(result)
    }





# ─────────────────────────────────────────────────────────────
# Enable/Disable Subscription Plan
# ─────────────────────────────────────────────────────────────
@router.put("/plans/{plan_id}/status")
def update_plan_status(
    plan_id: int,
    status_data: schemas.SubscriptionPlanStatusUpdate,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    # Find the plan
    existing_plan = db.query(models.SubscriptionPlan).filter(models.SubscriptionPlan.id == plan_id).first()
    if not existing_plan:
        raise HTTPException(status_code=404, detail="Subscription plan not found")
    
    # Update status
    existing_plan.is_active = status_data.is_active
    
    db.commit()
    db.refresh(existing_plan)
    
    status_msg = "enabled" if status_data.is_active else "disabled"
    return {"msg": f"Subscription plan '{existing_plan.name}' has been {status_msg}.", "plan": existing_plan}


# ─────────────────────────────────────────────────────────────
# 2. ASSIGN Subscription to Company (Admin only)
# ─────────────────────────────────────────────────────────────
from datetime import datetime, timedelta

@router.post("/assign-subscription")
def assign_subscription(
    data: schemas.AssignSubscription,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_admin)  # ← this is a dict from JWT
):
    # Extract email from JWT payload (it may be "sub" OR "email")
    admin_email = current_user.get("sub") or current_user.get("email")
    if not admin_email:
        raise HTTPException(status_code=403, detail="Invalid token: missing user info")

    # Get the real admin User object from DB
    admin_user = db.query(models.User).filter(
        models.User.email == admin_email,
        models.User.role == "admin"
    ).first()

    if not admin_user:
        raise HTTPException(status_code=403, detail="Admin user not found in database")

    # Validate company
    company = db.query(models.Company).filter(models.Company.id == data.company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    # Validate plan (only active plans)
    plan = db.query(models.SubscriptionPlan).filter(
        models.SubscriptionPlan.id == data.plan_id,
        models.SubscriptionPlan.is_active == True
    ).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Subscription plan not found or is inactive")

    # Calculate validity
    validity_days = data.validity_days or plan.validity_days
    if validity_days <= 0:
        raise HTTPException(status_code=400, detail="Validity days must be positive")

    starts_at = datetime.utcnow()
    expires_at = starts_at + timedelta(days=validity_days)

    # Create subscription
    subscription = models.CompanySubscription(
        company_id=data.company_id,
        plan_id=data.plan_id,
        assigned_by=admin_user.id,           # ← now 100% safe
        starts_at=starts_at,
        expires_at=expires_at
    )
    db.add(subscription)
    db.commit()
    db.refresh(subscription)

    return {
        "msg": f"Plan '{plan.name}' assigned to '{company.name}' for {validity_days} days",
        "subscription_id": subscription.id,
        "expires_at": expires_at.isoformat(),
        "assigned_by": admin_user.email
    }


# ─────────────────────────────────────────────────────────────
# SUBSCRIPTION MANAGEMENT
# ─────────────────────────────────────────────────────────────

@router.get("/subscriptions")
def list_subscriptions(
    skip: int = 0,
    limit: int = 50,
    company_id: Optional[int] = None,
    plan_id: Optional[int] = None,
    active_only: bool = False,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """
    List all company subscriptions with pagination and filtering options.
    
    Parameters:
    - skip: Number of records to skip (for pagination)
    - limit: Maximum number of records to return (default: 50)
    - company_id: Filter by specific company
    - plan_id: Filter by specific plan
    - active_only: Show only active subscriptions
    """
    query = db.query(models.CompanySubscription)
    
    # Apply filters
    if company_id:
        query = query.filter(models.CompanySubscription.company_id == company_id)
    
    if plan_id:
        query = query.filter(models.CompanySubscription.plan_id == plan_id)
    
    if active_only:
        query = query.filter(models.CompanySubscription.expires_at > datetime.utcnow())
    
    # Order by most recent first
    query = query.order_by(models.CompanySubscription.assigned_at.desc())
    
    # Apply pagination
    total = query.count()
    subscriptions = query.offset(skip).limit(limit).all()
    
    # Format response
    result = []
    for sub in subscriptions:
        result.append({
            "id": sub.id,
            "company": {
                "id": sub.company.id,
                "name": sub.company.name,
                "email": sub.company.email
            },
            "plan": {
                "id": sub.plan.id,
                "name": sub.plan.name,
                "price": sub.plan.price,
                "max_offers": sub.plan.max_offers,
                "max_reels": sub.plan.max_reels
            },
            "subscription": {
                "starts_at": sub.starts_at,
                "expires_at": sub.expires_at,
                "assigned_at": sub.assigned_at
            },
            "assigned_by": {
                "id": sub.assigned_by_user.id if sub.assigned_by_user else None,
                "email": sub.assigned_by_user.email if sub.assigned_by_user else None
            },
            "is_active": sub.expires_at > datetime.utcnow()
        })
    
    return {
        "subscriptions": result,
        "total": total,
        "skip": skip,
        "limit": limit
    }


@router.get("/companies/{company_id}/subscription-history")
def get_company_subscription_history(
    company_id: int,
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """
    Get complete subscription history for a company.
    
    Parameters:
    - company_id: ID of the company
    - skip: Number of records to skip (for pagination)
    - limit: Maximum number of records to return (default: 20)
    """
    # Verify company exists
    company = db.query(models.Company).filter(models.Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    
    # Get subscription history ordered by assignment date (newest first)
    query = db.query(models.CompanySubscription)\
        .filter(models.CompanySubscription.company_id == company_id)\
        .order_by(models.CompanySubscription.assigned_at.desc())
    
    total = query.count()
    subscriptions = query.offset(skip).limit(limit).all()
    
    # Format response
    result = []
    for sub in subscriptions:
        result.append({
            "id": sub.id,
            "plan": {
                "id": sub.plan.id,
                "name": sub.plan.name,
                "price": sub.plan.price,
                "max_offers": sub.plan.max_offers,
                "max_reels": sub.plan.max_reels,
                "validity_days": sub.plan.validity_days
            },
            "subscription": {
                "starts_at": sub.starts_at,
                "expires_at": sub.expires_at,
                "assigned_at": sub.assigned_at
            },
            "assigned_by": {
                "id": sub.assigned_by_user.id if sub.assigned_by_user else None,
                "email": sub.assigned_by_user.email if sub.assigned_by_user else None
            },
            "is_active": sub.expires_at > datetime.utcnow(),
            "days_remaining": max(0, (sub.expires_at - datetime.utcnow()).days) if sub.expires_at > datetime.utcnow() else 0
        })
    
    return {
        "company": {
            "id": company.id,
            "name": company.name,
            "email": company.email
        },
        "history": result,
        "total": total,
        "skip": skip,
        "limit": limit
    }

@router.get("/offers/{offer_id}/hotspots")
def get_all_hotspots_for_offer_admin(
    offer_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """
    Get all hotspots for a specific offer (Admin panel).
    Returns list of hotspots with their coordinates and item details.
    """
    
    # Verify offer exists
    offer = db.query(models.Offer).filter(models.Offer.id == offer_id).first()
    
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")
    
    # Get all hotspots for this offer
    hotspots = db.query(models.OfferHotspot)\
        .filter(models.OfferHotspot.offer_id == offer_id)\
        .order_by(models.OfferHotspot.id)\
        .all()
    
    # Convert coords string back to list and prepare response
    result = []
    for hotspot in hotspots:
        coords_list = [float(x) for x in hotspot.coords.split(",")] if hotspot.coords else []
        result.append({
            "id": hotspot.id,
            "shape": hotspot.shape,
            "coords": coords_list,
            "image_width": hotspot.image_width,
            "image_height": hotspot.image_height,
            "item_name": hotspot.item_name,
            "item_price": hotspot.item_price,
            "item_image_url": hotspot.item_image_url,
            "item_description": hotspot.item_description,
            "link": hotspot.link
        })
    
    return result

# ─────────────────────────────────────────────────────────────
# COMPANY REGISTRATION MANAGEMENT (Admin Only)
# ─────────────────────────────────────────────────────────────

@router.get("/company-registrations")
def get_company_registrations(
    status_filter: Optional[str] = None,  # pending, approved, rejected
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """
    Get all company registrations with optional status filtering.
    Admin only endpoint.
    """
    query = db.query(models.CompanyRegistration)
    
    # Apply status filter if provided
    if status_filter:
        query = query.filter(models.CompanyRegistration.status == status_filter)
    
    # Order by submission date (newest first)
    query = query.order_by(models.CompanyRegistration.submitted_at.desc())
    
    # Apply pagination
    total = query.count()
    registrations = query.offset(skip).limit(limit).all()
    
    # Format response
    result = []
    for reg in registrations:
        result.append({
            "id": reg.id,
            "company_name": reg.company_name,
            "business_category": reg.business_category,
            "locations": reg.locations,
            "contact_person": reg.contact_person,
            "contact_email": reg.contact_email,
            "trade_license": reg.trade_license,
            "status": reg.status,
            "submitted_at": reg.submitted_at,
            "reviewed_at": reg.reviewed_at,
            "reviewer": {
                "id": reg.reviewer.id,
                "email": reg.reviewer.email
            } if reg.reviewer else None
        })
    
    return {
        "registrations": result,
        "total": total
    }
    
@router.get("/dashboard-stats")
def get_dashboard_stats(
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Get aggregated statistics for the admin dashboard"""
    total_companies = db.query(models.Company).count()
    active_companies = db.query(models.User).filter(models.User.role == "company", models.User.is_active == True).count()
    total_offers = db.query(models.Offer).count()
    total_reels = db.query(models.Reel).count()
    pending_registrations = db.query(models.CompanyRegistration).filter(models.CompanyRegistration.status == "pending").count()
    active_subscriptions = db.query(models.CompanySubscription).filter(models.CompanySubscription.expires_at > datetime.utcnow()).count()
    
    # Get recent growth (last 30 days)
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)
    new_companies_30d = db.query(models.Company).join(models.User).filter(models.User.is_active == True).count() # This is a simplification
    new_offers_30d = db.query(models.Offer).filter(models.Offer.created_at >= thirty_days_ago).count()
    
    # Category distribution
    categories = db.query(models.Category).all()
    cat_dist = []
    for cat in categories[:5]: # Top 5
        count = db.query(models.Offer).filter(models.Offer.category_id == cat.id).count()
        cat_dist.append({"name": cat.name, "count": count})

    # Active offers (not expired and belongs to active companies)
    active_offers = db.query(models.Offer).filter(
        models.Offer.expiry_date > datetime.utcnow(),
        models.Offer.company.has(models.User.is_active == True)
    ).count()

    return {
        "total_companies": total_companies,
        "active_companies": active_companies,
        "total_offers": total_offers,
        "active_offers": active_offers,
        "total_reels": total_reels,
        "pending_registrations": pending_registrations,
        "active_subscriptions": active_subscriptions,
        "growth": {
            "new_offers_30d": new_offers_30d
        },
        "category_distribution": cat_dist
    }


@router.get("/analytics/subscription-distribution")
def get_subscription_distribution(
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Get number of companies assigned to each subscription plan"""
    plans = db.query(models.SubscriptionPlan).all()
    dist = []
    for plan in plans:
        count = db.query(models.CompanySubscription).filter(
            models.CompanySubscription.plan_id == plan.id,
            models.CompanySubscription.expires_at > datetime.utcnow()
        ).count()
        dist.append({"name": plan.name, "count": count})
    
    # Also count Free/Custom if needed, but let's stick to plans for now
    return dist


@router.get("/analytics/registration-stats")
def get_registration_stats(
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Get registration counts by status and daily trend"""
    # Status breakdown
    stats = db.query(models.CompanyRegistration.status, func.count(models.CompanyRegistration.id))\
              .group_by(models.CompanyRegistration.status).all()
    
    status_breakdown = {status: count for status, count in stats}
    
    # 30 day trend
    trend = []
    for i in range(29, -1, -1):
        day = (datetime.utcnow() - timedelta(days=i)).date()
        date_str = day.strftime("%Y-%m-%d")
        # Filter by date without func if possible to avoid issues, or use func.date
        count = db.query(models.CompanyRegistration).filter(
            func.date(models.CompanyRegistration.submitted_at) == day
        ).count()
        trend.append({"date": date_str, "count": count})
        
    print(f"DEBUG: Status Breakdown: {status_breakdown}")
    print(f"DEBUG: Total Registrations: {sum(status_breakdown.values())}")
    
    return {
        "status_breakdown": status_breakdown,
        "trend": trend,
        "total": sum(status_breakdown.values())
    }


@router.get("/analytics/offering-growth")
def get_offering_growth_analytics(
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Get daily offer creation counts for the last 7 days"""
    analytics = []
    for i in range(6, -1, -1):
        date = (datetime.utcnow() - timedelta(days=i)).date()
        date_str = date.strftime("%Y-%m-%d")
        
        count = db.query(models.Offer).filter(
            func.date(models.Offer.created_at) == date
        ).count()
        
        analytics.append({"date": date_str, "count": count})
    
    return analytics


@router.get("/analytics/requests-growth")
def get_requests_growth_analytics(
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Get daily company registration request counts for the last 7 days"""
    analytics = []
    for i in range(6, -1, -1):
        date = (datetime.utcnow() - timedelta(days=i)).date()
        date_str = date.strftime("%Y-%m-%d")
        
        count = db.query(models.CompanyRegistration).filter(
            func.date(models.CompanyRegistration.submitted_at) == date
        ).count()
        
        analytics.append({"date": date_str, "count": count})
    
    return analytics


@router.get("/analytics/combined-growth")
def get_combined_growth_analytics(
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Get combined daily analytics for both offers and company requests for the last 7 days"""
    result = []
    for i in range(6, -1, -1):
        date = (datetime.utcnow() - timedelta(days=i)).date()
        date_str = date.strftime("%Y-%m-%d")
        
        # Count offers created on this date
        offer_count = db.query(models.Offer).filter(
            func.date(models.Offer.created_at) == date
        ).count()
        
        # Count company registration requests submitted on this date
        request_count = db.query(models.CompanyRegistration).filter(
            func.date(models.CompanyRegistration.submitted_at) == date
        ).count()
        
        result.append({
            "date": date_str,
            "offers": offer_count,
            "requests": request_count
        })
    
    return result

@router.get("/subscription-stats")
def get_subscription_stats(
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Get statistics related to subscriptions"""
    total_companies = db.query(models.Company).count()
    active_subs = db.query(models.CompanySubscription).filter(models.CompanySubscription.expires_at > datetime.utcnow()).count()
    total_plans = db.query(models.SubscriptionPlan).count()
    
    # Expiring soon (next 7 days)
    seven_days_from_now = datetime.utcnow() + timedelta(days=7)
    expiring_soon = db.query(models.CompanySubscription).filter(
        models.CompanySubscription.expires_at > datetime.utcnow(),
        models.CompanySubscription.expires_at <= seven_days_from_now
    ).count()

    return {
        "total_companies": total_companies,
        "active_subscriptions": active_subs,
        "total_plans": total_plans,
        "expiring_soon": expiring_soon
    }

# Alias for subscription-plans to match frontend expectations
@router.get("/subscription-plans")
def list_subscription_plans_alias(
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """Alias for list_plans to maintain compatibility with updated frontend"""
    result = list_plans(include_inactive, db, admin)
    # The frontend expects a flat list if possible, or we return the whole object
    return result.get("plans", [])

@router.get("/subscription-plans/{plan_id}")
def get_plan_detail(
    plan_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    plan = db.query(models.SubscriptionPlan).filter(models.SubscriptionPlan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    return plan

@router.post("/subscription-plans")
def create_subscription_plan_alias(
    plan: schemas.SubscriptionPlanCreate,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    return create_plan(plan, db, admin)

@router.put("/subscription-plans/{plan_id}")
def update_subscription_plan_alias(
    plan_id: int,
    plan_data: schemas.SubscriptionPlanCreate,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    return update_plan(plan_id, plan_data, db, admin)

@router.get("/company-registrations/{reg_id}")
def get_company_registration_detail(
    reg_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """
    Get detailed information for a specific company registration.
    Admin only endpoint.
    """
    registration = db.query(models.CompanyRegistration).filter(
        models.CompanyRegistration.id == reg_id
    ).first()
    
    if not registration:
        raise HTTPException(
            status_code=404,
            detail="Company registration not found"
        )
    
    # Parse locations to extract country and city
    country = ""
    city = ""
    if registration.locations:
        parts = registration.locations.split(",", 1)
        if len(parts) >= 2:
            city = parts[0].strip()
            country = parts[1].strip()
        elif len(parts) == 1:
            city = parts[0].strip()
    
    return {
        "id": registration.id,
        "company_name": registration.company_name,
        "business_category": registration.business_category,
        "country": country,
        "city": city,
        "contact_person": registration.contact_person,
        "contact_email": registration.contact_email,
        "trade_license": registration.trade_license,
        "status": registration.status,
        "submitted_at": registration.submitted_at,
        "reviewed_at": registration.reviewed_at,
        "reviewer": {
            "id": registration.reviewer.id,
            "email": registration.reviewer.email
        } if registration.reviewer else None
    }

@router.put("/company-registrations/{reg_id}/approve")
def approve_company_registration(
    reg_id: int,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """
    Approve a pending company registration.
    Creates actual User and Company records and activates the account.
    Admin only endpoint.
    """
    # Get the registration
    registration = db.query(models.CompanyRegistration).filter(
        models.CompanyRegistration.id == reg_id,
        models.CompanyRegistration.status == "pending"
    ).first()
    
    if not registration:
        raise HTTPException(
            status_code=404,
            detail="Pending registration not found"
        )
    
    # Check if company name already exists in active companies
    existing_company = db.query(models.Company).filter(
        models.Company.name == registration.company_name
    ).first()
    
    if existing_company:
        raise HTTPException(
            status_code=400,
            detail="Company name already taken by an approved company"
        )
    
    # Check if email already exists
    existing_user = db.query(models.User).filter(
        models.User.email == registration.contact_email
    ).first()
    
    if existing_user:
        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )
    
    try:
        # Extract admin info from JWT
        admin_email = admin.get("sub") or admin.get("email")
        admin_user = db.query(models.User).filter(
            models.User.email == admin_email,
            models.User.role == "admin"
        ).first()
        
        if not admin_user:
            raise HTTPException(status_code=403, detail="Admin user not found")
        
        # Create USER entry
        new_user = models.User(
            email=registration.contact_email,
            hashed_password=registration.password_hash,  # Already hashed
            role="company",
            is_active=True
        )
        db.add(new_user)
        db.flush()  # Get the user ID
        
        # Parse locations (format: "city, country")
        location_parts = registration.locations.split(",") if registration.locations else []
        city = location_parts[0].strip() if len(location_parts) > 0 else ""
        country = location_parts[1].strip() if len(location_parts) > 1 else ""
        
        # Create COMPANY profile
        new_company = models.Company(
            user_id=new_user.id,
            name=registration.company_name,
            email=registration.contact_email,
            location=registration.locations,  # Store the full location string
            country=country,  # Store country separately
            description=f"Business Category: {registration.business_category}"
        )
        
        # Set country_id and city_id if they exist in the registration
        if registration.country_id is not None:
            country_obj = db.query(models.Country).filter(models.Country.id == registration.country_id).first()
            if country_obj:
                new_company.country_id = registration.country_id
        
        if registration.city_id is not None:
            city_obj = db.query(models.City).filter(models.City.id == registration.city_id).first()
            if city_obj:
                new_company.city_id = registration.city_id
        
        db.add(new_company)
        
        # Update registration status
        registration.status = "approved"
        registration.reviewed_at = datetime.utcnow()
        registration.reviewed_by = admin_user.id
        
        db.commit()
        
        return {
            "msg": f"Company '{registration.company_name}' approved successfully",
            "company_id": new_company.id,
            "user_id": new_user.id,
            "approved_by": admin_user.email
        }
        
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to approve registration: {str(e)}"
        )

@router.put("/company-registrations/{reg_id}/reject")
def reject_company_registration(
    reg_id: int,
    rejection_data: schemas.CompanyRegistrationUpdate,
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """
    Reject a pending company registration.
    Admin only endpoint.
    """
    # Validate status
    if rejection_data.status != "rejected":
        raise HTTPException(
            status_code=400,
            detail="Status must be 'rejected'"
        )
    
    # Get the registration
    registration = db.query(models.CompanyRegistration).filter(
        models.CompanyRegistration.id == reg_id,
        models.CompanyRegistration.status == "pending"
    ).first()
    
    if not registration:
        raise HTTPException(
            status_code=404,
            detail="Pending registration not found"
        )
    
    try:
        # Extract admin info from JWT
        admin_email = admin.get("sub") or admin.get("email")
        admin_user = db.query(models.User).filter(
            models.User.email == admin_email,
            models.User.role == "admin"
        ).first()
        
        if not admin_user:
            raise HTTPException(status_code=403, detail="Admin user not found")
        
        # Update registration status
        registration.status = "rejected"
        registration.reviewed_at = datetime.utcnow()
        registration.reviewed_by = admin_user.id
        
        db.commit()
        
        return {
            "msg": f"Company registration for '{registration.company_name}' rejected",
            "rejected_by": admin_user.email,
            "reason": rejection_data.rejection_reason
        }
        
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to reject registration: {str(e)}"
        )


# ─────────────────────────────────────────────────────────────
# Company Subscription Management
# ─────────────────────────────────────────────────────────────



@router.post("/assign-company-subscription")
def assign_company_subscription(
    data: schemas.CompanySubscriptionCreate,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_admin)  # ← this is a dict from JWT
):
    # Extract email from JWT payload (it may be "sub" OR "email")
    admin_email = current_user.get("sub") or current_user.get("email")
    if not admin_email:
        raise HTTPException(status_code=403, detail="Invalid token: missing user info")

    # Get the real admin User object from DB
    admin_user = db.query(models.User).filter(
        models.User.email == admin_email,
        models.User.role == "admin"
    ).first()

    if not admin_user:
        raise HTTPException(status_code=403, detail="Admin user not found in database")

    # Validate company
    company = db.query(models.Company).filter(models.Company.id == data.company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    # Validate plan
    plan = db.query(models.SubscriptionPlan).filter(
        models.SubscriptionPlan.id == data.plan_id
    ).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Subscription plan not found")

    # Calculate validity
    validity_days = data.validity_days or plan.validity_days
    if validity_days <= 0:
        raise HTTPException(status_code=400, detail="Validity days must be positive")

    starts_at = datetime.utcnow()
    expires_at = starts_at + timedelta(days=validity_days)

    # Create company subscription
    subscription = models.CompanySubscription(
        company_id=data.company_id,
        plan_id=data.plan_id,
        assigned_by=admin_user.id,
        starts_at=starts_at,
        expires_at=expires_at,
        # Allow overriding plan defaults
        max_offers=data.max_offers or plan.max_offers,
        max_reels=data.max_reels or plan.max_reels,
        max_branches=data.max_branches or plan.max_branches
    )
    db.add(subscription)
    db.commit()
    db.refresh(subscription)

    return {
        "msg": f"Plan '{plan.name}' assigned to '{company.name}' for {validity_days} days",
        "subscription_id": subscription.id,
        "expires_at": expires_at.isoformat(),
        "assigned_by": admin_user.email,
        "max_offers": subscription.max_offers,
        "max_reels": subscription.max_reels,
        "max_branches": subscription.max_branches
    }


@router.put("/company-subscriptions/{subscription_id}")
def update_company_subscription(
    subscription_id: int,
    data: schemas.CompanySubscriptionUpdate,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_admin)
):
    # Get the existing subscription
    subscription = db.query(models.CompanySubscription).filter(
        models.CompanySubscription.id == subscription_id
    ).first()
    
    if not subscription:
        raise HTTPException(status_code=404, detail="Company subscription not found")
    
    # Update fields if provided
    if data.max_offers is not None:
        subscription.max_offers = data.max_offers
    if data.max_reels is not None:
        subscription.max_reels = data.max_reels
    if data.max_branches is not None:
        subscription.max_branches = data.max_branches
    if data.validity_days is not None:
        # Extend the expiration date
        subscription.expires_at = subscription.starts_at + timedelta(days=data.validity_days)
    
    db.commit()
    db.refresh(subscription)
    
    return {
        "msg": "Company subscription updated successfully",
        "subscription": subscription
    }


@router.get("/company-subscriptions/{company_id}")
def get_company_subscription_detail(
    company_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_admin)
):
    # Get company
    company = db.query(models.Company).filter(models.Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    
    # Get the most recent subscription with joined plan data
    subscription = db.query(models.CompanySubscription).options(joinedload(models.CompanySubscription.plan)).filter(models.CompanySubscription.company_id == company_id).order_by(models.CompanySubscription.expires_at.desc()).first()
    
    if not subscription:
        return {
            "company": {
                "id": company.id,
                "name": company.name,
                "email": company.email
            },
            "active_subscription": None,
            "plan_name": "Free Tier",
            "max_offers": 5,
            "max_reels": 3,
            "max_branches": 1,
            "expires_at": None
        }
    
    # Check if subscription is still active
    is_active = subscription.expires_at > datetime.utcnow()
    
    return {
        "company": {
            "id": company.id,
            "name": company.name,
            "email": company.email
        },
        "active_subscription": {
            "id": subscription.id,
            "starts_at": subscription.starts_at,
            "expires_at": subscription.expires_at,
            "assigned_at": subscription.assigned_at,
            "is_active": is_active
        },
        "plan": {
            "id": subscription.plan.id if subscription.plan else None,
            "name": subscription.plan.name if subscription.plan else "Free Tier",
            "max_offers": subscription.max_offers or (subscription.plan.max_offers if subscription.plan else 5),
            "max_reels": subscription.max_reels or (subscription.plan.max_reels if subscription.plan else 3),
            "max_branches": subscription.max_branches or 1,
            "price": subscription.plan.price if subscription.plan else 0,
            "validity_days": subscription.plan.validity_days if subscription.plan else 30
        },
        "assigned_by": {
            "id": subscription.assigned_by_user.id if subscription.assigned_by_user else None,
            "email": subscription.assigned_by_user.email if subscription.assigned_by_user else None
        }
    }


# ─────────────────────────────────────────────────────────────
# BRANCH-SPECIFIC CONTENT MANAGEMENT (Admin Panel)
# ─────────────────────────────────────────────────────────────


@router.get("/branches/{branch_id}/offers")
def get_branch_offers_admin(
    branch_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_admin)
):
    """
    Get all offers for a specific branch (Admin panel).
    Returns branch-specific offers with proper image URLs.
    """
    # Verify branch exists
    branch = db.query(models.Branch).filter(models.Branch.id == branch_id).first()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    
    # Get all offers for this branch
    # Include both direct branch assignments and multi-branch assignments via junction table
    offers = db.query(models.Offer)
    offers = offers.outerjoin(models.OfferBranchAssignment)
    offers = offers.filter(
        (models.Offer.branch_id == branch_id) | 
        (models.OfferBranchAssignment.branch_id == branch_id)
    ).distinct(models.Offer.id).all()
    
    result = []
    for offer in offers:
        result.append({
            "id": offer.id,
            "title": offer.title,
            "description": offer.description,
            "price": offer.price,
            "expiry_date": offer.expiry_date,
            "main_poster_url": offer.main_poster_url,
            "category_id": offer.category_id,
            "subcategory_id": offer.subcategory_id,
            "created_at": offer.created_at,
            "has_hotspots": len(offer.zones) > 0,
            "hotspot_count": len(offer.zones),
            "branch_info": {
                "id": branch.id,
                "name": branch.name,
                "address": branch.address
            }
        })
    
    return result


@router.get("/branches/{branch_id}/reels")
def get_branch_reels_admin(
    branch_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_admin)
):
    """
    Get all reels for a specific branch (Admin panel).
    Returns branch-specific reels.
    """
    # Verify branch exists
    branch = db.query(models.Branch).filter(models.Branch.id == branch_id).first()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    
    # Get all reels for this branch
    reels = db.query(models.Reel).filter(models.Reel.branch_id == branch_id).all()
    
    result = []
    for reel in reels:
        result.append({
            "id": reel.id,
            "title": reel.title,
            "video_url": reel.video_url,
            "thumbnail_url": reel.thumbnail_url,
            "created_at": reel.created_at,
            "branch_info": {
                "id": branch.id,
                "name": branch.name,
                "address": branch.address
            }
        })
    
    return result


@router.get("/companies/{company_id}/subscription-detail")
def get_company_subscription_detailed(
    company_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_admin)
):
    # Get company
    company = db.query(models.Company).filter(models.Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    
    # Get the most recent subscription with joined plan data
    subscription = db.query(models.CompanySubscription).options(joinedload(models.CompanySubscription.plan)).filter(models.CompanySubscription.company_id == company_id).order_by(models.CompanySubscription.expires_at.desc()).first()
    
    if not subscription:
        # Return free tier details
        return {
            "active": False,
            "plan_name": "Free Tier",
            "max_offers": 5,
            "max_reels": 3,
            "max_branches": 1,
            "used_offers": 0,
            "used_reels": 0,
            "used_branches": 1,  # Company itself counts as 1
            "expires_at": None,
            "company": {
                "id": company.id,
                "name": company.name,
                "email": company.email
            }
        }
    
    # Check if subscription is still active
    is_active = subscription.expires_at > datetime.utcnow()
    
    # Count current usage
    used_offers = db.query(models.Offer).filter(models.Offer.company_id == company_id).count()
    used_reels = db.query(models.Reel).filter(models.Reel.company_id == company_id).count()
    used_branches = db.query(models.Branch).filter(models.Branch.company_id == company_id).count()
    
    # Count specific types of offers
    company_wide_offers = db.query(models.Offer).filter(
        models.Offer.company_id == company_id,
        models.Offer.branch_id.is_(None)
    ).count()
    
    branch_specific_offers = db.query(models.Offer).filter(
        models.Offer.company_id == company_id,
        models.Offer.branch_id.isnot(None)
    ).count()
    
    # Load the plan relationship if it exists
    plan_obj = subscription.plan if hasattr(subscription, 'plan') and subscription.plan else None
    
    # Get max values with defaults
    max_offers = subscription.max_offers if subscription.max_offers is not None else (plan_obj.max_offers if plan_obj else 5)
    max_reels = subscription.max_reels if subscription.max_reels is not None else (plan_obj.max_reels if plan_obj else 3)
    max_branches = subscription.max_branches if subscription.max_branches is not None else (plan_obj.max_branches if plan_obj else 1)
    
    return {
        "active": is_active,
        "plan_name": plan_obj.name if plan_obj else "Free Tier",
        "max_offers": max_offers,
        "max_reels": max_reels,
        "max_branches": max_branches,
        "used_offers": used_offers,
        "used_reels": used_reels,
        "used_branches": used_branches,
        "offer_breakdown": {
            "total": used_offers,
            "company_wide": company_wide_offers,
            "branch_specific": branch_specific_offers
        },
        "expires_at": subscription.expires_at,
        "subscription": {
            "id": subscription.id,
            "starts_at": subscription.starts_at,
            "expires_at": subscription.expires_at,
            "assigned_at": subscription.assigned_at,
            "is_active": is_active
        },
        "plan": {
            "id": plan_obj.id if plan_obj else None,
            "name": plan_obj.name if plan_obj else "Free Tier",
            "max_offers": max_offers,
            "max_reels": max_reels,
            "max_branches": max_branches,
            "price": plan_obj.price if plan_obj else 0,
            "validity_days": plan_obj.validity_days if plan_obj else 30
        },
        "company": {
            "id": company.id,
            "name": company.name,
            "email": company.email
        }
    }


# ─────────────────────────────────────────────────────────────
# Branch Subscription Management
# ─────────────────────────────────────────────────────────────



@router.post("/assign-branch-subscription")
def assign_branch_subscription(
    data: schemas.BranchSubscriptionCreate,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_admin)
):
    # Extract email from JWT payload
    admin_email = current_user.get("sub") or current_user.get("email")
    if not admin_email:
        raise HTTPException(status_code=403, detail="Invalid token: missing user info")

    # Get the real admin User object from DB
    admin_user = db.query(models.User).filter(
        models.User.email == admin_email,
        models.User.role == "admin"
    ).first()

    if not admin_user:
        raise HTTPException(status_code=403, detail="Admin user not found in database")

    # Validate branch
    branch = db.query(models.Branch).filter(models.Branch.id == data.branch_id).first()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")

    # Validate company subscription
    company_subscription = db.query(models.CompanySubscription).filter(
        models.CompanySubscription.id == data.company_subscription_id
    ).first()
    if not company_subscription:
        raise HTTPException(status_code=404, detail="Company subscription not found")

    # Calculate validity based on company subscription
    validity_days = data.validity_days or (company_subscription.expires_at - company_subscription.starts_at).days
    starts_at = datetime.utcnow()
    expires_at = starts_at + timedelta(days=validity_days)

    # Create branch subscription
    branch_subscription = models.BranchSubscription(
        branch_id=data.branch_id,
        company_subscription_id=data.company_subscription_id,
        assigned_by=admin_user.id,
        starts_at=starts_at,
        expires_at=expires_at,
        # Allow overriding company defaults
        max_offers=data.max_offers,
        max_reels=data.max_reels,
        is_custom=data.max_offers is not None or data.max_reels is not None
    )
    db.add(branch_subscription)
    db.commit()
    db.refresh(branch_subscription)

    return {
        "msg": f"Custom subscription assigned to branch '{branch.name}'",
        "subscription_id": branch_subscription.id,
        "expires_at": expires_at.isoformat(),
        "assigned_by": admin_user.email,
        "max_offers": branch_subscription.max_offers,
        "max_reels": branch_subscription.max_reels,
        "is_custom": branch_subscription.is_custom
    }


@router.get("/branches/{branch_id}/subscription")
def get_branch_subscription_detail(
    branch_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_admin)
):
    # Get branch
    branch = db.query(models.Branch).filter(models.Branch.id == branch_id).first()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    
    # Get the most recent branch subscription
    branch_subscription = db.query(models.BranchSubscription).filter(models.BranchSubscription.branch_id == branch_id).order_by(models.BranchSubscription.expires_at.desc()).first()
    
    if not branch_subscription:
        # Fallback to company subscription
        company_subscription = db.query(models.CompanySubscription).options(joinedload(models.CompanySubscription.plan)).filter(models.CompanySubscription.company_id == branch.company_id).order_by(models.CompanySubscription.expires_at.desc()).first()
        
        if not company_subscription:
            return {
                "branch": {
                    "id": branch.id,
                    "name": branch.name,
                    "company_id": branch.company_id
                },
                "branch_subscription": None,
                "company_subscription": None,
                "max_offers": 5,  # Default
                "max_reels": 3,   # Default
                "is_custom": False
            }
        
        return {
            "branch": {
                "id": branch.id,
                "name": branch.name,
                "company_id": branch.company_id
            },
            "branch_subscription": None,
            "company_subscription": {
                "id": company_subscription.id,
                "max_offers": company_subscription.max_offers or (company_subscription.plan.max_offers if company_subscription.plan else 5),
                "max_reels": company_subscription.max_reels or (company_subscription.plan.max_reels if company_subscription.plan else 3),
                "expires_at": company_subscription.expires_at
            },
            "max_offers": company_subscription.max_offers or (company_subscription.plan.max_offers if company_subscription.plan else 5),
            "max_reels": company_subscription.max_reels or (company_subscription.plan.max_reels if company_subscription.plan else 3),
            "is_custom": False
        }
    
    # Check if subscription is still active
    is_active = branch_subscription.expires_at > datetime.utcnow()
    
    return {
        "branch": {
            "id": branch.id,
            "name": branch.name,
            "company_id": branch.company_id
        },
        "branch_subscription": {
            "id": branch_subscription.id,
            "starts_at": branch_subscription.starts_at,
            "expires_at": branch_subscription.expires_at,
            "assigned_at": branch_subscription.assigned_at,
            "is_active": is_active,
            "is_custom": branch_subscription.is_custom
        },
        "company_subscription": {
            "id": branch_subscription.company_subscription.id,
            "max_offers": branch_subscription.company_subscription.max_offers or (branch_subscription.company_subscription.plan.max_offers if branch_subscription.company_subscription.plan else 5),
            "max_reels": branch_subscription.company_subscription.max_reels or (branch_subscription.company_subscription.plan.max_reels if branch_subscription.company_subscription.plan else 3),
            "expires_at": branch_subscription.company_subscription.expires_at
        },
        "max_offers": branch_subscription.max_offers,
        "max_reels": branch_subscription.max_reels,
        "is_custom": branch_subscription.is_custom
    }


# ─────────────────────────────────────────────────────────────
# Admin Monitoring APIs
# ─────────────────────────────────────────────────────────────



@router.get("/companies-with-branches")
def get_companies_with_branches(
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_admin)
):
    """
    Get all companies with their branches and subscription status.
    For admin monitoring purposes.
    """
    companies = db.query(models.Company).all()
    
    result = []
    for company in companies:
        # Get company subscription
        company_subscription = db.query(models.CompanySubscription).filter(models.CompanySubscription.company_id == company.id).order_by(models.CompanySubscription.expires_at.desc()).first()
        
        # Get branches
        branches = db.query(models.Branch).filter(
            models.Branch.company_id == company.id
        ).all()
        
        # Get offers and reels counts
        total_offers = db.query(models.Offer).filter(
            models.Offer.company_id == company.id
        ).count()
        
        total_reels = db.query(models.Reel).filter(
            models.Reel.company_id == company.id
        ).count()
        
        # Branch-specific counts
        branch_offers = db.query(models.Offer).filter(
            models.Offer.branch_id.isnot(None),
            models.Offer.company_id == company.id
        ).count()
        
        branch_reels = db.query(models.Reel).filter(
            models.Reel.branch_id.isnot(None),
            models.Reel.company_id == company.id
        ).count()
        
        result.append({
            "id": company.id,
            "name": company.name,
            "email": company.email,
            "country": company.country,
            "location": company.location,
            "is_active": company.user.is_active if company.user else False,
            "subscription": {
                "plan_name": company_subscription.plan.name if company_subscription and company_subscription.plan else "Free Tier",
                "expires_at": company_subscription.expires_at if company_subscription else None,
                "is_active": company_subscription.expires_at > datetime.utcnow() if company_subscription else False,
                "max_offers": company_subscription.max_offers if (company_subscription and company_subscription.max_offers is not None) else (company_subscription.plan.max_offers if (company_subscription and company_subscription.plan) else 5),
                "max_reels": company_subscription.max_reels if (company_subscription and company_subscription.max_reels is not None) else (company_subscription.plan.max_reels if (company_subscription and company_subscription.plan) else 3),
                "max_branches": company_subscription.max_branches if (company_subscription and company_subscription.max_branches is not None) else (company_subscription.plan.max_branches if (company_subscription and company_subscription.plan) else 1)
            } if company_subscription else None,
            "branches": [{
                "id": branch.id,
                "name": branch.name,
                "country": branch.country,
                "city": branch.city,
                "address": branch.address,
                "is_active": branch.is_active
            } for branch in branches],
            "content_counts": {
                "total_offers": total_offers,
                "total_reels": total_reels,
                "branch_offers": branch_offers,
                "branch_reels": branch_reels,
                "company_offers": total_offers - branch_offers,  # Offers without specific branch
                "company_reels": total_reels - branch_reels   # Reels without specific branch
            }
        })
    
    return result


@router.get("/offers-with-branch-info")
def get_offers_with_branch_info(
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_admin)
):
    """
    Get all offers with company and branch information.
    For admin monitoring of content across companies and branches.
    """
    offers = db.query(models.Offer).join(models.Company).outerjoin(models.Branch).all()
    
    result = []
    for offer in offers:
        result.append({
            "id": offer.id,
            "title": offer.title,
            "company": {
                "id": offer.company.id,
                "name": offer.company.name,
                "email": offer.company.email
            },
            "branch": {
                "id": offer.branch.id,
                "name": offer.branch.name
            } if offer.branch else None,
            "created_at": offer.created_at,
            "expiry_date": offer.expiry_date,
            "has_hotspots": len(offer.zones) > 0,
            "hotspot_count": len(offer.zones)
        })
    
    return result


@router.get("/reels-with-branch-info")
def get_reels_with_branch_info(
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_admin)
):
    """
    Get all reels with company and branch information.
    For admin monitoring of content across companies and branches.
    """
    reels = db.query(models.Reel).join(models.Company).outerjoin(models.Branch).all()
    
    result = []
    for reel in reels:
        result.append({
            "id": reel.id,
            "title": reel.title,
            "company": {
                "id": reel.company.id,
                "name": reel.company.name,
                "email": reel.company.email
            },
            "branch": {
                "id": reel.branch.id,
                "name": reel.branch.name
            } if reel.branch else None,
            "created_at": reel.created_at
        })
    
    return result


@router.get("/subscription-analytics")
def get_subscription_analytics(
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_admin)
):
    """
    Get analytics for subscriptions - active vs expired counts.
    """
    # Total subscriptions
    total_subscriptions = db.query(models.CompanySubscription).count()
    
    # Active subscriptions (not expired)
    active_subscriptions = db.query(models.CompanySubscription).filter(
        models.CompanySubscription.expires_at > datetime.utcnow()
    ).count()
    
    # Expired subscriptions
    expired_subscriptions = total_subscriptions - active_subscriptions
    
    return {
        "total": total_subscriptions,
        "active": active_subscriptions,
        "expired": expired_subscriptions
    }


@router.get("/offer-analytics")
def get_offer_analytics(
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_admin)
):
    """
    Get analytics for offers - active vs inactive counts.
    """
    # Total offers
    total_offers = db.query(models.Offer).count()
    
    # Active offers (not expired and belongs to active companies)
    active_offers = db.query(models.Offer).filter(
        models.Offer.expiry_date > datetime.utcnow(),
        models.Offer.company.has(models.User.is_active == True)
    ).count()
    
    # Inactive offers (either expired or belongs to inactive companies)
    inactive_offers = total_offers - active_offers
    
    return {
        "total": total_offers,
        "active": active_offers,
        "inactive": inactive_offers
    }


# ─────────────────────────────────────────────────────────────
# DASHBOARD STATISTICS
# ─────────────────────────────────────────────────────────────
@router.get("/dashboard-stats")
def get_dashboard_stats(
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """
    Get comprehensive dashboard statistics for the admin panel landing page.
    Returns total companies, active offers, total reels, active subscriptions, and category distribution.
    """
    # Total companies
    total_companies = db.query(models.Company).count()
    
    # Active offers (not expired)
    active_offers = db.query(models.Offer).filter(
        models.Offer.expiry_date > datetime.utcnow()
    ).count()
    
    # Total reels
    total_reels = db.query(models.Reel).count()
    
    # Active subscriptions (not expired)
    active_subscriptions = db.query(models.CompanySubscription).filter(
        models.CompanySubscription.expires_at > datetime.utcnow()
    ).count()
    
    # Category distribution - count offers per category
    category_distribution = []
    categories = db.query(models.Category).all()
    
    for category in categories:
        offer_count = db.query(models.Offer).filter(
            models.Offer.category_id == category.id
        ).count()
        
        if offer_count > 0:  # Only include categories with offers
            category_distribution.append({
                "id": category.id,
                "name": category.name,
                "count": offer_count
            })
    
    # Sort by count descending
    category_distribution.sort(key=lambda x: x["count"], reverse=True)
    
    return {
        "total_companies": total_companies,
        "active_offers": active_offers,
        "total_reels": total_reels,
        "active_subscriptions": active_subscriptions,
        "category_distribution": category_distribution
    }


@router.get("/analytics/offering-growth")
def get_offering_growth(
    days: int = Query(default=7, ge=1, le=90),
    db: Session = Depends(get_db),
    admin = Depends(dependencies.require_admin)
):
    """
    Get daily offer creation statistics for the growth chart.
    Returns the number of offers created per day for the last N days.
    
    Parameters:
    - days: Number of days to include in the analysis (default: 7, max: 90)
    """
    from sqlalchemy import cast, Date
    
    # Calculate the start date
    start_date = datetime.utcnow() - timedelta(days=days)
    
    # Query offers grouped by creation date
    results = db.query(
        cast(models.Offer.created_at, Date).label('date'),
        func.count(models.Offer.id).label('count')
    ).filter(
        models.Offer.created_at >= start_date
    ).group_by(
        cast(models.Offer.created_at, Date)
    ).order_by(
        cast(models.Offer.created_at, Date)
    ).all()
    
    # Create a complete date range with zero counts for missing days
    date_range = []
    current_date = start_date.date()
    end_date = datetime.utcnow().date()
    
    # Build a dictionary from query results for quick lookup
    results_dict = {row.date: row.count for row in results}
    
    # Fill in all dates
    while current_date <= end_date:
        count = results_dict.get(current_date, 0)
        date_range.append({
            "date": current_date.isoformat(),
            "count": count
        })
        current_date += timedelta(days=1)
    
    return date_range


def upload_image_file(file: UploadFile, subfolder: str = "categories") -> str:
    """
    Upload image file to local storage with proper path handling
    Returns: URL path that can be accessed via HTTP
    """
    try:
        # Validate file
        if not file.filename:
            raise HTTPException(status_code=400, detail="No filename provided")
        
        # Get file extension safely
        filename = file.filename
        ext = Path(filename).suffix.lower()
        allowed_extensions = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
        
        if ext not in allowed_extensions:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid file type. Allowed: {', '.join(allowed_extensions)}"
            )
        
        if not ext:
            ext = ".jpg"  # default extension
        
        # Validate file size (max 5MB)
        contents = file.file.read()
        if len(contents) > 5 * 1024 * 1024:  # 5MB in bytes
            raise HTTPException(status_code=400, detail="File too large. Maximum size: 5MB")
        file.file.seek(0)  # Reset file pointer
        
        # Create uploads directory if it doesn't exist
        uploads_dir = Path("static/uploads")
        uploads_dir.mkdir(parents=True, exist_ok=True)
        
        # Create subfolder path
        subfolder_path = uploads_dir / subfolder
        subfolder_path.mkdir(parents=True, exist_ok=True)
        
        # Generate unique filename
        unique_filename = f"{uuid.uuid4().hex}{ext}"
        
        # Full file path
        file_path = subfolder_path / unique_filename
        
        # Save file
        with open(file_path, "wb") as buffer:
            buffer.write(contents)
        
        # Return URL path that works with FastAPI static files
        return f"/static/uploads/{subfolder}/{unique_filename}"
        
    except HTTPException:
        # Re-raise HTTP exceptions
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500, 
            detail=f"File upload failed: {str(e)}"
        )
