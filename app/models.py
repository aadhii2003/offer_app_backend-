from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, DateTime, Text, Float
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base

# 1. COUNTRY AND CITY TABLES (for location-based filtering)
class Country(Base):
    __tablename__ = "countries"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    code = Column(String(10), unique=True, nullable=True)  # ISO country code
    
    # Relationship to companies
    companies = relationship("Company", back_populates="country_obj")
    cities = relationship("City", back_populates="country_obj")

class City(Base):
    __tablename__ = "cities"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    country_id = Column(Integer, ForeignKey("countries.id"), nullable=False)
    state = Column(String(100), nullable=True)  # State/province if applicable
    
    # Relationship to companies
    companies = relationship("Company", back_populates="city_obj")
    country_obj = relationship("Country", back_populates="cities")

# 2. USERS (Unified Login Table)
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(100), unique=True, index=True)
    hashed_password = Column(String(255))
    role = Column(String(20), default="user") # 'admin', 'company', 'user'
    is_active = Column(Boolean, default=True)
    
    wishlist = relationship("Wishlist", back_populates="user")
    # Link user to company profile (if they are a company)
    company_profile = relationship("Company", back_populates="user", uselist=False)

# 3. COMPANIES (Profile Details Only)
class Company(Base):
    __tablename__ = "companies"
    id = Column(Integer, primary_key=True, index=True)
    
    # LINK TO USER TABLE
    user_id = Column(Integer, ForeignKey("users.id"), unique=True)
    
    name = Column(String(100), unique=True, index=True)
    email = Column(String(100)) # Contact email (can be same as login email)
    
    # Profile Details
    logo_url = Column(String(255), nullable=True)
    location = Column(String(100), nullable=True)  # Legacy field, keeping for compatibility
    country = Column(String(50), nullable=True)    # Legacy field, keeping for compatibility
    description = Column(Text, nullable=True)
    
    # NEW LOCATION FIELDS
    country_id = Column(Integer, ForeignKey("countries.id"), nullable=True)
    city_id = Column(Integer, ForeignKey("cities.id"), nullable=True)
    
    # Extended Profile Details (matching Registration)
    business_category = Column(String(100), nullable=True)
    contact_person = Column(String(100), nullable=True)
    trade_license = Column(String(255), nullable=True)
    
    # Relationships
    user = relationship("User", back_populates="company_profile")
    country_obj = relationship("Country", back_populates="companies")
    city_obj = relationship("City", back_populates="companies")
    offers = relationship("Offer", back_populates="company")
    reels = relationship("Reel", back_populates="company")
    branches = relationship("Branch", back_populates="company")
    company_subscriptions = relationship("CompanySubscription", back_populates="company")

class Category(Base):
    __tablename__ = "categories"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True)
    image_url = Column(String(255), nullable=True)  # Image field for category
    subcategories = relationship("SubCategory", back_populates="category")
    offers = relationship("Offer", back_populates="category")

class SubCategory(Base):
    __tablename__ = "subcategories"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50))
    category_id = Column(Integer, ForeignKey("categories.id"))
    image_url = Column(String(255), nullable=True)  # Image field for subcategory
    category = relationship("Category", back_populates="subcategories")

class Offer(Base):
    __tablename__ = "offers"
    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id"))
    title = Column(String(255))
    expiry_date = Column(DateTime)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    category_id = Column(Integer, ForeignKey("categories.id"))
    subcategory_id = Column(Integer, ForeignKey("subcategories.id"), nullable=True)
    company = relationship("Company", back_populates="offers")
    category = relationship("Category", back_populates="offers")
    images = relationship("OfferImage", back_populates="offer")
    wishlisted_by = relationship("Wishlist", back_populates="offer")
    
    # New fields for enhanced image structure
    description = Column(Text, nullable=True)
    price = Column(String(100), nullable=True)
    main_poster_url = Column(String(500), nullable=True)  # Keep for backward compatibility
    
    # Link to specific branch (nullable - can be company-wide if null)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=True)
    
    zones = relationship("OfferHotspot", back_populates="offer", cascade="all, delete-orphan")
    branch = relationship("Branch", back_populates="offers")
    
    # Many-to-many relationship with branches
    branch_assignments = relationship("OfferBranchAssignment", back_populates="offer", cascade="all, delete-orphan")
    
    # New fields for enhanced offers
    start_date = Column(DateTime, nullable=True)  # Start date/time of the offer
    tags = Column(String(500), nullable=True)  # Comma-separated tags
    offer_link = Column(String(500), nullable=True)  # Optional link for the offer
    
    # Relationship for multiple main posters
    main_posters = relationship("OfferMainPoster", back_populates="offer", cascade="all, delete-orphan")


