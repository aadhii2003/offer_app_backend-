# app/routers/company.py

from fastapi import APIRouter, Depends, HTTPException, File, UploadFile, Form, status, Query, Request
from typing import List, Optional
import json
import os
from ..utils.url_helpers import make_full_media_url
from uuid import uuid4
from datetime import datetime
from pathlib import Path
import tempfile

router = APIRouter(prefix="/company", tags=["Company"])

# Import database dependencies
from sqlalchemy.orm import Session, joinedload
from .. import models, schemas, dependencies
from ..database import get_db
from datetime import datetime

# ─────────────────────────────────────────────────────────────
# Helper: Get Current Active Subscription + Max Offers/Reels Allowed
# ─────────────────────────────────────────────────────────────
def get_active_subscription_info(company_id: int, db: Session):
    now = datetime.utcnow()

    active_sub = db.query(models.CompanySubscription)\
        .filter(
            models.CompanySubscription.company_id == company_id,
            models.CompanySubscription.expires_at > now
        )\
        .order_by(models.CompanySubscription.expires_at.desc())\
        .first()

    if active_sub and active_sub.plan:
        return (
            active_sub.plan.max_offers,
            active_sub.plan.max_reels,
            active_sub.plan.name,
            active_sub.expires_at
        )
    else:
        return (5, 3, "Free Tier", None)  # Default: 5 offers, 3 reels


# ─────────────────────────────────────────────────────────────
# Helper: Enforce Offer Limit
# ─────────────────────────────────────────────────────────────
def enforce_offer_limit(company_id: int, db: Session):
    max_offers, max_reels, plan_name, expires_at = get_active_subscription_info(company_id, db)

    current_count = db.query(models.Offer)\
        .filter(models.Offer.company_id == company_id)\
        .count()

    if current_count >= max_offers:
        expiry_text = f" (expires {expires_at.strftime('%d %b %Y')})" if expires_at else ""
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Offer limit reached: {current_count}/{max_offers} ({plan_name}{expiry_text}). "
                   f"Upgrade your plan to post more offers."
        )

# ─────────────────────────────────────────────────────────────
# Helper: Enforce Reel Limit
# ─────────────────────────────────────────────────────────────
def enforce_reel_limit(company_id: int, db: Session):
    max_offers, max_reels, plan_name, expires_at = get_active_subscription_info(company_id, db)

    current_count = db.query(models.Reel)\
        .filter(models.Reel.company_id == company_id)\
        .count()

    if current_count >= max_reels:
        expiry_text = f" (expires {expires_at.strftime('%d %b %Y')})" if expires_at else ""
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Reel limit reached: {current_count}/{max_reels} ({plan_name}{expiry_text}). "
                   f"Upgrade your plan to post more reels."
        )

