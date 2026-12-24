"""Score pairs for human review. Scores express similarity, not probability."""

from datetime import timedelta, timezone
from math import asin, cos, radians, sin, sqrt
import unicodedata

from sqlalchemy import text
from flask import current_app

from app.extensions import db
from app.models import DuplicateFlag, EmergencyRequest

WINDOW_HOURS = 72
RADIUS_KM = 3
MIN_TEXT = 0.40
MIN_SCORE = 0.61


def clean(value):
    """Fold case and punctuation while preserving Unicode letters and vowel signs."""
    normalized = unicodedata.normalize("NFKC", value or "").casefold()
    parts = (c if unicodedata.category(c)[0] in "LMN" else " " for c in normalized)
    return " ".join("".join(parts).split())


def distance_km(left, right):
    coords = (left.latitude, left.longitude, right.latitude, right.longitude)
    if any(coord is None for coord in coords):
        return None
    lat1, lon1, lat2, lon2 = (radians(float(coord)) for coord in coords)
    h = sin((lat2 - lat1) / 2)**2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2)**2
    return 6371.0 * 2 * asin(sqrt(min(1.0, h)))


def utc(stamp):
    # SQLite returns naive values for UTC columns; PostgreSQL returns aware ones.
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def contact_key(number):
    digits = "".join(c for c in number if c.isdigit())
    return digits[2:] if len(digits) == 12 and digits.startswith("91") else digits


def compare(report, candidates):
    """Yield qualifying candidates plus the evidence used at submission time."""
    query = clean(report.description)
    if len(query) < 3 or not candidates:
        return
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity
    except ImportError:
        current_app.logger.error("Duplicate screening unavailable: scikit-learn could not be imported.")
        return
    documents = [query, *(clean(other.description) for other in candidates)]
    vectors = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)).fit_transform(documents)
    scores = cosine_similarity(vectors[:1], vectors[1:]).ravel()
    for other, similarity in zip(candidates, scores):
        if similarity < MIN_TEXT:
            continue
        hours = abs((utc(report.submitted_at) - utc(other.submitted_at)).total_seconds()) / 3600
        distance = distance_km(report, other)
        if hours > WINDOW_HOURS or (distance is not None and distance > RADIUS_KM):
            continue
        contact = contact_key(report.contact_number)
        same_contact = bool(contact and contact == contact_key(other.contact_number))
        landmark = clean(report.location_description)
        same_place = bool(landmark and landmark == clean(other.location_description)
                          and report.district == other.district)
        if distance is None and not (same_contact or same_place):
            continue
        proximity = (1 - distance / RADIUS_KM) if distance is not None else float(same_place)
        score = 0.65 * similarity + 0.20 * proximity + 0.10 * (1 - hours / WINDOW_HOURS) + 0.05 * same_contact
        if score >= MIN_SCORE:
            yield other, round(min(1.0, float(score)), 4), {
                "version": 1, "text_similarity": round(float(similarity), 4),
                "distance_km": round(distance, 3) if distance is not None else None,
                "hours_apart": round(hours, 2), "same_contact": same_contact,
                "same_landmark": same_place,
            }


def flag_new_submission(report):
    """Run once in the intake transaction; caller commits the request and its flags."""
    if db.engine.dialect.name == "postgresql":
        # Serialize this short scan so simultaneously arriving reports see one another
        # under PostgreSQL's default READ COMMITTED isolation. SQLite serializes writers.
        db.session.execute(text("SELECT pg_advisory_xact_lock(174593, 5)"))
    db.session.flush()
    cutoff = report.submitted_at - timedelta(hours=WINDOW_HOURS)
    candidates = db.session.scalars(db.select(EmergencyRequest).where(
        EmergencyRequest.id != report.id,
        EmergencyRequest.status.not_in(("completed", "rejected")),
        EmergencyRequest.submitted_at >= cutoff,
    )).all()
    for other, score, evidence in compare(report, candidates):
        db.session.add(DuplicateFlag(request_id=report.id, possible_duplicate_id=other.id,
                                     similarity_score=score, similarity_reasons=evidence))