# Model for storing multiple main posters for an offer
class OfferMainPoster(Base):
    __tablename__ = "offer_main_posters"
    
    id = Column(Integer, primary_key=True, index=True)
    offer_id = Column(Integer, ForeignKey("offers.id"), nullable=False)
    poster_url = Column(String(500), nullable=False)
    order_index = Column(Integer, default=0)  # Order of the poster
    
    # Relationship back to offer
    offer = relationship("Offer", back_populates="main_posters")
    
    # Relationship to hotspots for this specific poster
    hotspots = relationship("OfferHotspot", back_populates="main_poster", cascade="all, delete-orphan")

class OfferImage(Base):
    __tablename__ = "offer_images"
    id = Column(Integer, primary_key=True, index=True)
    offer_id = Column(Integer, ForeignKey("offers.id"))
    image_url = Column(String(500))
    offer = relationship("Offer", back_populates="images")

# Clickable hotspots on offer main poster
class OfferHotspot(Base):
    __tablename__ = "offer_hotspots"
    id = Column(Integer, primary_key=True, index=True)
    offer_id = Column(Integer, ForeignKey("offers.id"))
    
    # Shape type: 'rect', 'circle', 'poly'
    shape = Column(String(10), default="rect")
    
    coords = Column(String(500))  # Store as comma-separated string
    
    # Original image dimensions for proper scaling
    image_width = Column(Integer)
    image_height = Column(Integer)
    
    # Item details for this zone
    item_name = Column(String(255))
    item_price = Column(String(100), nullable=True)
    item_image_url = Column(String(500), nullable=True)
    item_description = Column(Text, nullable=True)
    link = Column(String(500), nullable=True)  # URL link for the item
    
    # Relationship to specific main poster (optional - for backward compatibility)
    main_poster_id = Column(Integer, ForeignKey("offer_main_posters.id"), nullable=True)
    
    offer = relationship("Offer", back_populates="zones")
    main_poster = relationship("OfferMainPoster", back_populates="hotspots")

class Reel(Base):
    __tablename__ = "reels"
    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id"))
    
    # Link to specific branch (nullable - can be company-wide if null)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=True)
    
    title = Column(String(100))
    video_url = Column(String(500))  # Stream URL for video
    thumbnail_url = Column(String(500), nullable=True)  # Thumbnail image
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    company = relationship("Company", back_populates="reels")
    branch = relationship("Branch", back_populates="reels")

class Wishlist(Base):
    __tablename__ = "wishlist"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    offer_id = Column(Integer, ForeignKey("offers.id"))
    user = relationship("User", back_populates="wishlist")
    offer = relationship("Offer", back_populates="wishlisted_by")

class WatchedReel(Base):
    __tablename__ = "watched_reels"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    reel_id = Column(Integer, ForeignKey("reels.id"))
    watched_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Unique constraint: user can only watch a reel once (for tracking purposes)
    __table_args__ = (
        __import__('sqlalchemy').UniqueConstraint('user_id', 'reel_id', name='unique_user_reel'),
    )

class SubscriptionPlan(Base):
    __tablename__ = "subscription_plans"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False)  # e.g., "Free", "Pro", "Enterprise"
    max_offers = Column(Integer, nullable=False, default=5)  # Max posters allowed
    max_reels = Column(Integer, nullable=False, default=3)  # Max reels allowed
    max_branches = Column(Integer, nullable=False, default=1)  # Max branches allowed
    validity_days = Column(Integer, nullable=False, default=30)  # Plan duration
    price = Column(String(20), nullable=True)  # Optional: for display
    is_active = Column(Boolean, default=True)

    subscriptions = relationship("CompanySubscription", back_populates="plan")


