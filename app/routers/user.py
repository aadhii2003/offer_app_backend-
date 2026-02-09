from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_, and_
from typing import List, Optional
from .. import models, schemas, dependencies
from ..database import get_db
from ..utils.url_helpers import make_full_media_url

router = APIRouter(prefix="/users", tags=["Users"])

# ─────────────────────────────────────────────────────────────
# LOCATIONS (COUNTRIES & CITIES)
# ─────────────────────────────────────────────────────────────

@router.get("/countries", response_model=List[schemas.CountryResponse])
def get_all_countries(db: Session = Depends(get_db)):
    """
    Get all available countries.
    Public endpoint for location selection.
    """
    countries = db.query(models.Country).order_by(models.Country.name).all()
    return countries


@router.get("/cities", response_model=List[schemas.CityResponse])
def get_cities_by_country(
    country_id: Optional[int] = None,
    db: Session = Depends(get_db)
):
    """
    Get all cities, optionally filtered by country.
    Public endpoint for location selection.
    """
    query = db.query(models.City).options(joinedload(models.City.country_obj))
    
    if country_id:
        query = query.filter(models.City.country_id == country_id)
    
    cities = query.order_by(models.City.name).all()
    return cities


@router.get("/locations/suggestions")
def get_location_suggestions(
    q: str = Query("", description="Search query for location"),
    db: Session = Depends(get_db)
):
    """
    Get location suggestions (countries and cities) based on search query.
    Public endpoint for location autocomplete.
    """
    results = []
    
    if q:
        search_term = f"%{q}%"
        
        # Search in countries
        countries = db.query(models.Country).filter(
            models.Country.name.ilike(search_term)
        ).all()
        
        for country in countries:
            results.append({
                "type": "country",
                "id": country.id,
                "name": country.name,
                "display_name": country.name
            })
        
        # Search in cities
        cities = db.query(models.City).options(
            joinedload(models.City.country_obj)
        ).filter(
            (models.City.name.ilike(search_term)) |
            (models.City.state.ilike(search_term))
        ).all()
        
        for city in cities:
            country_name = city.country_obj.name if city.country_obj else ""
            display_name = f"{city.name}, {country_name}" if country_name else city.name
            results.append({
                "type": "city",
                "id": city.id,
                "name": city.name,
                "country_id": city.country_id,
                "display_name": display_name,
                "country_name": country_name
            })
    
    return {"locations": results[:20]}  # Limit to 20 results


# ─────────────────────────────────────────────────────────────
# CATEGORIES & SUBCATEGORIES
# ─────────────────────────────────────────────────────────────

@router.get("/categories")
def get_all_categories(
    request: Request = None,  # Add Request parameter for URL building
    db: Session = Depends(get_db)
):
    """
    Get all categories with their subcategories and images.
    Public endpoint.
    Returns full absolute URLs for category and subcategory images.
    """
    categories = db.query(models.Category)\
        .options(joinedload(models.Category.subcategories))\
        .order_by(models.Category.name)\
        .all()
    
    # Convert to structured response with images
    result = []
    for cat in categories:
        # Convert category image URL
        category_image_url = cat.image_url
        if request and category_image_url:
            category_image_url = make_full_media_url(request, category_image_url)
        
        subcategories_list = []
        for sub in cat.subcategories:
            # Convert subcategory image URL
            subcategory_image_url = sub.image_url
            if request and subcategory_image_url:
                subcategory_image_url = make_full_media_url(request, subcategory_image_url)
            
            subcategories_list.append({
                "id": sub.id, 
                "name": sub.name, 
                "image_url": subcategory_image_url
            })
        
        result.append({
            "id": cat.id,
            "name": cat.name,
            "image_url": category_image_url,
            "subcategories": subcategories_list
        })
    
    return result

# ─────────────────────────────────────────────────────────────
# COMPANIES
# ─────────────────────────────────────────────────────────────