UPLOAD_DIR = Path("static/uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# ─────────────────────────────────────────────────────────────
# Helper: Upload file locally (you can replace with S3 later)
# ─────────────────────────────────────────────────────────────
async def upload_file_to_s3_or_local(file: UploadFile, subfolder: str = "offers") -> str:
    """
    Upload file to local storage with proper path handling
    Returns: URL path that can be accessed via HTTP
    """
    try:
        # Validate file
        if not file.filename:
            raise HTTPException(status_code=400, detail="No filename provided")
        
        # Get file extension safely
        filename = file.filename
        ext = Path(filename).suffix.lower()
        if not ext:
            ext = ".jpg"  # default extension
        
        # Generate unique filename
        unique_filename = f"{uuid4().hex}{ext}"
        
        # Create subfolder path
        subfolder_path = UPLOAD_DIR / subfolder
        subfolder_path.mkdir(parents=True, exist_ok=True)
        
        # Full file path
        file_path = subfolder_path / unique_filename
        
        # Save file
        content = await file.read()
        with open(file_path, "wb") as buffer:
            buffer.write(content)
        
        # Return URL path that works with FastAPI static files
        # Assuming you have static files mounted at /static
        return f"static/uploads/{subfolder}/{unique_filename}"
        
    except Exception as e:
        raise HTTPException(
            status_code=500, 
            detail=f"File upload failed: {str(e)}"
        )

# Also update the main poster upload in add_offer_with_hotspots
@router.post("/add-offer-with-hotspots")
async def add_offer_with_hotspots(
    title: str = Form(...),
    description: Optional[str] = Form(None),
    price: Optional[str] = Form(None),
    start_date: Optional[str] = Form(None),  # New field: start date/time of the offer
    expiry_date: str = Form(...),
    category_id: int = Form(...),
    subcategory_id: Optional[int] = Form(None),
    tags: Optional[str] = Form(None),  # New field: tags
    offer_link: Optional[str] = Form(None),  # New field: offer link
    hotspots: str = Form(...),
    main_poster: UploadFile = File(None),  # Make optional for backward compatibility
    main_posters: List[UploadFile] = File([]),  # New field: multiple main posters
    hotspot_images: List[UploadFile] = File([]),
    branch_ids: Optional[str] = Form(None),  # Accepts single ID or comma-separated IDs
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")

    # Handle branch assignments - single field for both single and multiple IDs
    assigned_branches = []
    branch_id_list = []
        
    # Parse branch_ids if provided
    if branch_ids is not None and branch_ids.strip():
        try:
            # Split by comma and convert to integers, removing duplicates
            branch_id_list = list(set([int(id.strip()) for id in branch_ids.split(',') if id.strip()]))
            if not branch_id_list:
                raise ValueError("No valid branch IDs found")
        except (ValueError, AttributeError):
            raise HTTPException(status_code=400, detail="Invalid branch_ids format. Must be comma-separated integers.")
            
        # Validate all branch IDs exist and belong to company
        branches = db.query(models.Branch).filter(
            models.Branch.id.in_(branch_id_list),
            models.Branch.company_id == company_id,
            models.Branch.is_active == True
        ).all()
            
        # Check if all requested branches were found
        found_branch_ids = {branch.id for branch in branches}
        requested_branch_ids = set(branch_id_list)
        missing_branches = requested_branch_ids - found_branch_ids
            
        if missing_branches:
            raise HTTPException(status_code=404, detail=f"Branches not found or do not belong to your company: {list(missing_branches)}")
            
        if not branches:
            raise HTTPException(status_code=404, detail="No valid branches found for your company")
                
        assigned_branches = branches
        
    # Parse dates before any branch logic
    try:
        expiry_dt = datetime.fromisoformat(expiry_date.replace("Z", "+00:00"))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid expiry_date format: {e}")
            
    # Handle start_date if provided
    start_dt = None
    if start_date:
        try:
            start_dt = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid start_date format: {e}")
        
    # Handle hotspots data
    try:
        hotspots_data = json.loads(hotspots)
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=400, detail=f"Invalid hotspots JSON: {e}")
            
    if not isinstance(hotspots_data, list):
        raise HTTPException(status_code=400, detail="hotspots must be a list")
        
    # Determine final branch assignment strategy
    # For company-wide offers: branch_id = None
    # For single branch offers: branch_id = branch.id
    # For multi-branch offers: create separate offer records for each branch
        
    # Check if this is a multi-branch offer
    if len(assigned_branches) > 1:
        # For multi-branch offers: create separate offer records for each selected branch
        # First, check if we have enough offer slots for all branches
        max_offers, max_reels, plan_name, expires_at = get_active_subscription_info(company_id, db)
        current_count = db.query(models.Offer).filter(models.Offer.company_id == company_id).count()
            
        if current_count + len(assigned_branches) > max_offers:
            # Calculate how many more offers we can create
            available_slots = max_offers - current_count
            expiry_text = f" (expires {expires_at.strftime('%d %b %Y')})" if expires_at else ""
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Offer limit exceeded: trying to create {len(assigned_branches)} offers but only {available_slots} slots available ({plan_name}{expiry_text}). "
                       f"Upgrade your plan to post more offers."
            )
            
        created_offers = []
                
        # Upload main poster once if provided
        main_poster_url = None
        if main_poster and main_poster.filename:
            main_poster_url = await upload_file_to_s3_or_local(main_poster, "offers")
                
        # Upload hotspot images once
        uploaded_hotspot_urls = []
        for img_file in hotspot_images:
            if img_file and img_file.filename:
                url = await upload_file_to_s3_or_local(img_file, "hotspots")
                uploaded_hotspot_urls.append(url)
                
        try:
            # Handle multiple main posters
            main_poster_urls = []
            if main_posters:
                for poster_file in main_posters:
                    if poster_file and poster_file.filename:
                        poster_url = await upload_file_to_s3_or_local(poster_file, "offers")
                        main_poster_urls.append(poster_url)
                
            # Create separate offer records for each selected branch
            for branch in assigned_branches:
                # Create offer for each branch
                new_offer = models.Offer(
                    company_id=company_id,
                    branch_id=branch.id,  # Each offer has its own branch_id
                    title=title,
                    description=description or None,
                    price=price or None,
                    start_date=start_dt,  # New field: start date
                    expiry_date=expiry_dt,
                    category_id=category_id,
                    subcategory_id=subcategory_id,
                    main_poster_url=main_poster_url,  # Keep for backward compatibility
                    tags=tags,  # New field: tags
                    offer_link=offer_link  # New field: offer link
                )
                db.add(new_offer)
                db.flush()  # Get the offer ID
                    
                # Create main posters if provided
                if main_poster_urls:
                    for idx, poster_url in enumerate(main_poster_urls):
                        main_poster_entry = models.OfferMainPoster(
                            offer_id=new_offer.id,
                            poster_url=poster_url,
                            order_index=idx
                        )
                        db.add(main_poster_entry)
                    
                # Also create a main poster entry for the single main_poster if provided and not already in the list
                if main_poster_url and not main_poster_urls:
                    main_poster_entry = models.OfferMainPoster(
                        offer_id=new_offer.id,
                        poster_url=main_poster_url,
                        order_index=0
                    )
                    db.add(main_poster_entry)
                    
                created_offers.append(new_offer)
                        
                # Create junction table entry for this specific offer-branch combination
                user_id = current_user.get("id")
                assignment = models.OfferBranchAssignment(
                    offer_id=new_offer.id,
                    branch_id=branch.id,
                    assigned_by=user_id
                )
                db.add(assignment)
                        
                # Process hotspots for this specific offer
                # Create a mapping of main poster order indices to their IDs for this specific offer
                main_poster_map = {}
                main_posters_db = db.query(models.OfferMainPoster).filter(
                    models.OfferMainPoster.offer_id == new_offer.id
                ).order_by(models.OfferMainPoster.order_index).all()
                    
                for mp in main_posters_db:
                    main_poster_map[mp.order_index] = mp.id
    
                for idx, h in enumerate(hotspots_data):
                    item_image_url = uploaded_hotspot_urls[idx] if idx < len(uploaded_hotspot_urls) else None
                            
                    shape = h.get("shape")
                    if shape not in ["rect", "circle", "poly"]:
                        raise HTTPException(status_code=400, detail=f"Invalid shape '{shape}'")
                            
                    coords = h.get("coords", [])
                    if not isinstance(coords, list) or len(coords) == 0:
                        raise HTTPException(status_code=400, detail="coords must be a non-empty list")
                            
                    # Basic validation: all values should be between 0 and 1
                    if any(not (0 <= c <= 1) for c in coords):
                        raise HTTPException(status_code=400, detail="Normalized coordinates must be between 0 and 1")
                            
                    image_width = h.get("image_width")
                    image_height = h.get("image_height")
                    if not isinstance(image_width, int) or not isinstance(image_height, int):
                        raise HTTPException(status_code=400, detail="image_width and image_height must be integers")
                        
                    # Fix: Make item_name optional instead of required
                    item_name = h.get("item_name", "").strip()
                    if not item_name:
                        # Skip this hotspot if item_name is not provided
                        continue
                            
                    # Store coords as comma-separated string (normalized values)
                    coords_str = ",".join(f"{c:.6f}" for c in coords)  # Keep precision
                        
                    # Determine which main poster this hotspot belongs to
                    main_poster_id = None
                    if hasattr(h, 'get'):  # If h is a dict-like object
                        main_poster_idx = h.get("main_poster_index", 0)  # Index of which main poster this hotspot belongs to
                        if main_poster_idx in main_poster_map:
                            main_poster_id = main_poster_map[main_poster_idx]
                        
                    hotspot = models.OfferHotspot(
                        offer_id=new_offer.id,
                        main_poster_id=main_poster_id,  # Associate with specific main poster if provided
                        shape=shape,
                        coords=coords_str,                    # ← Now stores 0–1 values
                        image_width=image_width,
                        image_height=image_height,
                        item_name=item_name,
                        item_price=h.get("item_price"),
                        item_description=h.get("item_description"),
                        item_image_url=item_image_url,
                        link=h.get("link")
                    )
                    db.add(hotspot)
                    
            # Commit all changes
            db.commit()
                    
            # Prepare response for multi-branch scenario
            branch_names = [branch.name for branch in assigned_branches]
            response_msg = f"Interactive offer created successfully for branches: {', '.join(branch_names)}!"
            offer_type = "multi_branch"
            branch_info = [
                {"id": branch.id, "name": branch.name} 
                for branch in assigned_branches
            ]
                    
            # Count assignments in database for verification
            assignment_count = db.query(models.OfferBranchAssignment).filter(
                models.OfferBranchAssignment.offer_id.in_([o.id for o in created_offers])
            ).count()
                    
            return {
                "msg": response_msg,
                "offer_ids": [o.id for o in created_offers],  # Return all created offer IDs
                "hotspots_added": len([h for h in hotspots_data if h.get("item_name", "").strip()]),  # Count only valid hotspots
                "main_poster": main_poster_url,
                "offer_type": offer_type,
                "branches": branch_info,
                "branch_assignments_created": assignment_count,
                "final_branch_id_in_offer_table": created_offers[0].branch_id  # First branch ID
            }
                    
        except Exception as e:
            db.rollback()
            raise HTTPException(status_code=500, detail=f"Failed to save offer: {str(e)}")
    else:
        # For single branch or company-wide offers: use original logic
        final_branch_id = None
        if assigned_branches:
            final_branch_id = assigned_branches[0].id
                
        enforce_offer_limit(company_id, db)
                
        # Handle main poster uploads
        main_poster_url = await upload_file_to_s3_or_local(main_poster, "offers") if main_poster and main_poster.filename else None
            
        # Handle multiple main posters
        main_poster_urls = []
        if main_posters:
            for poster_file in main_posters:
                if poster_file and poster_file.filename:
                    poster_url = await upload_file_to_s3_or_local(poster_file, "offers")
                    main_poster_urls.append(poster_url)
                
        # Create the offer first
        new_offer = models.Offer(
            company_id=company_id,
            branch_id=final_branch_id,  # None for multi-branch/company-wide, ID for single branch
            title=title,
            description=description or None,
            price=price or None,
            start_date=start_dt,  # New field: start date
            expiry_date=expiry_dt,
            category_id=category_id,
            subcategory_id=subcategory_id,
            main_poster_url=main_poster_url,  # Keep for backward compatibility
            tags=tags,  # New field: tags
            offer_link=offer_link  # New field: offer link
        )
        db.add(new_offer)
        db.flush()  # Get the offer ID
            
        # Create main posters if provided
        if main_poster_urls:
            for idx, poster_url in enumerate(main_poster_urls):
                main_poster_entry = models.OfferMainPoster(
                    offer_id=new_offer.id,
                    poster_url=poster_url,
                    order_index=idx
                )
                db.add(main_poster_entry)
            
        # Also create a main poster entry for the single main_poster if provided and not already in the list
        if main_poster_url and not main_poster_urls:
            main_poster_entry = models.OfferMainPoster(
                offer_id=new_offer.id,
                poster_url=main_poster_url,
                order_index=0
            )
            db.add(main_poster_entry)
                
        # Create junction table entries for ALL branch assignments (including single branch)
        # This ensures consistent tracking regardless of assignment type
        if assigned_branches:
            user_id = current_user.get("id")
            for branch in assigned_branches:
                assignment = models.OfferBranchAssignment(
                    offer_id=new_offer.id,
                    branch_id=branch.id,
                    assigned_by=user_id
                )
                db.add(assignment)
                
        uploaded_hotspot_urls = []
        for img_file in hotspot_images:
            if img_file and img_file.filename:
                url = await upload_file_to_s3_or_local(img_file, "hotspots")
                uploaded_hotspot_urls.append(url)
                
        # Process each hotspot – now expecting NORMALIZED coords (0.0 to 1.0)
        # First, we need to flush the transaction to get the main poster IDs
        db.flush()
            
        # Create a mapping of main poster order indices to their IDs
        main_poster_map = {}
        main_posters_db = db.query(models.OfferMainPoster).filter(
            models.OfferMainPoster.offer_id == new_offer.id
        ).order_by(models.OfferMainPoster.order_index).all()
            
        for mp in main_posters_db:
            main_poster_map[mp.order_index] = mp.id
    
        for idx, h in enumerate(hotspots_data):
            item_image_url = uploaded_hotspot_urls[idx] if idx < len(uploaded_hotspot_urls) else None
                    
            shape = h.get("shape")
            if shape not in ["rect", "circle", "poly"]:
                raise HTTPException(status_code=400, detail=f"Invalid shape '{shape}'")
                    
            coords = h.get("coords", [])
            if not isinstance(coords, list) or len(coords) == 0:
                raise HTTPException(status_code=400, detail="coords must be a non-empty list")
                    
            # Basic validation: all values should be between 0 and 1
            if any(not (0 <= c <= 1) for c in coords):
                raise HTTPException(status_code=400, detail="Normalized coordinates must be between 0 and 1")
                    
            image_width = h.get("image_width")
            image_height = h.get("image_height")
            if not isinstance(image_width, int) or not isinstance(image_height, int):
                raise HTTPException(status_code=400, detail="image_width and image_height must be integers")
                
            # Fix: Make item_name optional instead of required
            item_name = h.get("item_name", "").strip()
            if not item_name:
                # Skip this hotspot if item_name is not provided
                continue
                    
            # Store coords as comma-separated string (normalized values)
            coords_str = ",".join(f"{c:.6f}" for c in coords)  # Keep precision
                
            # Determine which main poster this hotspot belongs to
            main_poster_id = None
            if hasattr(h, 'get'):  # If h is a dict-like object
                main_poster_idx = h.get("main_poster_index", 0)  # Index of which main poster this hotspot belongs to
                if main_poster_idx in main_poster_map:
                    main_poster_id = main_poster_map[main_poster_idx]
                
            hotspot = models.OfferHotspot(
                offer_id=new_offer.id,
                main_poster_id=main_poster_id,  # Associate with specific main poster if provided
                shape=shape,
                coords=coords_str,                    # ← Now stores 0–1 values
                image_width=image_width,
                image_height=image_height,
                item_name=item_name,
                item_price=h.get("item_price"),
                item_description=h.get("item_description"),
                item_image_url=item_image_url,
                link=h.get("link")
            )
            db.add(hotspot)
                
        # Commit all changes
        try:
            db.commit()
            db.refresh(new_offer)
        except Exception as e:
            db.rollback()
            raise HTTPException(status_code=500, detail=f"Failed to save offer: {str(e)}")
    
    # Prepare response based on assignment type
    if len(assigned_branches) == 0:
        # Company-wide offer (no branches specified)
        response_msg = "Interactive offer created successfully!"
        offer_type = "company"
        branch_info = None
            
        # Count assignments in database for verification
        assignment_count = db.query(models.OfferBranchAssignment).filter(
            models.OfferBranchAssignment.offer_id == new_offer.id
        ).count()
            
        return {
            "msg": response_msg,
            "offer_id": new_offer.id,
            "hotspots_added": len([h for h in hotspots_data if h.get("item_name", "").strip()]),  # Count only valid hotspots
            "main_poster": main_poster_url,
            "offer_type": offer_type,
            "branches": branch_info,
            "branch_assignments_created": assignment_count,  # Debug info
            "final_branch_id_in_offer_table": final_branch_id  # Debug info
        }
    elif len(assigned_branches) == 1:
        # Single branch offer
        branch = assigned_branches[0]
        response_msg = f"Interactive offer created successfully for branch {branch.name}!"
        offer_type = "branch"
        branch_info = {"id": branch.id, "name": branch.name}
            
        # Count assignments in database for verification
        assignment_count = db.query(models.OfferBranchAssignment).filter(
            models.OfferBranchAssignment.offer_id == new_offer.id
        ).count()
            
        return {
            "msg": response_msg,
            "offer_id": new_offer.id,
            "hotspots_added": len([h for h in hotspots_data if h.get("item_name", "").strip()]),  # Count only valid hotspots
            "main_poster": main_poster_url,
            "offer_type": offer_type,
            "branches": branch_info,
            "branch_assignments_created": assignment_count,  # Debug info
            "final_branch_id_in_offer_table": final_branch_id  # Debug info
        }
    else:
        # Multi-branch offer - already handled in the creation logic
        # This section should not be reached since multi-branch creates separate offers
        # and returns early from the creation logic
        pass
    # Prepare response based on assignment type
    if len(assigned_branches) == 0:
        # Company-wide offer (no branches specified)
        response_msg = "Interactive offer created successfully!"
        offer_type = "company"
        branch_info = None
        
        # Count assignments in database for verification
        assignment_count = db.query(models.OfferBranchAssignment).filter(
            models.OfferBranchAssignment.offer_id == new_offer.id
        ).count()
        
        return {
            "msg": response_msg,
            "offer_id": new_offer.id,
            "hotspots_added": len(hotspots_data),
            "main_poster": main_poster_url,
            "offer_type": offer_type,
            "branches": branch_info,
            "branch_assignments_created": assignment_count,  # Debug info
            "final_branch_id_in_offer_table": final_branch_id  # Debug info
        }
    elif len(assigned_branches) == 1:
        # Single branch offer
        branch = assigned_branches[0]
        response_msg = f"Interactive offer created successfully for branch {branch.name}!"
        offer_type = "branch"
        branch_info = {"id": branch.id, "name": branch.name}
        
        # Count assignments in database for verification
        assignment_count = db.query(models.OfferBranchAssignment).filter(
            models.OfferBranchAssignment.offer_id == new_offer.id
        ).count()
        
        return {
            "msg": response_msg,
            "offer_id": new_offer.id,
            "hotspots_added": len(hotspots_data),
            "main_poster": main_poster_url,
            "offer_type": offer_type,
            "branches": branch_info,
            "branch_assignments_created": assignment_count,  # Debug info
            "final_branch_id_in_offer_table": final_branch_id  # Debug info
        }
    else:
        # Multi-branch offer - already handled in the creation logic
        # This section should not be reached since multi-branch creates separate offers
        # and returns early from the creation logic
        pass
