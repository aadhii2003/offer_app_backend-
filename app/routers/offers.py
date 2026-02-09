"""Offer detail endpoints for mobile/web app"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from .. import models
from ..database import get_db

router = APIRouter(prefix="/offers", tags=["Offers"])


@router.get("/{offer_id}/details")
def get_offer_details(offer_id: int, db: Session = Depends(get_db)):
    """Get offer with main poster, description, price, and clickable hotspots for mobile app"""
    offer = db.query(models.Offer).filter(models.Offer.id == offer_id).first()
    
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")
    
    # Convert hotspots to new format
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
            "link": z.link
        })
    
    # Build response with hotspots (clickable zones on poster)
    return {
        "id": offer.id,
        "title": offer.title,
        "description": offer.description,
        "price": offer.price,
        "expiry_date": offer.expiry_date,
        "main_poster_url": offer.main_poster_url,
        "company": {
            "id": offer.company.id,
            "name": offer.company.name,
            "logo_url": offer.company.logo_url
        },
        # Hotspots: clickable areas on main poster that reveal item details
        "hotspots": hotspots_data,
        # Secondary images
        "images": [{"id": i.id, "url": i.image_url} for i in offer.images]
    }


@router.get("/")
def list_offers(
    category_id: int = None,
    company_id: int = None,
    db: Session = Depends(get_db)
):
    """List all offers with main details (no hotspots for list view)"""
    query = db.query(models.Offer)
    
    if category_id:
        query = query.filter(models.Offer.category_id == category_id)
    if company_id:
        query = query.filter(models.Offer.company_id == company_id)
    
    offers = query.all()
    
    return [
        {
            "id": o.id,
            "title": o.title,
            "price": o.price,
            "expiry_date": o.expiry_date,
            "main_poster_url": o.main_poster_url,
            "company_name": o.company.name,
            "company_logo": o.company.logo_url,
            "hotspots_count": len(o.zones)
        }
        for o in offers
    ]


@router.get("/interactive-offer/{offer_id}/hotspot-at")
def get_interactive_offer_hotspot_at(
    offer_id: int,
    x: float,           # ← This is normalized x (0–1) from viewer
    y: float,           # ← This is normalized y (0–1) from viewer
    db: Session = Depends(get_db)
):
    offer = db.query(models.Offer).filter(models.Offer.id == offer_id).first()
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")

    hotspots = db.query(models.OfferHotspot).filter(models.OfferHotspot.offer_id == offer_id).all()

    found_hotspot = None
    for hotspot in hotspots:
        coords = [float(c) for c in hotspot.coords.split(",")]

        if hotspot.shape == "rect" and len(coords) >= 4:
            hx, hy, hw, hh = coords[0], coords[1], coords[2], coords[3]
            # Expand slightly for touch tolerance
            tolerance = 0.03  # ~3% of image
            if (hx - tolerance <= x <= hx + hw + tolerance and
                hy - tolerance <= y <= hy + hh + tolerance):
                found_hotspot = hotspot
                break

        elif hotspot.shape == "circle" and len(coords) >= 3:
            center_x, center_y, radius = coords[0], coords[1], coords[2]
            distance = ((x - center_x) ** 2 + (y - center_y) ** 2) ** 0.5
            if distance <= radius + 0.02:  # small tolerance
                found_hotspot = hotspot
                break

        elif hotspot.shape == "poly" and len(coords) >= 6 and len(coords) % 2 == 0:
            # Ray casting for polygon (using normalized coords)
            inside = False
            n = len(coords)
            j = n - 1
            for i in range(n):
                if ((coords[i+1] > y) != (coords[j+1] > y) and
                    (x < coords[j] + (coords[i] - coords[j]) * (y - coords[j+1]) / (coords[i+1] - coords[j+1] + 1e-10))):
                    inside = not inside
                j = i
            if inside:
                found_hotspot = hotspot
                break

    if not found_hotspot:
        raise HTTPException(status_code=404, detail="No hotspot found at these coordinates")

    coords_list = [float(c) for c in found_hotspot.coords.split(",")]

    return {
        "hotspot_id": found_hotspot.id,
        "shape": found_hotspot.shape,
        "coords": coords_list,  # normalized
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


@router.get("/interactive-offer/{offer_id}")
def get_interactive_offer_details(offer_id: int, db: Session = Depends(get_db)):
    offer = db.query(models.Offer).filter(models.Offer.id == offer_id).first()
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")

    hotspots_data = []
    for z in offer.zones:  # assuming .zones is the relationship
        coords_list = [float(x) for x in z.coords.split(",")] if z.coords else []
        hotspots_data.append({
            "id": z.id,
            "shape": z.shape,
            "coords": coords_list,  # ← now normalized 0–1
            "image_width": z.image_width,
            "image_height": z.image_height,
            "item_name": z.item_name,
            "item_price": z.item_price,
            "item_image_url": z.item_image_url,
            "item_description": z.item_description,
            "link": z.link
        })

    return {
        "id": offer.id,
        "title": offer.title,
        "description": offer.description,
        "price": offer.price,
        "expiry_date": offer.expiry_date.isoformat(),
        "main_poster_url": offer.main_poster_url,
        "company": {
            "id": offer.company.id,
            "name": offer.company.name,
            "logo_url": offer.company.logo_url
        },
        "hotspots": hotspots_data,
        "images": [{"id": i.id, "url": i.image_url} for i in offer.images]
    }