@router.get("/companies")
def get_all_companies(
    skip: int = 0,
    limit: int = 20,
    search: Optional[str] = None,
    country_id: Optional[int] = None,
    city_id: Optional[int] = None,
    request: Request = None,  # Add Request parameter for URL building
    db: Session = Depends(get_db)
):
    """
    Get all active companies.
    Supports search by name, category, location, country, or city.
    Returns full absolute URLs for company logos.
    """
    query = db.query(models.Company)\
        .join(models.User)\
        .filter(models.User.is_active == True)
    
    # Location-based filtering
    if country_id:
        query = query.filter(models.Company.country_id == country_id)
    
    if city_id:
        query = query.filter(models.Company.city_id == city_id)
    
    if search:
        search_term = f"%{search}%"
        query = query.filter(
            (models.Company.name.ilike(search_term)) |
            (models.Company.business_category.ilike(search_term)) |
            (models.Company.location.ilike(search_term)) |
            (models.Company.country.ilike(search_term))
        )
    
    companies = query.order_by(models.Company.name).offset(skip).limit(limit).all()
    
    # Convert logo URLs to full URLs if request is available
    if request:
        for company in companies:
            if company.logo_url:
                company.logo_url = make_full_media_url(request, company.logo_url)
    
    return companies

@router.get("/company/{company_id}")
def get_company_detail(
    company_id: int, 
    request: Request = None,  # Add Request parameter for URL building
    db: Session = Depends(get_db)
):
    """
    Get detailed information about a specific company.
    Returns full absolute URLs for company logos.
    """
    company = db.query(models.Company)\
        .join(models.User)\
        .filter(models.Company.id == company_id, models.User.is_active == True)\
        .first()

    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    
    # Convert logo URL to full URL if request is available
    if request and company.logo_url:
        company.logo_url = make_full_media_url(request, company.logo_url)

    return company

# ─────────────────────────────────────────────────────────────
# OFFERS
# ─────────────────────────────────────────────────────────────

@router.get("/offers/interactive")
def get_interactive_offers(
    skip: int = 0, 
    limit: int = 20, 
    country_id: Optional[int] = None,
    city_id: Optional[int] = None,
    offer_ids: Optional[List[int]] = Query(None, description="Filter by specific offer IDs"),
    request: Request = None,  # Add Request parameter for URL building
    db: Session = Depends(get_db)
):
    """
    Get 'Interactive' offers (Company-wide offers without specific branches) 
    and branch-specific offers filtered by location.
    
    If country_id and/or city_id are provided, returns offers from companies 
    and branches located in those locations.
    Otherwise, returns only company-wide offers (no specific branch).
    
    Enhanced to include branch offers when the selected city matches the branch location.
    Returns full absolute URLs for all image fields.
    
    Optionally filter by specific offer IDs using the offer_ids parameter.
    When offer_ids is provided, returns ALL offers from the companies that own those offers.
    """
    query = db.query(models.Offer)\
        .options(joinedload(models.Offer.company), joinedload(models.Offer.zones))\
        .filter(
            models.Offer.main_poster_url.isnot(None)
        )
    
    # Apply offer ID filter if provided
    if offer_ids:
        # Get the company IDs that own the specified offers
        company_subquery = db.query(models.Offer.company_id).filter(
            models.Offer.id.in_(offer_ids)
        ).distinct()
        
        # Filter to get ALL offers from those companies
        query = query.filter(models.Offer.company_id.in_(company_subquery))
    
    # Apply location filters if provided
    if country_id is not None or city_id is not None:
        # Start with an empty condition list
        or_conditions = []
        
        # Condition for company-wide offers from companies in the specified location
        company_location_filters = []
        if country_id is not None:
            company_location_filters.append(models.Company.country_id == country_id)
        if city_id is not None:
            company_location_filters.append(models.Company.city_id == city_id)
        
        if company_location_filters:
            company_subq = db.query(models.Company.id).filter(*company_location_filters)
            # Company-wide offers (no branch) from companies in location
            or_conditions.append(
                and_(
                    models.Offer.branch_id.is_(None), 
                    models.Offer.company_id.in_(company_subq)
                )
            )
        
        # Condition for branch-specific offers from branches in the specified location
        branch_location_filters = []
        if country_id is not None:
            branch_location_filters.append(models.Branch.country_id == country_id)
        if city_id is not None:
            branch_location_filters.append(models.Branch.city_id == city_id)
        
        if branch_location_filters:
            branch_subq = db.query(models.Branch.id).filter(*branch_location_filters)
            # Branch-specific offers from branches in location
            or_conditions.append(
                and_(
                    models.Offer.branch_id.isnot(None), 
                    models.Offer.branch_id.in_(branch_subq)
                )
            )
        
        # Condition for offers assigned to branches in the specified location (via OfferBranchAssignment)
        if branch_location_filters:
            assigned_branches_subq = db.query(models.Branch.id).filter(*branch_location_filters)
            assigned_offers_subq = db.query(models.OfferBranchAssignment.offer_id).filter(
                models.OfferBranchAssignment.branch_id.in_(assigned_branches_subq)
            )
            # Offers assigned to branches in location (regardless of offer's direct branch_id)
            or_conditions.append(
                models.Offer.id.in_(assigned_offers_subq)
            )
        
        # Combine all location conditions with OR
        if or_conditions:
            # Join with both Company and Branch tables to access location fields
            query = query.join(models.Company).outerjoin(models.Branch).outerjoin(models.OfferBranchAssignment)
            query = query.filter(or_(*or_conditions))
    else:
        # Original behavior: only company-wide offers (no specific branch)
        # But if offer_ids are specified, return all offers from those companies (skip this filter)
        if not offer_ids:
            query = query.filter(models.Offer.branch_id.is_(None))
    
    offers = query.order_by(models.Offer.created_at.desc())\
        .offset(skip)\
        .limit(limit)\
        .all()
    
    # Convert image paths to full URLs if request is available
    if request:
        for offer in offers:
            # Convert main poster URL
            if offer.main_poster_url:
                offer.main_poster_url = make_full_media_url(request, offer.main_poster_url)
            
            # Convert company logo URL
            if offer.company and offer.company.logo_url:
                offer.company.logo_url = make_full_media_url(request, offer.company.logo_url)
            
            # Convert hotspot item image URLs
            for hotspot in offer.zones:
                if hotspot.item_image_url:
                    hotspot.item_image_url = make_full_media_url(request, hotspot.item_image_url)
    
    return offers