# ─────────────────────────────────────────────────────────────
# Get Current Subscription Status
# ─────────────────────────────────────────────────────────────
@router.get("/subscription/status")
def get_my_subscription_status(
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")

    max_offers, max_reels, plan_name, expires_at = get_active_subscription_info(company_id, db)
    
    offer_count = db.query(models.Offer).filter(models.Offer.company_id == company_id).count()
    reel_count = db.query(models.Reel).filter(models.Reel.company_id == company_id).count()

    return {
        "plan_name": plan_name,
        "max_offers": max_offers,
        "offers_used": offer_count,
        "offers_remaining": max_offers - offer_count,
        "max_reels": max_reels,
        "reels_used": reel_count,
        "reels_remaining": max_reels - reel_count,
        "expires_at": expires_at.isoformat() if expires_at else None,
        "is_active": expires_at is not None
    }


# ─────────────────────────────────────────────────────────────
# Get Single Offer Detail
# ─────────────────────────────────────────────────────────────
@router.get("/offer/{offer_id}", response_model=schemas.OfferDetailResponse)
def get_company_offer(
    offer_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    company_id = current_user.get("company_id")

    offer = db.query(models.Offer)\
        .options(joinedload(models.Offer.images), joinedload(models.Offer.zones))\
        .filter(models.Offer.id == offer_id, models.Offer.company_id == company_id)\
        .first()   # ← Only one .first() — fixed!

    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")

    return schemas.OfferDetailResponse.from_orm_with_images(offer)


# ─────────────────────────────────────────────────────────────
# List My Offers
# ─────────────────────────────────────────────────────────────
@router.get("/my-offers")
def get_my_offers(
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    company_id = current_user.get("company_id")
    offers = db.query(models.Offer)\
        .filter(models.Offer.company_id == company_id)\
        .order_by(models.Offer.created_at.desc())\
        .all()

    return [
        {
            "id": o.id,
            "title": o.title,
            "price": o.price,
            "expiry_date": o.expiry_date.isoformat(),
            "main_poster_url": o.main_poster_url,
            "total_images": len(o.images),
            "total_hotspots": len(o.zones)
        }
        for o in offers
    ]

# ─────────────────────────────────────────────────────────────
# GET All Categories with Subcategories (Perfect for Mobile App)
# ─────────────────────────────────────────────────────────────
# @router.get("/categories")
# def get_categories_for_offers(db: Session = Depends(get_db)):
#     """
#     Returns ALL categories (parents + subcategories) in a flat list.
#     Each item is a dict with 'id', 'name', and 'parent_id' (null for parents).
#     This flat structure matches the Flutter app's expectation:
#     - Parents: parent_id == null
#     - Subcategories: parent_id == parent category's id
#     Used in mobile app for category/subcategory dropdowns when adding/editing offers.
#     """
#     # Fetch all parent categories with their subcategories pre-loaded
#     parent_categories = (
#         db.query(models.Category)
#         .options(joinedload(models.Category.subcategories))
#         .order_by(models.Category.name)
#         .all()
#     )

#     # Build flat list
#     flat_categories: List[Dict[str, Any]] = []

#     for parent in parent_categories:
#         # Add parent category with parent_id: None
#         flat_categories.append({
#             "id": parent.id,
#             "name": parent.name,
#             "image_url": parent.image_url,
#             "parent_id": None,
#         })

#         # Add each subcategory with parent_id set to parent's id
#         for subcategory in parent.subcategories:
#             flat_categories.append({
#                 "id": subcategory.id,
#                 "name": subcategory.name,
#                 "image_url": subcategory.image_url,
#                 "parent_id": parent.id,
#             })

#     # Optional: sort the entire flat list by name (or keep hierarchical order)
#     # flat_categories.sort(key=lambda x: x["name"])

#     return flat_categories

# ─────────────────────────────────────────────────────────────
# GET Only Active Categories & Subcategories (Recommended for production)
# ─────────────────────────────────────────────────────────────
@router.get("/categories/active")
def get_active_categories_for_offers(db: Session = Depends(get_db)):
    """
    Get all active categories with their subcategories and images.
    Same as /categories but returns structured data with images.
    """
    categories = db.query(models.Category)\
        .options(joinedload(models.Category.subcategories))\
        .order_by(models.Category.name)\
        .all()
    
    # Convert to structured response with images
    result = []
    for cat in categories:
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


# GET Categories Hierarchical Structure (Perfect for Mobile App Dropdown)
# ─────────────────────────────────────────────────────────────
@router.get("/categories")
def get_categories_hierarchical(db: Session = Depends(get_db)):
    """
    Returns categories in a hierarchical structure perfect for mobile app dropdowns.
    Each category contains its subcategories, allowing the mobile app to:
    - Show top-level categories in first dropdown
    - Show subcategories when a category is selected
    This provides a clear parent-child relationship for intuitive navigation.
    """
    categories = db.query(models.Category)\
        .options(joinedload(models.Category.subcategories))\
        .order_by(models.Category.name)\
        .all()
    
    # Convert to hierarchical response structure
    result = []
    for cat in categories:
        result.append({
            "id": cat.id,
            "name": cat.name,
            "image_url": cat.image_url,
            "subcategories": [
                {
                    "id": sub.id, 
                    "name": sub.name, 
                    "image_url": sub.image_url,
                    "category_id": cat.id  # Reference back to parent category
                }
                for sub in cat.subcategories
            ],
            "subcategories_count": len(cat.subcategories)  # Number of subcategories
        })
    
    return result

@router.get("/profile")
def get_company_profile(
    request: Request = None,  # Add Request parameter for URL building
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    """
    Get the authenticated company's profile (location, logo_url, description, etc.)
    Include subscription details and usage stats.
    Returns full absolute URLs for company logos.
    """
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")

    company = db.query(models.Company).filter(models.Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    # Fetch active subscription
    subscription = db.query(models.CompanySubscription)\
        .options(joinedload(models.CompanySubscription.plan))\
        .filter(models.CompanySubscription.company_id == company_id)\
        .order_by(models.CompanySubscription.expires_at.desc())\
        .first()
    
    # Calculate Usage
    used_offers = db.query(models.Offer).filter(models.Offer.company_id == company_id).count()
    used_reels = db.query(models.Reel).filter(models.Reel.company_id == company_id).count()
    used_branches = db.query(models.Branch).filter(models.Branch.company_id == company_id).count()
    
    # Defaults (Free Tier or No Plan)
    plan_name = "Free/No Plan"
    is_active = False
    expires_at = None
    max_offers = 0
    max_reels = 0
    max_branches = 0
    
    if subscription:
        # Determine strict active status
        is_active = subscription.expires_at > datetime.now(subscription.expires_at.tzinfo) if subscription.expires_at.tzinfo else subscription.expires_at > datetime.utcnow()
        expires_at = subscription.expires_at
        
        # Get Plan Details
        plan = subscription.plan
        plan_name = plan.name if plan else "Unknown Plan"
        
        # Calculate Limits (Subscription Override > Plan Default > System Default)
        max_offers = subscription.max_offers if subscription.max_offers is not None else (plan.max_offers if plan else 5)
        max_reels = subscription.max_reels if subscription.max_reels is not None else (plan.max_reels if plan else 3)
        max_branches = subscription.max_branches if subscription.max_branches is not None else (plan.max_branches if plan else 1)
    
    # Calculate Remaining (ensure non-negative)
    remaining_offers = max(0, max_offers - used_offers)
    remaining_reels = max(0, max_reels - used_reels)
    remaining_branches = max(0, max_branches - used_branches)

    # Convert logo URL to full URL if request is available
    logo_url = company.logo_url
    if request and logo_url:
        logo_url = make_full_media_url(request, logo_url)
    
    # Construct Response
    # Convert company model to dict first to avoid relationship loading issues if any
    company_data = {
        "id": company.id,
        "name": company.name,
        "location": company.location,
        "country": company.country,
        "description": company.description,
        "business_category": company.business_category,
        "contact_person": company.contact_person,
        "trade_license": company.trade_license,
        "logo_url": logo_url  # Use the converted URL
    }

    return {
        **company_data,
        "subscription": {
            "plan_name": plan_name,
            "is_active": is_active,
            "expires_at": expires_at,
            "max_offers": max_offers,
            "used_offers": used_offers,
            "remaining_offers": remaining_offers,
            "max_reels": max_reels,
            "used_reels": used_reels,
            "remaining_reels": remaining_reels,
            "max_branches": max_branches,
            "used_branches": used_branches,
            "remaining_branches": remaining_branches
        }
    }


@router.put("/profile")
def update_company_profile(
    name: Optional[str] = Form(None),
    location: Optional[str] = Form(None),
    country: Optional[str] = Form(None),
    country_id: Optional[int] = Form(None),
    city_id: Optional[int] = Form(None),
    description: Optional[str] = Form(None),
    business_category: Optional[str] = Form(None),
    contact_person: Optional[str] = Form(None),
    file: UploadFile = File(None),  # Logo
    trade_license_file: UploadFile = File(None),
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    """
    Update the authenticated company's profile details, logo, and trade license.
    """
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")

    # Get company record
    company = db.query(models.Company).filter(models.Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    
    # Update text fields if provided
    if name is not None and name != company.name:
        # Check for name uniqueness
        existing_name = db.query(models.Company).filter(
            models.Company.name == name,
            models.Company.id != company_id
        ).first()
        if existing_name:
            raise HTTPException(status_code=400, detail="Company name already taken")
        company.name = name
        
    if location is not None:
        company.location = location
    if country is not None:
        company.country = country
    if country_id is not None:
        # Verify country exists
        country_obj = db.query(models.Country).filter(models.Country.id == country_id).first()
        if not country_obj:
            raise HTTPException(status_code=400, detail="Invalid country ID")
        company.country_id = country_id
    if city_id is not None:
        # Verify city exists and belongs to the specified country
        city_obj = db.query(models.City).filter(models.City.id == city_id).first()
        if not city_obj:
            raise HTTPException(status_code=400, detail="Invalid city ID")
        if country_id and city_obj.country_id != country_id:
            raise HTTPException(status_code=400, detail="City does not belong to the specified country")
        company.city_id = city_id
    if description is not None:
        company.description = description
    if business_category is not None:
        company.business_category = business_category
    if contact_person is not None:
        company.contact_person = contact_person
    
    # Create uploads directory if it doesn't exist
    uploads_dir = Path("uploads")
    uploads_dir.mkdir(exist_ok=True)

    # Update Logo if file is provided
    if file:
        # Validate file type
        allowed_extensions = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
        file_extension = Path(file.filename).suffix.lower()
        if file_extension not in allowed_extensions:
            raise HTTPException(status_code=400, detail="Invalid logo file type. Allowed: jpg, jpeg, png, gif, webp")
        
        # Validate file size (max 5MB)
        contents = file.file.read()
        if len(contents) > 5 * 1024 * 1024:  # 5MB in bytes
            raise HTTPException(status_code=400, detail="Logo file too large. Maximum size: 5MB")
        file.file.seek(0)  # Reset file pointer
        
        # Generate unique filename
        unique_filename = f"company_logo_{company_id}_{uuid4().hex}{file_extension}"
        file_path = uploads_dir / unique_filename
        
        # Save the file
        with open(file_path, "wb") as buffer:
            buffer.write(contents)
        
        # Update company logo URL
        old_logo = company.logo_url
        company.logo_url = f"/uploads/{unique_filename}"
        
        # Delete old logo file if it exists
        if old_logo and old_logo.startswith("/uploads/"):
            old_file_path = Path(".") / old_logo.lstrip("/")
            if old_file_path.exists():
                try:
                    old_file_path.unlink()
                except OSError:
                    pass  # Don't fail if old file can't be deleted

    # Update Trade License if file is provided
    if trade_license_file:
        # Validate file type (allow images and pdfs)
        allowed_tl_extensions = {".jpg", ".jpeg", ".png", ".pdf", ".webp"}
        tl_extension = Path(trade_license_file.filename).suffix.lower()
        if tl_extension not in allowed_tl_extensions:
            raise HTTPException(status_code=400, detail="Invalid trade license file type. Allowed: jpg, jpeg, png, pdf, webp")

        # Validate file size (max 5MB)
        contents = trade_license_file.file.read()
        if len(contents) > 5 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Trade license file too large. Maximum size: 5MB")
        trade_license_file.file.seek(0)
        
        # Generate unique filename
        unique_tl_filename = f"trade_license_{company_id}_{uuid4().hex}{tl_extension}"
        tl_path = uploads_dir / unique_tl_filename
        
        # Save the file
        with open(tl_path, "wb") as buffer:
            buffer.write(contents)
            
        # Update trade license URL
        old_tl = company.trade_license
        company.trade_license = f"/uploads/{unique_tl_filename}"
        
        # Delete old file
        if old_tl and old_tl.startswith("/uploads/"):
            old_tl_path = Path(".") / old_tl.lstrip("/")
            if old_tl_path.exists():
                try:
                    old_tl_path.unlink()
                except OSError:
                    pass

    db.commit()
    db.refresh(company)
    
    return {
        "msg": "Company profile updated successfully",
        "company": company
    }

# app/routers/company.py

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload
from typing import List
from .. import models, schemas, dependencies

# ─────────────────────────────────────────────────────────────
# Helper function to convert SQLAlchemy objects to dicts
# ─────────────────────────────────────────────────────────────
def offer_to_dict(offer: models.Offer) -> dict:
    """Convert Offer ORM object to dictionary with hotspots"""
    # Convert hotspots to new format
    hotspots_data = []
    for hotspot in offer.zones:
        coords_list = [float(x) for x in hotspot.coords.split(",")] if hotspot.coords else []
        # For backward compatibility, we'll convert the new format to the old format for rectangles
        if hotspot.shape == "rect" and len(coords_list) >= 4:
            hotspots_data.append({
                "id": hotspot.id,
                "x": coords_list[0],
                "y": coords_list[1],
                "width": coords_list[2],
                "height": coords_list[3],
                "item_name": hotspot.item_name,
                "item_price": hotspot.item_price,
                "item_image_url": hotspot.item_image_url,
                "item_description": hotspot.item_description,
                "main_poster_id": hotspot.main_poster_id  # Add main poster association
            })
        else:
            # For other shapes, we'll include the new format
            hotspots_data.append({
                "id": hotspot.id,
                "shape": hotspot.shape,
                "coords": coords_list,
                "image_width": hotspot.image_width,
                "image_height": hotspot.image_height,
                "item_name": hotspot.item_name,
                "item_price": hotspot.item_price,
                "item_image_url": hotspot.item_image_url,
                "item_description": hotspot.item_description,
                "main_poster_id": hotspot.main_poster_id  # Add main poster association
            })
    
    # Convert main posters to response format
    main_posters_data = []
    for poster in offer.main_posters:
        main_posters_data.append({
            "id": poster.id,
            "poster_url": poster.poster_url,
            "order_index": poster.order_index
        })
    
    return {
        "id": offer.id,
        "title": offer.title,
        "description": offer.description,
        "price": offer.price,
        "start_date": offer.start_date.isoformat() if offer.start_date and hasattr(offer.start_date, 'isoformat') else offer.start_date,
        "expiry_date": offer.expiry_date.isoformat() if hasattr(offer.expiry_date, 'isoformat') else offer.expiry_date,
        "main_poster_url": offer.main_poster_url or "",
        "tags": offer.tags,
        "offer_link": offer.offer_link,
        "main_posters": main_posters_data,
        "category_id": int(offer.category_id) if offer.category_id is not None else None,
        "subcategory_id": int(offer.subcategory_id) if offer.subcategory_id is not None else None,
        "company": {
            "id": offer.company.id,
            "name": offer.company.name,
            "location": offer.company.location,
            "logo_url": offer.company.logo_url
        } if offer.company else None,
        "hotspots": hotspots_data,
        # Force add even if null
        "category_id_force": offer.category_id,
        "subcategory_id_force": offer.subcategory_id
    }

# ─────────────────────────────────────────────────────────────
# GET Interactive Offers List (with preview)
# ─────────────────────────────────────────────────────────────
@router.get("/interactive-offers")
def get_interactive_offers(
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    """
    Get list of all interactive offers created by the company.
    Each offer includes its hotspots for interactive display.
    """
    company_id = current_user.get("company_id")
    
    # Query company-wide offers (not assigned to any specific branch)
    # These are offers where branch_id is NULL and not linked to any specific branches
    # Include offers with either main_poster_url or entries in offer_main_posters table
    offers = db.query(models.Offer)\
        .options(
            joinedload(models.Offer.company),
            joinedload(models.Offer.zones),  # This loads the hotspots
            joinedload(models.Offer.main_posters)  # Load multiple main posters
        )\
        .filter(
            models.Offer.company_id == company_id,
            models.Offer.branch_id.is_(None)  # Only company-wide offers (not assigned to specific branches)
        )\
        .filter(
            db.query(models.OfferMainPoster)
            .filter(models.OfferMainPoster.offer_id == models.Offer.id)
            .exists() | models.Offer.main_poster_url.isnot(None)
        )\
        .order_by(models.Offer.created_at.desc())\
        .offset(skip)\
        .limit(limit)\
        .all()
    
    # Convert to response format
    response = []
    for offer in offers:
        # Only include offers that have hotspots (interactive offers)
        # Check if offer has zones (hotspots) and either has main_poster_url or main_posters
        # If an offer has main posters but no hotspots, it's still an interactive offer that can be shown
        has_hotspots = bool(offer.zones) if offer.zones else False
        has_posters = bool(offer.main_poster_url) or bool(offer.main_posters)
        
        if has_posters:  # Changed from: if offer.zones and (offer.main_poster_url or offer.main_posters):
            offer_dict = offer_to_dict(offer)
            response.append(offer_dict)
    
    return response


# ─────────────────────────────────────────────────────────────
# GET Single Interactive Offer with Hotspots (for tapping)
# ─────────────────────────────────────────────────────────────
@router.get("/interactive-offer/{offer_id}")
def get_interactive_offer(
    offer_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    """
    Get interactive offer details with all hotspots.
    Company can view their own interactive offers.
    """
    company_id = current_user.get("company_id")
    
    # Verify offer exists and belongs to company
    offer = db.query(models.Offer)\
        .options(
            joinedload(models.Offer.images),
            joinedload(models.Offer.main_posters)  # Load main posters
        )\
        .filter(
            models.Offer.id == offer_id,
            models.Offer.company_id == company_id
        )\
        .first()
    
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")
    
    # Convert hotspots to response format
    hotspots_data = []
    for z in offer.zones:
        coords_list = [float(x) for x in z.coords.split(",")] if z.coords else []
        hotspots_data.append({
            "id": z.id,
            "shape": z.shape,
            "coords": coords_list,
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

    # Build response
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
        "main_posters": main_posters_data,
        "category_id": offer.category_id,
        "subcategory_id": offer.subcategory_id,
        # Hotspots: clickable areas on main poster
        "hotspots": hotspots_data,
        # Secondary images
        "images": [{"id": i.id, "url": i.image_url} for i in offer.images]
    }


# ─────────────────────────────────────────────────────────────
# GET Hotspot Details by Coordinates (when user taps on image)
# ─────────────────────────────────────────────────────────────
@router.get("/interactive-offer/{offer_id}/hotspot-at")
def get_hotspot_at_coordinates(
    offer_id: int,
    x: float,
    y: float,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):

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
            tolerance = 10 # Increased tolerance for better detection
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


# # ─────────────────────────────────────────────────────────────
# # GET All Hotspots for an Offer (Simplified)
# # ─────────────────────────────────────────────────────────────
@router.get("/interactive-offer/{offer_id}/hotspots")
def get_all_hotspots_for_offer(
    offer_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    company_id = current_user.get("company_id")
    
    # Verify offer exists and belongs to company
    offer = db.query(models.Offer)\
        .filter(
            models.Offer.id == offer_id,
            models.Offer.company_id == company_id
        )\
        .first()
    
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")
    
    # Get all hotspots for this offer
    hotspots = db.query(models.OfferHotspot)\
        .filter(models.OfferHotspot.offer_id == offer_id)\
        .order_by(models.OfferHotspot.id)\
        .all()
    
    # Convert coords string back to list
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
            "link": hotspot.link,
            "main_poster_id": hotspot.main_poster_id  # Add main poster association
        })
    
    return result


# ─────────────────────────────────────────────────────────────
# BRANCH-SPECIFIC ADD OFFER WITH HOTSPOTS (Similar to company's add_offer_with_hotspots)
# ─────────────────────────────────────────────────────────────
# @router.post("/branches/{branch_id}/add-offer-with-hotspots")
# async def add_branch_offer_with_hotspots(
#     branch_id: int,
#     title: str = Form(...),
#     description: Optional[str] = Form(None),
#     price: Optional[str] = Form(None),
#     expiry_date: str = Form(...),
#     category_id: int = Form(...),
#     subcategory_id: Optional[int] = Form(None),
#     hotspots: str = Form(...),
#     main_poster: UploadFile = File(...),
#     hotspot_images: List[UploadFile] = File([]),
#     db: Session = Depends(get_db),
#     current_user = Depends(dependencies.require_company)
# ):
#     company_id = current_user.get("company_id")
#     if not company_id:
#         raise HTTPException(status_code=401, detail="Invalid token")

#     # Verify that the branch belongs to the current company
#     branch = db.query(models.Branch).filter(
#         models.Branch.id == branch_id,
#         models.Branch.company_id == company_id
#     ).first()
    
#     if not branch:
#         raise HTTPException(status_code=404, detail="Branch not found or does not belong to your company")

#     # Enforce offer limit based on company subscription
#     enforce_offer_limit(company_id, db)

#     try:
#         expiry_dt = datetime.fromisoformat(expiry_date.replace("Z", "+00:00"))
#     except Exception as e:
#         raise HTTPException(status_code=400, detail=f"Invalid expiry_date format: {e}")

#     try:
#         hotspots_data = json.loads(hotspots)
#     except json.JSONDecodeError as e:
#         raise HTTPException(status_code=400, detail=f"Invalid hotspots JSON: {e}")

#     if not isinstance(hotspots_data, list):
#         raise HTTPException(status_code=400, detail="hotspots must be a list")

#     main_poster_url = await upload_file_to_s3_or_local(main_poster, "offers")
    
#     new_offer = models.Offer(
#         company_id=company_id,
#         branch_id=branch_id,  # Link to specific branch
#         title=title,
#         description=description or None,
#         price=price or None,
#         expiry_date=expiry_dt,
#         category_id=category_id,
#         subcategory_id=subcategory_id,
#         main_poster_url=main_poster_url
#     )
#     db.add(new_offer)
#     db.flush()

#     uploaded_hotspot_urls = []
#     for img_file in hotspot_images:
#         if img_file and img_file.filename:
#             url = await upload_file_to_s3_or_local(img_file, "hotspots")
#             uploaded_hotspot_urls.append(url)

#     # Process each hotspot – now expecting NORMALIZED coords (0.0 to 1.0)
#     for idx, h in enumerate(hotspots_data):
#         item_image_url = uploaded_hotspot_urls[idx] if idx < len(uploaded_hotspot_urls) else None

#         shape = h.get("shape")
#         if shape not in ["rect", "circle", "poly"]:
#             raise HTTPException(status_code=400, detail=f"Invalid shape '{shape}'")

#         coords = h.get("coords", [])
#         if not isinstance(coords, list) or len(coords) == 0:
#             raise HTTPException(status_code=400, detail="coords must be a non-empty list")

#         # Basic validation: all values should be between 0 and 1
#         if any(not (0 <= c <= 1) for c in coords):
#             raise HTTPException(status_code=400, detail="Normalized coordinates must be between 0 and 1")

#         image_width = h.get("image_width")
#         image_height = h.get("image_height")
#         if not isinstance(image_width, int) or not isinstance(image_height, int):
#             raise HTTPException(status_code=400, detail="image_width and image_height must be integers")

#         if "item_name" not in h or not h["item_name"].strip():
#             raise HTTPException(status_code=400, detail="item_name is required")

#         # Store coords as comma-separated string (normalized values)
#         coords_str = ",".join(f"{c:.6f}" for c in coords)  # Keep precision

#         hotspot = models.OfferHotspot(
#             offer_id=new_offer.id,
#             shape=shape,
#             coords=coords_str,                    # ← Now stores 0–1 values
#             image_width=image_width,
#             image_height=image_height,
#             item_name=h["item_name"],
#             item_price=h.get("item_price"),
#             item_description=h.get("item_description"),
#             item_image_url=item_image_url,
#             link=h.get("link")
#         )
#         db.add(hotspot)

#     db.commit()
#     db.refresh(new_offer)

#     return {
#         "msg": "Interactive branch offer created successfully!",
#         "offer_id": new_offer.id,
#         "hotspots_added": len(hotspots_data),
#         "main_poster": main_poster_url,
#         "branch_id": branch_id
#     }


# ─────────────────────────────────────────────────────────────
# GET Interactive Branch Offers (similar to company's interactive offers)
# ─────────────────────────────────────────────────────────────
@router.get("/branches/{branch_id}/interactive-offers")
def get_branch_interactive_offers(
    branch_id: int,
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    """
    Get list of all interactive offers created for a specific branch.
    Each offer includes its hotspots for interactive display.
    """
    company_id = current_user.get("company_id")
    
    # Verify branch belongs to company
    branch = db.query(models.Branch).filter(
        models.Branch.id == branch_id,
        models.Branch.company_id == company_id
    ).first()
    
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found or does not belong to your company")
    
    # Query offers with hotspots, company info, and branch info
    # Include both single-branch offers (stored in offer.branch_id) and multi-branch offers (stored in offer_branch_assignment)
    offers = db.query(models.Offer)\
        .options(
            joinedload(models.Offer.company),
            joinedload(models.Offer.zones),  # This loads the hotspots
            joinedload(models.Offer.branch),  # This loads the branch info
            joinedload(models.Offer.main_posters)  # Load main posters for the offer_to_dict function
        )\
        .outerjoin(models.OfferBranchAssignment)\
        .filter(
            models.Offer.company_id == company_id,  # Ensure it belongs to the current company
            (
                (models.Offer.branch_id == branch_id) |  # Single branch offers (direct branch assignment)
                (models.OfferBranchAssignment.branch_id == branch_id)  # Multi-branch offers (through assignment table)
            )
        )\
        .order_by(models.Offer.created_at.desc())\
        .offset(skip)\
        .limit(limit)\
        .all()
    
    # Convert to response format
    response = []
    for offer in offers:
        # Only include offers that have hotspots (interactive offers)
        # Check if offer has zones (hotspots) and either has main_poster_url or main_posters
        # If an offer has main posters but no hotspots, it's still an interactive offer that can be shown
        has_hotspots = bool(offer.zones) if offer.zones else False
        has_posters = bool(offer.main_poster_url) or bool(offer.main_posters)
        
        if has_posters:  # Changed from: if offer.zones and (offer.main_poster_url or offer.main_posters):
            offer_dict = offer_to_dict(offer)
            # Add branch information
            if offer.branch:
                offer_dict["branch_info"] = {
                    "id": offer.branch.id,
                    "name": offer.branch.name,
                    "address": offer.branch.address
                }
            response.append(offer_dict)
    
    return response


# ─────────────────────────────────────────────────────────────
# GET Single Branch Interactive Offer with Hotspots
# ─────────────────────────────────────────────────────────────
@router.get("/branches/{branch_id}/interactive-offer/{offer_id}")
def get_branch_interactive_offer(
    branch_id: int,
    offer_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    """
    Get interactive branch offer details with all hotspots.
    Company can view their own branch interactive offers.
    """
    company_id = current_user.get("company_id")
    
    # Verify branch belongs to company
    branch = db.query(models.Branch).filter(
        models.Branch.id == branch_id,
        models.Branch.company_id == company_id
    ).first()
    
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found or does not belong to your company")
    
    # Verify offer exists and belongs to branch
    # Check both single-branch offers (stored in offer.branch_id) and multi-branch offers (stored in offer_branch_assignment)
    offer = db.query(models.Offer)
    offer = offer.options(joinedload(models.Offer.branch))  # Load branch info
    offer = offer.outerjoin(models.OfferBranchAssignment)
    offer = offer.filter(
        models.Offer.id == offer_id,
        models.Offer.company_id == company_id,  # Ensure it belongs to current company
        (
            (models.Offer.branch_id == branch_id) |  # Single branch offers
            (models.OfferBranchAssignment.branch_id == branch_id)  # Multi-branch offers
        )
    )
    offer = offer.first()
    
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")
    
    # Convert hotspots to response format
    hotspots_data = []
    for z in offer.zones:
        coords_list = [float(x) for x in z.coords.split(",")] if z.coords else []
        hotspots_data.append({
            "id": z.id,
            "shape": z.shape,
            "coords": coords_list,
            "image_width": z.image_width,
            "image_height": z.image_height,
            "item_name": z.item_name,
            "item_price": z.item_price,
            "item_image_url": z.item_image_url,
            "item_description": z.item_description,
            "link": z.link,
            "main_poster_id": z.main_poster_id  # Add main poster association
        })
    
    # Build response
    response_data = {
        "id": offer.id,
        "title": offer.title,
        "description": offer.description,
        "price": offer.price,
        "start_date": offer.start_date.isoformat() if offer.start_date and hasattr(offer.start_date, 'isoformat') else offer.start_date,
        "expiry_date": offer.expiry_date.isoformat() if hasattr(offer.expiry_date, 'isoformat') else offer.expiry_date,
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
        "category_id": int(offer.category_id) if offer.category_id is not None else None,
        "subcategory_id": int(offer.subcategory_id) if offer.subcategory_id is not None else None,
        "branch_id": offer.branch_id,
        # Hotspots: clickable areas on main poster
        "hotspots": hotspots_data,
        # Secondary images
        "images": [{"id": i.id, "url": i.image_url} for i in offer.images],
        # Force add even if null
        "category_id_force": offer.category_id,
        "subcategory_id_force": offer.subcategory_id
    }
    
    # Add branch information if available in the offer
    if offer.branch:
        response_data["branch_info"] = {
            "id": offer.branch.id,
            "name": offer.branch.name,
            "address": offer.branch.address
        }
    
    # Since the user requested this specific branch, add the requested branch ID to the response
    # This is important for multi-branch offers where offer.branch_id is NULL
    response_data["requested_branch_id"] = branch_id
    
    return response_data

# ─────────────────────────────────────────────────────────────
# REEL MANAGEMENT
# ─────────────────────────────────────────────────────────────

@router.post("/add-reel")
async def add_reel(
    title: str = Form(...),
    video_file: UploadFile = File(...),
    thumbnail_file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    """
    Add a new reel with video and optional thumbnail.
    Enforces subscription reel limits.
    """
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")

    # Enforce reel limit based on subscription
    enforce_reel_limit(company_id, db)

    # Upload video file
    video_url = await upload_file_to_s3_or_local(video_file, "reels/videos")
    
    # Upload thumbnail if provided
    thumbnail_url = None
    if thumbnail_file and thumbnail_file.filename:
        thumbnail_url = await upload_file_to_s3_or_local(thumbnail_file, "reels/thumbnails")

    # Create reel record
    new_reel = models.Reel(
        company_id=company_id,
        title=title,
        video_url=video_url,
        thumbnail_url=thumbnail_url
    )
    db.add(new_reel)
    db.commit()
    db.refresh(new_reel)

    return {
        "msg": "Reel added successfully",
        "reel_id": new_reel.id,
        "video_url": video_url,
        "thumbnail_url": thumbnail_url
    }

# ─────────────────────────────────────────────────────────────
# UPDATE OFFER (Including Hotspots)
# ─────────────────────────────────────────────────────────────

@router.get("/offer/{offer_id}")
async def get_single_offer(
    offer_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")

    # Fetch offer with relationships - explicitly load zones
    from sqlalchemy.orm import joinedload
    offer = db.query(models.Offer)\
        .options(
            joinedload(models.Offer.zones, innerjoin=False),
            joinedload(models.Offer.category),
            joinedload(models.Offer.subcategory)
        )\
        .filter(
            models.Offer.id == offer_id,
            models.Offer.company_id == company_id
        ).first()
        
    # Ensure the relationship is loaded
    if offer:
        # Access the relationships to trigger loading
        _ = offer.zones
        _ = offer.category
        _ = offer.subcategory
        # Explicitly refresh to ensure all data is loaded
        db.refresh(offer)

    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found or access denied")

    # Manually serialize hotspots to avoid SQLAlchemy issues
    hotspots_list = []
    
    # Debug: Check what we're working with
    print(f"DEBUG: offer.zones type: {type(offer.zones)}")
    print(f"DEBUG: offer.zones is None: {offer.zones is None}")
    print(f"DEBUG: offer.zones length: {len(offer.zones) if hasattr(offer.zones, '__len__') else 'no len'})")
    print(f"DEBUG: offer.zones content: {offer.zones}")
    
    # Handle case where zones might not be loaded properly
    zones = offer.zones or []
    if not hasattr(zones, '__iter__'):
        print(f"WARNING: zones is not iterable, setting to empty list")
        zones = []
    
    for i, hotspot in enumerate(zones):
        print(f"DEBUG: Processing hotspot {i}: type={type(hotspot)}, id={getattr(hotspot, 'id', 'no id')}")
        
        # Ensure we have a proper hotspot object
        if not hasattr(hotspot, 'id'):
            print(f"WARNING: Skipping invalid hotspot at index {i}")
            continue
            
        try:
            coords_list = [float(c) for c in hotspot.coords.split(",")] if hotspot.coords else []
        except Exception as e:
            print(f"ERROR: Failed to parse coords for hotspot {hotspot.id}: {e}")
            coords_list = []
            
        hotspot_dict = {
            "id": int(hotspot.id),
            "shape": str(hotspot.shape or "rect"),
            "coords": coords_list,
            "image_width": int(hotspot.image_width or 0),
            "image_height": int(hotspot.image_height or 0),
            "item_name": str(hotspot.item_name or ""),
            "item_price": str(hotspot.item_price) if hotspot.item_price else None,
            "item_description": str(hotspot.item_description) if hotspot.item_description else None,
            "item_image_url": str(hotspot.item_image_url) if hotspot.item_image_url else None,
            "link": str(hotspot.link) if hotspot.link else None,
        }
        
        print(f"DEBUG: Created hotspot_dict {i}: {hotspot_dict}")
        hotspots_list.append(hotspot_dict)
    
    print(f"DEBUG: Final hotspots_list: {hotspots_list}")

    # Branch IDs - get from branch_assignments relationship
    branch_ids = [assignment.branch_id for assignment in offer.branch_assignments] if offer.branch_assignments else []

    response_data = {
        "id": int(offer.id),
        "title": str(offer.title or ""),
        "description": str(offer.description) if offer.description else None,
        "price": str(offer.price) if offer.price else None,
        "main_poster_url": str(offer.main_poster_url) if offer.main_poster_url else None,
        "expiry_date": offer.expiry_date.isoformat() if offer.expiry_date else None,
        "category_id": int(offer.category_id) if offer.category_id is not None else None,
        "subcategory_id": int(offer.subcategory_id) if offer.subcategory_id is not None else None,
        "branch_ids": branch_ids,
        "hotspots": hotspots_list,
        "company": {
            "id": int(offer.company.id) if offer.company and offer.company.id else 0,
            "name": str(offer.company.name) if offer.company and offer.company.name else "",
            "location": str(offer.company.location) if offer.company and offer.company.location else None,
            "logo_url": str(offer.company.logo_url) if offer.company and offer.company.logo_url else None,
        } if offer.company else {
            "id": 0,
            "name": "Unknown",
            "location": None,
            "logo_url": None,
        },
        # Force add even if null (for Flutter compatibility)
        "category_id_force": offer.category_id,
        "subcategory_id_force": offer.subcategory_id
    }
    
    print(f"DEBUG: Final response data: {response_data}")
    print(f"DEBUG: Hotspots type: {type(response_data['hotspots'])}")
    if response_data['hotspots']:
        print(f"DEBUG: First hotspot type: {type(response_data['hotspots'][0])}")
        print(f"DEBUG: First hotspot content: {response_data['hotspots'][0]}")
    
    return response_data
    
@router.put("/offer/{offer_id}")
async def update_offer(
    offer_id: int,
    title: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    price: Optional[str] = Form(None),
    start_date: Optional[str] = Form(None),  # New field: start date/time
    expiry_date: Optional[str] = Form(None),
    category_id: Optional[int] = Form(None),
    subcategory_id: Optional[int] = Form(None),
    tags: Optional[str] = Form(None),  # New field: tags
    offer_link: Optional[str] = Form(None),  # New field: offer link
    hotspots: Optional[str] = Form(None),
    main_poster: UploadFile = File(None),
    main_posters: List[UploadFile] = File([]),  # New field: multiple main posters
    hotspot_images: List[UploadFile] = File([]),
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    """
    Update an existing offer.
    Allows updating basic details, changing the main poster, and replacing hotspots.
    Supports new fields: start_date, tags, offer_link, and multiple main posters.
    """
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")

    # 1. Fetch Offer and ensure ownership
    offer = db.query(models.Offer).filter(
        models.Offer.id == offer_id,
        models.Offer.company_id == company_id
    ).first()

    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found or access denied")

    # 2. Update basic fields if provided
    if title: offer.title = title
    if description is not None: offer.description = description
    if price is not None: offer.price = price
    if category_id: offer.category_id = category_id
    if subcategory_id is not None: offer.subcategory_id = subcategory_id
    
    # Update new fields
    if start_date is not None:  # Allow setting to None
        if start_date:
            try:
                offer.start_date = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Invalid start_date format: {e}")
        else:
            offer.start_date = None  # Allow clearing the start date
    
    if expiry_date:
        try:
            offer.expiry_date = datetime.fromisoformat(expiry_date.replace("Z", "+00:00"))
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid expiry_date format: {e}")
    
    if tags is not None: offer.tags = tags  # Allow setting to None
    if offer_link is not None: offer.offer_link = offer_link  # Allow setting to None

    # 3. Update Main Poster if provided
    if main_poster and main_poster.filename:
        main_poster_url = await upload_file_to_s3_or_local(main_poster, "offers")
        offer.main_poster_url = main_poster_url

    # 4. Handle multiple main posters if provided
    if main_posters:
        # Delete existing main posters for this offer
        db.query(models.OfferMainPoster).filter(
            models.OfferMainPoster.offer_id == offer_id
        ).delete()
        
        # Upload and create new main posters
        for idx, poster_file in enumerate(main_posters):
            if poster_file and poster_file.filename:
                poster_url = await upload_file_to_s3_or_local(poster_file, "offers")
                main_poster_entry = models.OfferMainPoster(
                    offer_id=offer_id,
                    poster_url=poster_url,
                    order_index=idx
                )
                db.add(main_poster_entry)

    # 5. Update Hotspots if provided
    if hotspots:
        try:
            hotspots_data = json.loads(hotspots)
        except json.JSONDecodeError as e:
            raise HTTPException(status_code=400, detail=f"Invalid hotspots JSON: {e}")

        if not isinstance(hotspots_data, list):
            raise HTTPException(status_code=400, detail="hotspots must be a list")

        # Delete existing hotspots
        db.query(models.OfferHotspot).filter(models.OfferHotspot.offer_id == offer_id).delete()

        # Handle new hotspot images
        uploaded_hotspot_urls = []
        for img_file in hotspot_images:
            if img_file and img_file.filename:
                url = await upload_file_to_s3_or_local(img_file, "hotspots")
                uploaded_hotspot_urls.append(url)
        
        # Create a mapping of main poster order indices to their IDs
        main_poster_map = {}
        main_posters_db = db.query(models.OfferMainPoster).filter(
            models.OfferMainPoster.offer_id == offer_id
        ).order_by(models.OfferMainPoster.order_index).all()
        
        for mp in main_posters_db:
            main_poster_map[mp.order_index] = mp.id

        # Create new hotspots
        hotspot_objects = []
        for idx, h in enumerate(hotspots_data):
            final_image_url = h.get("item_image_url")
            
            # Assign uploaded images sequentially if available
            if idx < len(uploaded_hotspot_urls):
                final_image_url = uploaded_hotspot_urls[idx]

            shape = h.get("shape", "rect")
            coords = h.get("coords", [])
            coords_str = ",".join(map(str, coords)) if isinstance(coords, list) else ""

            # Determine which main poster this hotspot belongs to
            main_poster_id = None
            if hasattr(h, 'get'):
                main_poster_idx = h.get("main_poster_index", 0)
                if main_poster_idx in main_poster_map:
                    main_poster_id = main_poster_map[main_poster_idx]

            new_spot = models.OfferHotspot(
                offer_id=offer.id,
                main_poster_id=main_poster_id,  # Associate with specific main poster if provided
                shape=shape,
                coords=coords_str,
                image_width=h.get("image_width", 1000),
                image_height=h.get("image_height", 1000),
                item_name=h.get("item_name", "Unknown Item"),
                item_price=h.get("item_price"),
                item_description=h.get("item_description"),
                item_image_url=final_image_url,
                link=h.get("link")
            )
            hotspot_objects.append(new_spot)

        if hotspot_objects:
            db.add_all(hotspot_objects)

    db.commit()
    db.refresh(offer)
    
    # Convert hotspots to proper dict format
    hotspots_list = []
    zones = offer.zones or []
    if not hasattr(zones, '__iter__'):
        zones = []
    
    for hotspot in zones:
        if not hasattr(hotspot, 'id'):
            continue
            
        try:
            coords_list = [float(c) for c in (hotspot.coords or "").split(",") if c.strip()] if hotspot.coords else []
        except Exception:
            coords_list = []
            
        hotspot_dict = {
            "id": int(hotspot.id),
            "shape": str(hotspot.shape or "rect"),
            "coords": coords_list,
            "image_width": int(hotspot.image_width or 0),
            "image_height": int(hotspot.image_height or 0),
            "item_name": str(hotspot.item_name or ""),
            "item_price": str(hotspot.item_price) if hotspot.item_price else None,
            "item_description": str(hotspot.item_description) if hotspot.item_description else None,
            "item_image_url": str(hotspot.item_image_url) if hotspot.item_image_url else None,
            "link": str(hotspot.link) if hotspot.link else None,
        }
        hotspots_list.append(hotspot_dict)
    
    # Convert main posters to response format
    main_posters_data = []
    for poster in offer.main_posters:
        main_posters_data.append({
            "id": poster.id,
            "poster_url": poster.poster_url,
            "order_index": poster.order_index
        })
    
    # Ensure the company data is properly structured
    company_data = {
        "id": int(offer.company.id) if offer.company and offer.company.id else 0,
        "name": str(offer.company.name) if offer.company and offer.company.name else "",
        "location": str(offer.company.location) if offer.company and offer.company.location else None,
        "logo_url": str(offer.company.logo_url) if offer.company and offer.company.logo_url else None,
    } if offer.company else {
        "id": 0,
        "name": "Unknown",
        "location": None,
        "logo_url": None,
    }
    
    # Branch IDs - get from branch_assignments relationship
    branch_ids = [assignment.branch_id for assignment in offer.branch_assignments] if offer.branch_assignments else []
    
    return {
        "msg": "Offer updated successfully",
        "offer_id": int(offer.id),
        "offer": {
            "id": int(offer.id),
            "title": str(offer.title or ""),
            "description": str(offer.description) if offer.description else None,
            "price": str(offer.price) if offer.price else None,
            "start_date": offer.start_date.isoformat() if offer.start_date else None,  # New field
            "main_poster_url": str(offer.main_poster_url) if offer.main_poster_url else None,
            "tags": str(offer.tags) if offer.tags else None,  # New field
            "offer_link": str(offer.offer_link) if offer.offer_link else None,  # New field
            "main_posters": main_posters_data,  # New field
            "expiry_date": offer.expiry_date.isoformat() if offer.expiry_date else None,
            "category_id": int(offer.category_id) if offer.category_id is not None else None,
            "subcategory_id": int(offer.subcategory_id) if offer.subcategory_id is not None else None,
            "branch_ids": branch_ids,
            "hotspots": hotspots_list,
            "company": company_data,
            # Force add even if null (for Flutter compatibility)
            "category_id_force": offer.category_id,
            "subcategory_id_force": offer.subcategory_id
        }
    }

# ─────────────────────────────────────────────────────────────
# DELETE OFFER
# ─────────────────────────────────────────────────────────────

@router.delete("/offer/{offer_id}")
def delete_offer(
    offer_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    """
    Delete an offer and its associated hotspots.
    """
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")

    # Fetch Offer
    offer = db.query(models.Offer).filter(
        models.Offer.id == offer_id,
        models.Offer.company_id == company_id
    ).first()

    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found or access denied")

    # Delete (Cascades usually handle relationships, but we explicit delete for safety)
    db.delete(offer)
    db.commit()

    return {"msg": "Offer deleted successfully"}
def get_my_reels(
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    """
    Get all reels created by the authenticated company.
    """
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")

    reels = db.query(models.Reel)\
        .filter(models.Reel.company_id == company_id)\
        .order_by(models.Reel.created_at.desc())\
        .all()

    return [
        {
            "id": r.id,
            "title": r.title,
            "video_url": r.video_url,
            "thumbnail_url": r.thumbnail_url,
            "created_at": r.created_at.isoformat()
        }
        for r in reels
    ]

@router.get("/reel/{reel_id}")
def get_reel_detail(
    reel_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    """
    Get details of a specific reel owned by the company.
    """
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")

    reel = db.query(models.Reel)\
        .filter(models.Reel.id == reel_id, models.Reel.company_id == company_id)\
        .first()

    if not reel:
        raise HTTPException(status_code=404, detail="Reel not found")

    return {
        "id": reel.id,
        "title": reel.title,
        "video_url": reel.video_url,
        "thumbnail_url": reel.thumbnail_url,
        "created_at": reel.created_at.isoformat()
    }

@router.delete("/reel/{reel_id}")
def delete_reel(
    reel_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    """
    Delete a reel owned by the company.
    """
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")

    reel = db.query(models.Reel)\
        .filter(models.Reel.id == reel_id, models.Reel.company_id == company_id)\
        .first()

    if not reel:
        raise HTTPException(status_code=404, detail="Reel not found")

    db.delete(reel)
    db.commit()

    return {"msg": "Reel deleted successfully"}

def convert_pixel_coords_to_percentage(coords, image_width, image_height, shape):
    """
    Convert pixel coordinates to percentages based on image dimensions.
    
    Args:
        coords: List of coordinates
        image_width: Width of the original image
        image_height: Height of the original image
        shape: Shape type ('rect', 'circle', 'poly')
        
    Returns:
        List of coordinates converted to percentages
    """
    # Validate inputs
    if not coords or not isinstance(coords, list):
        return coords
        
    if not image_width or not image_height:
        return coords
        
    # Ensure image dimensions are valid numbers
    try:
        image_width = float(image_width)
        image_height = float(image_height)
        if image_width <= 0 or image_height <= 0:
            return coords
    except (ValueError, TypeError):
        return coords
    
    # Convert coords to floats
    try:
        coords = [float(c) for c in coords]
    except (ValueError, TypeError):
        return coords
        
    # Convert to percentages based on image dimensions
    if shape == "rect" and len(coords) >= 4:
        # Rectangle: x, y, width, height
        x_pct = (coords[0] / image_width) * 100
        y_pct = (coords[1] / image_height) * 100
        width_pct = (coords[2] / image_width) * 100
        height_pct = (coords[3] / image_height) * 100
        return [x_pct, y_pct, width_pct, height_pct]
        
    elif shape == "circle" and len(coords) >= 3:
        # Circle: center_x, center_y, radius
        center_x_pct = (coords[0] / image_width) * 100
        center_y_pct = (coords[1] / image_height) * 100
        # For radius, use average of width and height for more accurate conversion
        radius_pct = (coords[2] / ((image_width + image_height) / 2)) * 100
        return [center_x_pct, center_y_pct, radius_pct]
        
    elif shape == "poly" and len(coords) >= 4 and len(coords) % 2 == 0:
        # Polygon: x1, y1, x2, y2, ..., xn, yn
        converted_coords = []
        for i in range(0, len(coords), 2):
            x_pct = (coords[i] / image_width) * 100
            y_pct = (coords[i + 1] / image_height) * 100
            converted_coords.extend([x_pct, y_pct])
        return converted_coords
        
    return coords

# ─────────────────────────────────────────────────────────────
# LOCATION ENDPOINTS (for mobile app)
# ─────────────────────────────────────────────────────────────

@router.get("/locations/countries", response_model=List[schemas.CountryResponse])
def get_countries_for_app(db: Session = Depends(get_db)):
    """
    Get all available countries for the mobile app.
    Public endpoint for location selection.
    """
    countries = db.query(models.Country).order_by(models.Country.name).all()
    return countries


@router.get("/locations/cities", response_model=List[schemas.CityResponse])
def get_cities_for_app(
    country_id: Optional[int] = None,
    db: Session = Depends(get_db)
):
    """
    Get all cities for the mobile app, optionally filtered by country.
    Public endpoint for location selection.
    """
    query = db.query(models.City).options(joinedload(models.City.country_obj))
    
    if country_id:
        query = query.filter(models.City.country_id == country_id)
    
    cities = query.order_by(models.City.name).all()
    return cities


@router.get("/locations/suggestions")
def get_location_suggestions_for_app(
    q: str = Query("", description="Search query for location"),
    db: Session = Depends(get_db)
):
    """
    Get location suggestions (countries and cities) based on search query.
    Public endpoint for location autocomplete in mobile app.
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
# COMPANY REGISTRATION (Public - No Authentication Required)
# ─────────────────────────────────────────────────────────────
from .. import auth  # Make sure to import auth module

@router.post("/register")
def submit_company_registration(
    registration: schemas.CompanyRegistrationCreate,
    db: Session = Depends(get_db)
):
    """
    Submit a new company registration request.
    This endpoint is public - no authentication required.
    """
    # Debug logging
    print(f"DEBUG: Received registration data: {registration.dict()}")
    
    # Check if company name already exists (in both pending and approved registrations)
    existing_pending = db.query(models.CompanyRegistration).filter(
        models.CompanyRegistration.company_name == registration.company_name
    ).first()
    
    existing_company = db.query(models.Company).filter(
        models.Company.name == registration.company_name
    ).first()
    
    if existing_pending or existing_company:
        print(f"DEBUG: Company name already exists: {registration.company_name}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Company name already exists"
        )
    
    # Check if email already exists
    existing_email_pending = db.query(models.CompanyRegistration).filter(
        models.CompanyRegistration.contact_email == registration.contact_email
    ).first()
    
    existing_email_user = db.query(models.User).filter(
        models.User.email == registration.contact_email
    ).first()
    
    if existing_email_pending or existing_email_user:
        print(f"DEBUG: Email already exists: {registration.contact_email}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    # Hash the password
    hashed_password = auth.get_password_hash(registration.password)
    
    # Combine country and city for locations field in database
    # If country and city names are provided, use them
    # If only IDs are provided, try to get names from the database
    if registration.country and registration.city:
        locations_combined = f"{registration.city}, {registration.country}"
    elif registration.country_id is not None and registration.city_id is not None:
        # Try to get city and country names from the database
        city_obj = db.query(models.City).filter(models.City.id == registration.city_id).first()
        country_obj = db.query(models.Country).filter(models.Country.id == registration.country_id).first()
        if city_obj and country_obj:
            locations_combined = f"{city_obj.name}, {country_obj.name}"
        else:
            # Fallback to using IDs if names are not found
            locations_combined = f"City ID: {registration.city_id}, Country ID: {registration.country_id}"
    elif registration.country and registration.city:
        locations_combined = f"{registration.city}, {registration.country}"
    else:
        # If neither names nor IDs are provided, use a default
        locations_combined = "Not specified"
    
    # Validate country_id and city_id if provided
    country_obj = None
    city_obj = None
    
    if registration.country_id is not None:
        print(f"DEBUG: Validating country_id: {registration.country_id}")
        country_obj = db.query(models.Country).filter(models.Country.id == registration.country_id).first()
        if not country_obj:
            print(f"DEBUG: Invalid country ID: {registration.country_id}")
            raise HTTPException(status_code=400, detail="Invalid country ID")
    
    if registration.city_id is not None:
        print(f"DEBUG: Validating city_id: {registration.city_id}")
        city_obj = db.query(models.City).filter(models.City.id == registration.city_id).first()
        if not city_obj:
            print(f"DEBUG: Invalid city ID: {registration.city_id}")
            raise HTTPException(status_code=400, detail="Invalid city ID")
        # Verify that city belongs to the specified country
        if registration.country_id is not None:
            if city_obj.country_id != registration.country_id:
                print(f"DEBUG: City {registration.city_id} does not belong to country {registration.country_id}")
                raise HTTPException(status_code=400, detail="City does not belong to the specified country")
    
    # Create new registration
    new_registration = models.CompanyRegistration(
        company_name=registration.company_name,
        business_category=registration.business_category,
        locations=locations_combined,
        contact_person=registration.contact_number,
        contact_email=registration.contact_email,
        trade_license=registration.trade_license,
        password_hash=hashed_password,
        status="pending",
        country_id=registration.country_id,
        city_id=registration.city_id
    )
    
    db.add(new_registration)
    db.commit()
    db.refresh(new_registration)
    
    print(f"DEBUG: Registration successful, ID: {new_registration.id}")
    
    return {
        "msg": "Company registration submitted successfully. Awaiting admin approval.",
        "registration_id": new_registration.id
    }

# ─────────────────────────────────────────────────────────────
# GET Company Registration Status (Public)
# ─────────────────────────────────────────────────────────────
@router.get("/registration-status/{registration_id}")
def get_registration_status(
    registration_id: int,
    db: Session = Depends(get_db)
):
    """
    Check the status of a company registration.
    Public endpoint - anyone with registration ID can check status.
    """
    registration = db.query(models.CompanyRegistration).filter(
        models.CompanyRegistration.id == registration_id
    ).first()
    
    if not registration:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Registration not found"
        )
    
    return {
        "id": registration.id,
        "company_name": registration.company_name,
        "contact_email": registration.contact_email,
        "status": registration.status,
        "submitted_at": registration.submitted_at,
        "reviewed_at": registration.reviewed_at
    }


# BRANCH MANAGEMENT ENDPOINTS
@router.post("/branches")
def create_branch(
    branch_data: schemas.BranchCreate,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")
    
    # Check if company has exceeded max branches limit
    company_subscription = db.query(models.CompanySubscription).options(
        joinedload(models.CompanySubscription.plan)
    ).filter(
        models.CompanySubscription.company_id == company_id
    ).order_by(models.CompanySubscription.expires_at.desc()).first()
    
    if company_subscription:
        # Get max branches from subscription or fall back to plan default
        if company_subscription.max_branches is not None:
            max_branches = company_subscription.max_branches
        elif company_subscription.plan and hasattr(company_subscription.plan, 'max_branches'):
            max_branches = company_subscription.plan.max_branches
        else:
            max_branches = 1  # Default fallback
        
        current_branches = db.query(models.Branch).filter(
            models.Branch.company_id == company_id,
            models.Branch.is_active == True
        ).count()
        
        if current_branches >= max_branches:
            raise HTTPException(
                status_code=400, 
                detail=f"Maximum number of branches reached for your subscription ({current_branches}/{max_branches})"
            )
    
    # Create new branch
    branch = models.Branch(
        company_id=company_id,
        name=branch_data.name,
        country=branch_data.country,
        city=branch_data.city,
        address=branch_data.address,
        contact_person=branch_data.contact_person,
        contact_phone=branch_data.contact_phone,
        contact_email=branch_data.contact_email,
        country_id=branch_data.country_id,
        city_id=branch_data.city_id
    )
    
    # Validate country_id and city_id if provided
    if branch_data.country_id is not None:
        country_obj = db.query(models.Country).filter(models.Country.id == branch_data.country_id).first()
        if not country_obj:
            raise HTTPException(status_code=400, detail="Invalid country ID")
    
    if branch_data.city_id is not None:
        city_obj = db.query(models.City).filter(models.City.id == branch_data.city_id).first()
        if not city_obj:
            raise HTTPException(status_code=400, detail="Invalid city ID")
        # Verify that city belongs to the specified country
        if branch_data.country_id is not None:
            if city_obj.country_id != branch_data.country_id:
                raise HTTPException(status_code=400, detail="City does not belong to the specified country")
    
    db.add(branch)
    db.commit()
    db.refresh(branch)
    
    return branch


@router.get("/branches", response_model=list[schemas.BranchResponse])
def get_company_branches(
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")
    
    # Get all branches for this company
    branches = db.query(models.Branch).filter(
        models.Branch.company_id == company_id
    ).all()
    
    # Convert to response format to satisfy Pydantic validation
    return [schemas.BranchResponse(**{k: v for k, v in branch.__dict__.items() if not k.startswith('_')}) for branch in branches]


@router.get("/branches/{branch_id}", response_model=schemas.BranchResponse)
def get_branch(
    branch_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")
    
    # Get specific branch
    branch = db.query(models.Branch).filter(
        models.Branch.id == branch_id,
        models.Branch.company_id == company_id
    ).first()
    
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    
    return branch


@router.put("/branches/{branch_id}", response_model=schemas.BranchResponse)
def update_branch(
    branch_id: int,
    branch_update: schemas.BranchUpdate,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")
    
    # Get specific branch
    branch = db.query(models.Branch).filter(
        models.Branch.id == branch_id,
        models.Branch.company_id == company_id
    ).first()
    
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    
    # Update branch with provided fields
    update_data = branch_update.dict(exclude_unset=True)
    
    # Validate country_id and city_id if they are being updated
    if 'country_id' in update_data and update_data['country_id'] is not None:
        country_obj = db.query(models.Country).filter(models.Country.id == update_data['country_id']).first()
        if not country_obj:
            raise HTTPException(status_code=400, detail="Invalid country ID")
    
    if 'city_id' in update_data and update_data['city_id'] is not None:
        city_obj = db.query(models.City).filter(models.City.id == update_data['city_id']).first()
        if not city_obj:
            raise HTTPException(status_code=400, detail="Invalid city ID")
        # Verify that city belongs to the specified country
        if 'country_id' in update_data and update_data['country_id'] is not None:
            if city_obj.country_id != update_data['country_id']:
                raise HTTPException(status_code=400, detail="City does not belong to the specified country")
    
    for field, value in update_data.items():
        setattr(branch, field, value)
    
    db.commit()
    db.refresh(branch)
    
    return branch


@router.delete("/branches/{branch_id}")
def delete_branch(
    branch_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")
    
    # Get specific branch
    branch = db.query(models.Branch).filter(
        models.Branch.id == branch_id,
        models.Branch.company_id == company_id
    ).first()
    
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    
    # Soft delete by setting is_active to False
    branch.is_active = False
    db.commit()
    
    return {"msg": "Branch deactivated successfully"}


# BRANCH-SPECIFIC OFFERS AND REELS
@router.get("/branches/{branch_id}/offers")
def get_branch_offers(
    branch_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")
    
    # Get specific branch
    branch = db.query(models.Branch).filter(
        models.Branch.id == branch_id,
        models.Branch.company_id == company_id
    ).first()
    
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    
    # Get all offers for this branch
    offers = db.query(models.Offer).filter(
        models.Offer.branch_id == branch_id
    ).all()
    
    return [
        {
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
            "hotspot_count": len(offer.zones)
        }
        for offer in offers
    ]


@router.get("/branches/{branch_id}/reels")
def get_branch_reels(
    branch_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")
    
    # Get specific branch
    branch = db.query(models.Branch).filter(
        models.Branch.id == branch_id,
        models.Branch.company_id == company_id
    ).first()
    
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    
    # Get all reels for this branch
    reels = db.query(models.Reel).filter(
        models.Reel.branch_id == branch_id
    ).all()
    
    return [
        {
            "id": reel.id,
            "title": reel.title,
            "video_url": reel.video_url,
            "thumbnail_url": reel.thumbnail_url,
            "created_at": reel.created_at
        }
        for reel in reels
    ]


# ─────────────────────────────────────────────────────────────
# GET Hotspot Details by Coordinates for Branch Offers (when user taps on image)
# ─────────────────────────────────────────────────────────────
@router.get("/branches/{branch_id}/interactive-offer/{offer_id}/hotspot-at")
def get_branch_hotspot_at_coordinates(
    branch_id: int,
    offer_id: int,
    x: float,
    y: float,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):

    company_id = current_user.get("company_id")
    
    # Verify branch belongs to company
    branch = db.query(models.Branch).filter(
        models.Branch.id == branch_id,
        models.Branch.company_id == company_id
    ).first()
    
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found or does not belong to your company")
    
    # Verify offer exists
    offer = db.query(models.Offer).filter(models.Offer.id == offer_id, models.Offer.branch_id == branch_id).first()
    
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
            tolerance = 10 # Increased tolerance for better detection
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


# ─────────────────────────────────────────────────────────────
# GET All Hotspots for a Branch Offer (Simplified)
# ─────────────────────────────────────────────────────────────
@router.get("/branches/{branch_id}/interactive-offer/{offer_id}/hotspots")
def get_all_hotspots_for_branch_offer(
    branch_id: int,
    offer_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    company_id = current_user.get("company_id")
    
    # Verify branch belongs to company
    branch = db.query(models.Branch).filter(
        models.Branch.id == branch_id,
        models.Branch.company_id == company_id
    ).first()
    
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found or does not belong to your company")
    
    # Verify offer exists and belongs to branch
    offer = db.query(models.Offer)\
        .filter(
            models.Offer.id == offer_id,
            models.Offer.branch_id == branch_id
        )\
        .first()
    
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")
    
    # Get all hotspots for this offer
    hotspots = db.query(models.OfferHotspot)\
        .filter(models.OfferHotspot.offer_id == offer_id)\
        .order_by(models.OfferHotspot.id)\
        .all()
    
    # Convert coords string back to list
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
            "link": hotspot.link,
            "main_poster_id": hotspot.main_poster_id  # Add main poster association
        })
    
    return result


# GET COMPANY-WIDE CONTENT (without specific branch)
@router.get("/company-content/offers")
def get_company_offers(
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")
    
    # Get all offers for this company that don't belong to a specific branch
    offers = db.query(models.Offer).filter(
        models.Offer.company_id == company_id,
        models.Offer.branch_id.is_(None)  # Offers without specific branch
    ).all()
    
    return [
        {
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
            "hotspot_count": len(offer.zones)
        }
        for offer in offers
    ]


@router.get("/company-content/reels")
def get_company_reels(
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    company_id = current_user.get("company_id")
    if not company_id:
        raise HTTPException(status_code=401, detail="Invalid token")
    
    # Get all reels for this company that don't belong to a specific branch
    reels = db.query(models.Reel).filter(
        models.Reel.company_id == company_id,
        models.Reel.branch_id.is_(None)  # Reels without specific branch
    ).all()
    
    return [
        {
            "id": reel.id,
            "title": reel.title,
            "video_url": reel.video_url,
            "thumbnail_url": reel.thumbnail_url,
            "created_at": reel.created_at
        }
        for reel in reels
    ]


# ─────────────────────────────────────────────────────────────
# GET Hotspot Details by Coordinates for Branch Offers (when user taps on image)
# ─────────────────────────────────────────────────────────────
@router.get("/branches/{branch_id}/interactive-offer/{offer_id}/hotspot-at")
def get_branch_hotspot_at_coordinates(
    branch_id: int,
    offer_id: int,
    x: float,
    y: float,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):

    company_id = current_user.get("company_id")
    
    # Verify branch belongs to company
    branch = db.query(models.Branch).filter(
        models.Branch.id == branch_id,
        models.Branch.company_id == company_id
    ).first()
    
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found or does not belong to your company")
    
    # Verify offer exists
    offer = db.query(models.Offer).filter(models.Offer.id == offer_id, models.Offer.branch_id == branch_id).first()
    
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
            tolerance = 10 # Increased tolerance for better detection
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


# ─────────────────────────────────────────────────────────────
# GET All Hotspots for a Branch Offer (Simplified)
# ─────────────────────────────────────────────────────────────
@router.get("/branches/{branch_id}/interactive-offer/{offer_id}/hotspots")
def get_all_hotspots_for_branch_offer(
    branch_id: int,
    offer_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(dependencies.require_company)
):
    company_id = current_user.get("company_id")
    
    # Verify branch belongs to company
    branch = db.query(models.Branch).filter(
        models.Branch.id == branch_id,
        models.Branch.company_id == company_id
    ).first()
    
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found or does not belong to your company")
    
    # Verify offer exists and belongs to branch
    offer = db.query(models.Offer)\
        .filter(
            models.Offer.id == offer_id,
            models.Offer.branch_id == branch_id
        )\
        .first()
    
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")
    
    # Get all hotspots for this offer
    hotspots = db.query(models.OfferHotspot)\
        .filter(models.OfferHotspot.offer_id == offer_id)\
        .order_by(models.OfferHotspot.id)\
        .all()
    
    # Convert coords string back to list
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
            "link": hotspot.link,
            "main_poster_id": hotspot.main_poster_id  # Add main poster association
        })
    
    return result
