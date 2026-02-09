from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, validator

# --- Auth Schemas ---
class LoginRequest(BaseModel):
    email: str
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str
    role: str

# --- Country and City Schemas ---
class CountryCreate(BaseModel):
    name: str
    code: Optional[str] = None

class CountryResponse(BaseModel):
    id: int
    name: str
    code: Optional[str] = None
    
    class Config:
        orm_mode = True

class CityCreate(BaseModel):
    name: str
    country_id: int
    state: Optional[str] = None

class CityResponse(BaseModel):
    id: int
    name: str
    country_id: int
    state: Optional[str] = None
    country: Optional[CountryResponse] = None
    
    class Config:
        orm_mode = True

# --- Company Schemas ---
class CompanyCreate(BaseModel):
    name: str
    email: str
    password: str
    country: Optional[str] = None
    city: Optional[str] = None
    country_id: Optional[int] = None
    city_id: Optional[int] = None

class CompanyCreateWithLocationIds(BaseModel):
    name: str
    email: str
    password: str
    country_id: Optional[int] = None
    city_id: Optional[int] = None

class CompanyProfileUpdate(BaseModel):
    location: str
    logo_url: str
    description: Optional[str] = None

class CompanyResponse(BaseModel):
    id: int
    name: str
    location: Optional[str]
    country: Optional[str] = None
    description: Optional[str] = None
    business_category: Optional[str] = None
    contact_person: Optional[str] = None
    trade_license: Optional[str] = None
    logo_url: Optional[str]
    # NEW FIELDS
    country_id: Optional[int] = None
    city_id: Optional[int] = None
    
    class Config:
        orm_mode = True

class SubscriptionUsageStats(BaseModel):
    plan_name: str
    is_active: bool
    expires_at: Optional[datetime]
    
    max_offers: int
    used_offers: int
    remaining_offers: int
    
    max_reels: int
    used_reels: int
    remaining_reels: int
    
    max_branches: int
    used_branches: int
    remaining_branches: int

class CompanyProfileDetailedResponse(CompanyResponse):
    subscription: Optional[SubscriptionUsageStats] = None

class CompanyStatusUpdate(BaseModel):
    is_active: bool
    
# --- Offer Schemas ---
class OfferImageCreate(BaseModel):
    image_url: str

class OfferCreate(BaseModel):
    title: str
    expiry_date: datetime
    category_id: int
    subcategory_id: Optional[int] = None
    image_urls: List[str] # List of image URLs
    description: Optional[str] = None
    price: Optional[str] = None
    main_poster_url: Optional[str] = None
    branch_id: Optional[int] = None  # If null, offer belongs to company (not specific branch)

# Hotspot schema (clickable zone on poster with item details)
class HotspotCreate(BaseModel):
    shape: str = "rect"  # 'rect', 'circle', 'poly'
    coords: list  # List of coordinates based on shape
    image_width: int  # Original width of the main image
    image_height: int  # Original height of the main image
    item_name: str
    item_price: Optional[str] = None
    item_image_url: Optional[str] = None
    item_description: Optional[str] = None
    link: Optional[str] = None