@router.get("/companies-with-branches")
def get_companies_with_branches(
    skip: int = 0,
    limit: int = 20,
    company_id: Optional[int] = None,
    country_id: Optional[int] = None,
    city_id: Optional[int] = None,
    search: Optional[str] = None,
    request: Request = None,  # Add Request parameter for URL building
    db: Session = Depends(get_db)
):
    """
    Get companies with their branches.
    Returns companies along with all their active branches.
    Supports company_id, location and search filters.
    """
    # Start with companies that have active users
    query = db.query(models.Company).join(models.User).filter(models.User.is_active == True)
    
    # Apply company filter if provided
    if company_id:
        query = query.filter(models.Company.id == company_id)
    
    # Apply location filters
    if country_id:
        query = query.filter(models.Company.country_id == country_id)
    if city_id:
        query = query.filter(models.Company.city_id == city_id)
    
    # Apply search filter
    if search:
        search_term = f"%{search}%"
        query = query.filter(
            (models.Company.name.ilike(search_term)) |
            (models.Company.business_category.ilike(search_term)) |
            (models.Company.location.ilike(search_term))
        )
    
    companies = query.options(joinedload(models.Company.branches)).order_by(models.Company.name).offset(skip).limit(limit).all()
    
    # Convert to response format
    result = []
    for company in companies:
        # Convert company logo URL to full URL if request is available
        logo_url = company.logo_url
        if request and logo_url:
            logo_url = make_full_media_url(request, logo_url)
        
        # Prepare branches data
        active_branches = []
        for branch in company.branches:
            if branch.is_active:  # Only include active branches
                branch_data = {
                    "id": branch.id,
                    "name": branch.name,
                    "address": branch.address,
                    "city": branch.city,
                    "country": branch.country,
                    "contact_person": branch.contact_person,
                    "contact_email": branch.contact_email,
                    "contact_phone": branch.contact_phone,
                    "created_at": branch.created_at.isoformat() if branch.created_at else None,
                    "updated_at": branch.updated_at.isoformat() if branch.updated_at else None
                }
                # Add location IDs if available
                if branch.country_id:
                    branch_data["country_id"] = branch.country_id
                if branch.city_id:
                    branch_data["city_id"] = branch.city_id
                
                active_branches.append(branch_data)
        
        result.append({
            "id": company.id,
            "name": company.name,
            "location": company.location,
            "business_category": company.business_category,
            "contact_person": company.contact_person,
            "trade_license": company.trade_license,
            "logo_url": logo_url,
            "country_id": company.country_id,
            "city_id": company.city_id,
            "country": company.country,
            "branches": active_branches
        })
    
    return result


