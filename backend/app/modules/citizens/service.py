from datetime import date

from sqlalchemy.orm import Session

from app.modules.citizens.models import Citizen


def create_citizen(
    db: Session, *, full_name_ne: str, full_name_en: str, date_of_birth: date, gender: str
) -> Citizen:
    """Data Minimization: Registration मा NID/नागरिकता नम्बर माग्दैनौँ।"""
    citizen = Citizen(
        full_name_ne=full_name_ne,
        full_name_en=full_name_en,
        date_of_birth=date_of_birth,
        gender=gender,
        identity_status="UNVERIFIED",
    )
    db.add(citizen)
    db.flush()  # User Insert भन्दा अघि Citizen Insert सुनिश्चित गर्न
    return citizen