class CompanySubscription(Base):
    __tablename__ = "company_subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    plan_id = Column(Integer, ForeignKey("subscription_plans.id"), nullable=False)
    assigned_by = Column(Integer, ForeignKey("users.id"))  # Admin who assigned
    assigned_at = Column(DateTime(timezone=True), server_default=func.now())
    starts_at = Column(DateTime(timezone=True), server_default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=False)
    
    # Allow overriding plan defaults
    max_offers = Column(Integer)  # Override plan default
    max_reels = Column(Integer)   # Override plan default
    max_branches = Column(Integer) # Override plan default

    # Relationships
    company = relationship("Company", back_populates="company_subscriptions")
    plan = relationship("SubscriptionPlan", back_populates="subscriptions")
    assigned_by_user = relationship("User")
    branch_subscriptions = relationship("BranchSubscription", back_populates="company_subscription")

# Branch Entity
class Branch(Base):
    __tablename__ = "branches"
    
    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    name = Column(String(100), nullable=False)  # Branch name
    country = Column(String(50), nullable=True)  # Legacy field, keeping for compatibility
    city = Column(String(50), nullable=True)    # Legacy field, keeping for compatibility
    address = Column(String(255), nullable=True)  # Full address
    contact_person = Column(String(100), nullable=True)
    contact_phone = Column(String(20), nullable=True)
    contact_email = Column(String(100), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # NEW LOCATION FIELDS
    country_id = Column(Integer, ForeignKey("countries.id"), nullable=True)
    city_id = Column(Integer, ForeignKey("cities.id"), nullable=True)
    
    # Relationships
    company = relationship("Company", back_populates="branches")
    country_obj = relationship("Country")
    city_obj = relationship("City")
    offers = relationship("Offer", back_populates="branch")
    reels = relationship("Reel", back_populates="branch")
    branch_subscriptions = relationship("BranchSubscription", back_populates="branch")
    
    # Many-to-many relationship with offers
    offer_assignments = relationship("OfferBranchAssignment", back_populates="branch")





# Branch Subscription (for branch-specific customizations)
class BranchSubscription(Base):
    __tablename__ = "branch_subscriptions"
    
    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    company_subscription_id = Column(Integer, ForeignKey("company_subscriptions.id"), nullable=False)
    assigned_by = Column(Integer, ForeignKey("users.id"))  # Admin who assigned
    assigned_at = Column(DateTime(timezone=True), server_default=func.now())
    starts_at = Column(DateTime(timezone=True), server_default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=False)
    
    # Allow overriding company/plan defaults
    max_offers = Column(Integer)  # Override company default
    max_reels = Column(Integer)   # Override company default
    
    is_custom = Column(Boolean, default=False)  # Indicates if this is a customized plan
    
    # Relationships
    branch = relationship("Branch", back_populates="branch_subscriptions")
    company_subscription = relationship("CompanySubscription", back_populates="branch_subscriptions")
    assigned_by_user = relationship("User")


# Many-to-Many relationship between Offers and Branches
class OfferBranchAssignment(Base):
    __tablename__ = "offer_branch_assignments"
    
    offer_id = Column(Integer, ForeignKey("offers.id"), primary_key=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), primary_key=True)
    assigned_at = Column(DateTime(timezone=True), server_default=func.now())
    assigned_by = Column(Integer, ForeignKey("users.id"))
    
    # Relationships
    offer = relationship("Offer", back_populates="branch_assignments")
    branch = relationship("Branch", back_populates="offer_assignments")
    assigned_by_user = relationship("User")


# Pending Company Registrations (awaiting admin approval)
class CompanyRegistration(Base):
    __tablename__ = "company_registrations"
    
    id = Column(Integer, primary_key=True, index=True)
    company_name = Column(String(100), unique=True, index=True)
    business_category = Column(String(100))
    locations = Column(Text)  # JSON string or comma-separated locations
    contact_person = Column(String(100))
    contact_email = Column(String(100), unique=True, index=True)
    trade_license = Column(String(255), nullable=True)  # Optional trade license URL/path
    password_hash = Column(String(255))  # Hashed password for when approved
    
    # Location IDs
    country_id = Column(Integer, ForeignKey("countries.id"), nullable=True)
    city_id = Column(Integer, ForeignKey("cities.id"), nullable=True)
    
    # Approval status
    status = Column(String(20), default="pending")  # pending, approved, rejected
    submitted_at = Column(DateTime(timezone=True), server_default=func.now())
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)  # Admin who reviewed
    
    # Relationships
    reviewer = relationship("User", foreign_keys=[reviewed_by])
    country_obj = relationship("Country")
    city_obj = relationship("City")