# @router.get("/offers/branch/{branch_id}", response_model=List[schemas.InteractiveOfferResponse])
# def get_branch_offers(
#     branch_id: int,
#     skip: int = 0,
#     limit: int = 20,
#     request: Request = None,  # Add Request parameter for URL building
#     db: Session = Depends(get_db)
# ):
#     """
#     Get offers specific to a branch.
#     Includes both branch-specific offers AND offers assigned to this branch.
#     Returns full absolute URLs for all image fields.
#     """
#     # 1. Verify branch exists
#     branch = db.query(models.Branch).filter(models.Branch.id == branch_id).first()
#     if not branch:
#         raise HTTPException(status_code=404, detail="Branch not found")

#     # 2. Get offers directly linked to this branch OR assigned to it
#     # note: Offer.branch_id == branch_id (Direct link)
#     # OR OfferBranchAssignment (Assigned link)
    
#     offers = db.query(models.Offer)\
#         .outerjoin(models.OfferBranchAssignment, models.Offer.id == models.OfferBranchAssignment.offer_id)\
#         .options(joinedload(models.Offer.company), joinedload(models.Offer.zones))\
#         .filter(
#             (models.Offer.branch_id == branch_id) | 
#             (models.OfferBranchAssignment.branch_id == branch_id)
#         )\
#         .order_by(models.Offer.created_at.desc())\
#         .offset(skip)\
#         .limit(limit)\
#         .all()
    
#     # Convert image paths to full URLs if request is available
#     if request:
#         for offer in offers:
#             # Convert main poster URL
#             if offer.main_poster_url:
#                 offer.main_poster_url = make_full_media_url(request, offer.main_poster_url)
            
#             # Convert company logo URL
#             if offer.company and offer.company.logo_url:
#                 offer.company.logo_url = make_full_media_url(request, offer.company.logo_url)
            
#             # Convert hotspot item image URLs
#             for hotspot in offer.zones:
#                 if hotspot.item_image_url:
#                     hotspot.item_image_url = make_full_media_url(request, hotspot.item_image_url)

#     return offers

# @router.get("/offers")
# def get_all_offers(
#     category_id: Optional[int] = None,
#     subcategory_id: Optional[int] = None,
#     company_id: Optional[int] = None,
#     country_id: Optional[int] = None,
#     city_id: Optional[int] = None,
#     skip: int = 0,
#     limit: int = 20,
#     request: Request = None,  # Add Request parameter for URL building
#     db: Session = Depends(get_db)
# ):
#     """
#     Get all offers main feed with filters.
#     Returns full absolute URLs for all image fields.
#     """
#     query = db.query(models.Offer).options(joinedload(models.Offer.company), joinedload(models.Offer.zones))
    
#     if category_id:
#         query = query.filter(models.Offer.category_id == category_id)
#     if subcategory_id:
#         query = query.filter(models.Offer.subcategory_id == subcategory_id)
#     if company_id:
#         query = query.filter(models.Offer.company_id == company_id)
    
#     # Location-based filtering
#     if country_id or city_id:
#         # Build filters for companies in the specified location
#         company_filters = []
#         if country_id:
#             company_filters.append(models.Company.country_id == country_id)
#         if city_id:
#             company_filters.append(models.Company.city_id == city_id)
        
#         # Build filters for branches in the specified location
#         branch_filters = []
#         if country_id:
#             branch_filters.append(models.Branch.country_id == country_id)
#         if city_id:
#             branch_filters.append(models.Branch.city_id == city_id)
        