class HotspotResponse(BaseModel):
    id: int
    shape: str
    coords: list
    image_width: int
    image_height: int
    item_name: str
    item_price: Optional[str]
    item_image_url: Optional[str]
    item_description: Optional[str]
    link: Optional[str]

    @validator('coords', pre=True)
    def parse_coords(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            return [float(x) for x in v.split(',')] if v else []
        return v

    class Config:
        orm_mode = True

# Enhanced offer schema
class OfferCreateWithHotspots(BaseModel):
    title: str
    description: Optional[str] = None
    price: Optional[str] = None
    start_date: Optional[datetime] = None  # Start date/time of the offer
    expiry_date: datetime
    category_id: int
    subcategory_id: Optional[int] = None
    main_poster_url: Optional[str] = None
    tags: Optional[str] = None  # Comma-separated tags
    offer_link: Optional[str] = None  # Optional link for the offer
    image_urls: List[str] = []
    hotspots: List[HotspotCreate] = []  # Clickable zones on main poster
class OfferResponse(BaseModel):
    id: int
    title: str
    company: CompanyResponse
    expiry_date: datetime
    image_urls: List[str] = [] 
    
    # Custom validator to flatten image objects to URLs could be added here
    class Config:
        orm_mode = True

# --- Admin Management Schemas ---
class CompanyAdminList(BaseModel):
    id: int
    name: str
    email: str
    country: Optional[str]
    location: Optional[str]
    is_active: bool  # This comes from the User table
    
    class Config:
        orm_mode = True

# --- Category Schemas (Admin) ---
class CategoryCreate(BaseModel):
    name: str
    image_url: Optional[str] = None

class CategoryUpdate(BaseModel):
    name: Optional[str] = None
    image_url: Optional[str] = None

class SubCategoryCreate(BaseModel):
    name: str
    category_id: int
    image_url: Optional[str] = None

class SubCategoryUpdate(BaseModel):
    name: Optional[str] = None
    image_url: Optional[str] = None

class SubCategoryResponse(BaseModel):
    id: int
    name: str
    image_url: Optional[str] = None
    class Config:
        orm_mode = True

class CategoryResponse(BaseModel):
    id: int
    name: str
    image_url: Optional[str] = None
    subcategories: List[SubCategoryResponse] = []
    class Config:
        orm_mode = True

class OfferImageResponse(BaseModel):
    id: int
    image_url: str
    class Config:
        orm_mode = True

class OfferMainPosterSchema(BaseModel):
    id: int
    poster_url: str
    order_index: int
    
    class Config:
        orm_mode = True

class OfferDetailResponse(BaseModel):
    id: int
    title: str
    description: Optional[str] = None
    price: Optional[str] = None
    start_date: Optional[datetime] = None  # Start date/time of the offer
    expiry_date: datetime
    main_poster_url: Optional[str] = None  # Keep for backward compatibility
    tags: Optional[str] = None  # Comma-separated tags
    offer_link: Optional[str] = None  # Optional link for the offer
    main_posters: List[OfferMainPosterSchema] = []  # Multiple main posters
    image_urls: List[str] = []
    category_id: Optional[int] = None
    subcategory_id: Optional[int] = None
    hotspots: List[HotspotResponse] = []

    @staticmethod
    def from_orm_with_images(offer):
        return {
            "id": offer.id,
            "title": offer.title,
            "description": offer.description,
            "price": offer.price,
            "start_date": offer.start_date,
            "expiry_date": offer.expiry_date,
            "main_poster_url": offer.main_poster_url,
            "tags": offer.tags,
            "offer_link": offer.offer_link,
            "main_posters": [
                {
                    "id": mp.id,
                    "poster_url": mp.poster_url,
                    "order_index": mp.order_index
                } for mp in offer.main_posters
            ],
            "image_urls": [img.image_url for img in offer.images],
            "category_id": int(offer.category_id) if offer.category_id is not None else None,
            "subcategory_id": int(offer.subcategory_id) if offer.subcategory_id is not None else None,
            "hotspots": [
                {
                    "id": h.id,
                    "shape": h.shape,
                    "coords": [float(c) for c in h.coords.split(",")] if h.coords else [],
                    "image_width": h.image_width,
                    "image_height": h.image_height,
                    "item_name": h.item_name,
                    "item_price": h.item_price,
                    "item_image_url": h.item_image_url,
                    "item_description": h.item_description,
                    "link": h.link
                } for h in offer.zones
            ]
        }

    class Config:
        orm_mode = True
        arbitrary_types_allowed = True

class SubscriptionPlanCreate(BaseModel):
    name: str
    price: Optional[str] = None  # e.g., "29.99" or "Free"
    validity_days: int
    max_offers: int
    max_reels: int
    max_branches: int = 1

class SubscriptionPlanResponse(BaseModel):
    id: int
    name: str
    price: Optional[str]
    validity_days: int
    max_offers: int
    max_reels: int
    max_branches: int
    is_active: bool

    class Config:
        orm_mode = True


# ─────────────────────────────────────────────────────────────
# Assign Subscription Schema (used in admin assign form)
# ─────────────────────────────────────────────────────────────
class AssignSubscription(BaseModel):
    company_id: int
    plan_id: int
    validity_days: Optional[int] = None  # If provided, overrides plan's default


class SubscriptionPlanStatusUpdate(BaseModel):
    is_active: bool

class CompanyProfileResponse(BaseModel):
    id: int
    name: str
    email: str
    location: str
    logo_url: str
    description: Optional[str] = None
    country: Optional[str] = None
    is_active: bool
    created_at: datetime

    class Config:
        orm_mode = True  # Allows returning ORM objects directly

# Add these to your schemas.py

# Add these to your schemas.py

class HotspotItemResponse(BaseModel):
    id: int
    shape: str
    coords: list
    image_width: int
    image_height: int
    item_name: str
    item_price: Optional[str] = None
    item_image_url: Optional[str] = None
    item_description: Optional[str] = None
    link: Optional[str] = None
    
    @validator('coords', pre=True)
    def parse_coords(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            return [float(x) for x in v.split(',')] if v else []
        return v
    
    class Config:
        orm_mode = True  # For Pydantic v2

class InteractiveOfferResponse(BaseModel):
    id: int
    title: str
    description: Optional[str] = None
    price: Optional[str] = None
    expiry_date: datetime
    main_poster_url: str
    category_id: int
    subcategory_id: Optional[int] = None
    company: CompanyResponse  # Include company info
    hotspots: List[HotspotItemResponse] = []  # All hotspot zones
    
    class Config:
        orm_mode = True  # For Pydantic v2

# ─────────────────────────────────────────────────────────────
# Reel Schemas
# ─────────────────────────────────────────────────────────────
class ReelCreate(BaseModel):
    title: str
    video_url: Optional[str] = None  # Optional if uploading file
    thumbnail_url: Optional[str] = None
    branch_id: Optional[int] = None  # If null, reel belongs to company (not specific branch)

class ReelResponse(BaseModel):
    id: int
    title: str
    video_url: str
    thumbnail_url: Optional[str] = None
    created_at: datetime
    company: CompanyResponse
    
    class Config:
        orm_mode = True

# ─────────────────────────────────────────────────────────────
# Wishlist / Bookmark Schemas
# ─────────────────────────────────────────────────────────────
class WishlistAdd(BaseModel):
    offer_id: int

class WishlistResponse(BaseModel):
    id: int
    offer_id: int
    user_id: int
    
    class Config:
        orm_mode = True

# ─────────────────────────────────────────────────────────────
# Watched Reel Schemas
# ─────────────────────────────────────────────────────────────
class MarkReelWatched(BaseModel):
    reel_id: int

class WatchedReelResponse(BaseModel):
    id: int
    reel_id: int
    user_id: int
    watched_at: datetime
    
    class Config:
        orm_mode = True

# ─────────────────────────────────────────────────────────────
# Company Registration Schemas (Pending Approvals)
# ─────────────────────────────────────────────────────────────
class CompanyRegistrationCreate(BaseModel):
    company_name: str
    business_category: str
    country: Optional[str] = None
    city: Optional[str] = None
    contact_number: str
    contact_email: str
    password: str
    trade_license: Optional[str] = None
    country_id: Optional[int] = None
    city_id: Optional[int] = None

class CompanyRegistrationResponse(BaseModel):
    id: int
    company_name: str
    business_category: str
    locations: str
    contact_person: str
    contact_email: str
    trade_license: Optional[str] = None
    status: str
    submitted_at: datetime
    reviewed_at: Optional[datetime] = None
    
    class Config:
        orm_mode = True

class CompanyRegistrationUpdate(BaseModel):
    status: str  # approved or rejected
    rejection_reason: Optional[str] = None


# Branch Schemas
class BranchCreate(BaseModel):
    name: str
    country: Optional[str] = None
    city: Optional[str] = None
    address: Optional[str] = None
    contact_person: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_email: Optional[str] = None
    country_id: Optional[int] = None
    city_id: Optional[int] = None


class BranchUpdate(BaseModel):
    name: Optional[str] = None
    country: Optional[str] = None
    city: Optional[str] = None
    address: Optional[str] = None
    contact_person: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_email: Optional[str] = None
    is_active: Optional[bool] = None
    country_id: Optional[int] = None
    city_id: Optional[int] = None


class BranchResponse(BaseModel):
    id: int
    company_id: int
    name: str
    country: Optional[str] = None
    city: Optional[str] = None
    address: Optional[str] = None
    contact_person: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_email: Optional[str] = None
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime] = None
    # NEW FIELDS
    country_id: Optional[int] = None
    city_id: Optional[int] = None
    
    class Config:
        orm_mode = True


# Company Subscription Schemas
class CompanySubscriptionCreate(BaseModel):
    company_id: int
    plan_id: int
    validity_days: Optional[int] = None  # Override plan default
    max_offers: Optional[int] = None  # Override plan default
    max_reels: Optional[int] = None   # Override plan default
    max_branches: Optional[int] = None # Override plan default


class CompanySubscriptionUpdate(BaseModel):
    max_offers: Optional[int] = None
    max_reels: Optional[int] = None
    max_branches: Optional[int] = None
    validity_days: Optional[int] = None


class CompanySubscriptionResponse(BaseModel):
    id: int
    company_id: int
    plan_id: int
    assigned_by: Optional[int] = None
    assigned_at: datetime
    starts_at: datetime
    expires_at: datetime
    max_offers: Optional[int] = None
    max_reels: Optional[int] = None
    max_branches: Optional[int] = None
    
    class Config:
        orm_mode = True


# Branch Subscription Schemas
class BranchSubscriptionCreate(BaseModel):
    branch_id: int
    company_subscription_id: int
    max_offers: Optional[int] = None  # Override company default
    max_reels: Optional[int] = None   # Override company default
    validity_days: Optional[int] = None


class BranchSubscriptionUpdate(BaseModel):
    max_offers: Optional[int] = None
    max_reels: Optional[int] = None
    validity_days: Optional[int] = None


class BranchSubscriptionResponse(BaseModel):
    id: int
    branch_id: int
    company_subscription_id: int
    assigned_by: Optional[int] = None
    assigned_at: datetime
    starts_at: datetime
    expires_at: datetime
    max_offers: Optional[int] = None
    max_reels: Optional[int] = None
    is_custom: bool
    
    class Config:
        orm_mode = True