#         if company_filters or branch_filters:
#             # Create subqueries for companies and branches in location
#             company_subq = db.query(models.Company.id).filter(*company_filters) if company_filters else None
#             branch_subq = db.query(models.Branch.id).filter(*branch_filters) if branch_filters else None
            
#             # Join with both Company and Branch tables
#             query = query.join(models.Company).outerjoin(models.Branch)
            
#             # Create conditions for filtering
#             conditions = []
            
#             # Condition 1: Company-wide offers (no branch) from companies in location
#             if company_subq:
#                 conditions.append(
#                     and_(models.Offer.branch_id.is_(None), models.Offer.company_id.in_(company_subq))
#                 )
            
#             # Condition 2: Branch-specific offers from branches in location
#             if branch_subq:
#                 conditions.append(
#                     and_(models.Offer.branch_id.isnot(None), models.Offer.branch_id.in_(branch_subq))
#                 )
            
#             # Apply the OR condition if we have any conditions
#             if conditions:
#                 query = query.filter(or_(*conditions))
    
#     offers = query.order_by(models.Offer.created_at.desc()).offset(skip).limit(limit).all()
    
#     # Convert image paths to full URLs if request is available
#     if request:
#         for offer in offers:
#             # Convert main poster URL
#             if offer.main_poster_url:
#                 offer.main_poster_url = make_full_media_url(request, offer.main_poster_url)
            
#             # Convert company logo URL
#             if offer.company and offer.company.logo_url:
#                 offer.company.logo_url = make_full_media_url(request, offer.company.logo_url)
            
#             # Convert hotspot item image URLs
#             for hotspot in offer.zones:
#                 if hotspot.item_image_url:
#                     hotspot.item_image_url = make_full_media_url(request, hotspot.item_image_url)
    
#     return offers

# @router.get("/offer/{offer_id}", response_model=schemas.InteractiveOfferResponse)
# def get_offer_detail(
#     offer_id: int,
#     request: Request = None,  # Add Request parameter for URL building
#     db: Session = Depends(get_db)
# ):
#     """
#     Get detailed offer information including hotspots.
#     Returns full absolute URLs for all image fields.
#     """
#     offer = db.query(models.Offer)\
#         .options(
#             joinedload(models.Offer.company),
#             joinedload(models.Offer.zones),
#             joinedload(models.Offer.images)
#         )\
#         .filter(models.Offer.id == offer_id)\
#         .first()

#     if not offer:
#         raise HTTPException(status_code=404, detail="Offer not found")
    
#     # Convert image paths to full URLs if request is available
#     if request:
#         # Convert main poster URL
#         if offer.main_poster_url:
#             offer.main_poster_url = make_full_media_url(request, offer.main_poster_url)
        
#         # Convert company logo URL
#         if offer.company and offer.company.logo_url:
#             offer.company.logo_url = make_full_media_url(request, offer.company.logo_url)
        
#         # Convert hotspot item image URLs
#         for hotspot in offer.zones:
#             if hotspot.item_image_url:
#                 hotspot.item_image_url = make_full_media_url(request, hotspot.item_image_url)
        
#         # Convert secondary image URLs
#         for image in offer.images:
#             if image.image_url:
#                 image.image_url = make_full_media_url(request, image.image_url)

#     return offer

# ─────────────────────────────────────────────────────────────
# HOTSPOT DETECTION
# ─────────────────────────────────────────────────────────────

# @router.get("/offers/{offer_id}/hotspot-at")
# def get_hotspot_at_coordinates(
#     offer_id: int,
#     x: float,
#     y: float,
#     db: Session = Depends(get_db)
# ):
#     """
#     Check if there's a hotspot at the given coordinates (x, y).
#     """
#     offer = db.query(models.Offer).filter(models.Offer.id == offer_id).first()
#     if not offer:
#         raise HTTPException(status_code=404, detail="Offer not found")
    
#     all_hotspots = db.query(models.OfferHotspot).filter(models.OfferHotspot.offer_id == offer_id).all()
    
#     found_hotspot = None
#     for hotspot in all_hotspots:
#         coords = [float(c) for c in hotspot.coords.split(",")] if hotspot.coords else []
#         if not coords: continue

#         if hotspot.shape == "rect" and len(coords) >= 4:
#             x_coord, y_coord, width, height = coords[0], coords[1], coords[2], coords[3]
#             tolerance = 0.5  # Increased tolerance
#             if (x_coord - tolerance <= x <= x_coord + width + tolerance and 
#                 y_coord - tolerance <= y <= y_coord + height + tolerance):
#                 found_hotspot = hotspot
#                 break
            
#         elif hotspot.shape == "circle" and len(coords) >= 3:
#             center_x, center_y, radius = coords[0], coords[1], coords[2]
#             distance = ((x - center_x) ** 2 + (y - center_y) ** 2) ** 0.5
#             if distance <= radius + 0.5:
#                 found_hotspot = hotspot
#                 break
                
#         elif hotspot.shape == "poly" and len(coords) >= 4:
#             # Simple bounding box check first for poly
#             xs = coords[0::2]
#             ys = coords[1::2]
#             if min(xs) <= x <= max(xs) and min(ys) <= y <= max(ys):
#                 # Detailed poly check could go here, simplified to bbox for now
#                 found_hotspot = hotspot
#                 break
    
#     if not found_hotspot:
#         raise HTTPException(status_code=404, detail="No hotspot found")
    
#     coords_list = [float(x) for x in found_hotspot.coords.split(",")] if found_hotspot.coords else []
    
#     return {
#         "hotspot_id": found_hotspot.id,
#         "item_name": found_hotspot.item_name,
#         "item_price": found_hotspot.item_price,
#         "item_description": found_hotspot.item_description,
#         "item_image_url": found_hotspot.item_image_url,
#         "link": found_hotspot.link,
#         "coords": coords_list,
#         "shape": found_hotspot.shape
#     }

# ─────────────────────────────────────────────────────────────
# REELS
# ─────────────────────────────────────────────────────────────

@router.get("/reels", response_model=List[schemas.ReelResponse])
def get_all_reels(
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db)
):
    """
    Get all reels public feed.
    """
    reels = db.query(models.Reel)\
        .options(joinedload(models.Reel.company))\
        .order_by(models.Reel.created_at.desc())\
        .offset(skip)\
        .limit(limit)\
        .all()
    return reels

# ─────────────────────────────────────────────────────────────
# BOOKMARKS / WISHLIST
# ─────────────────────────────────────────────────────────────

@router.get("/bookmarks", response_model=List[schemas.WishlistResponse])
def get_bookmarks(
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_user)
):
    """
    Get user's bookmarked offers.
    """
    user_id = current_user.get("id")
    bookmarks = db.query(models.Wishlist)\
        .options(joinedload(models.Wishlist.offer).joinedload(models.Offer.company))\
        .filter(models.Wishlist.user_id == user_id)\
        .offset(skip)\
        .limit(limit)\
        .all()
    return bookmarks

@router.post("/bookmarks/add")
def add_bookmark(
    item: schemas.WishlistAdd,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_user)
):
    """
    Add offer to bookmarks.
    """
    user_id = current_user.get("id")
    
    # Check existence
    exists = db.query(models.Wishlist).filter(
        models.Wishlist.user_id == user_id, 
        models.Wishlist.offer_id == item.offer_id
    ).first()
    
    if exists:
        return {"msg": "Already bookmarked"}
        
    new_bookmark = models.Wishlist(user_id=user_id, offer_id=item.offer_id)
    db.add(new_bookmark)
    db.commit()
    return {"msg": "Offer bookmarked successfully"}

@router.delete("/bookmarks/remove/{offer_id}")
def remove_bookmark(
    offer_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_user)
):
    """
    Remove offer from bookmarks.
    """
    user_id = current_user.get("id")
    bookmark = db.query(models.Wishlist).filter(
        models.Wishlist.user_id == user_id,
        models.Wishlist.offer_id == offer_id
    ).first()
    
    if not bookmark:
        raise HTTPException(status_code=404, detail="Bookmark not found")
        
    db.delete(bookmark)
    db.commit()
    return {"msg": "Bookmark removed"}