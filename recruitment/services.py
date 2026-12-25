"""Turn uploads into candidates and candidates into questions."""
from pathlib import Path

from django.db import transaction

from . import engine
from .models import Candidate, Question

MAX_BYTES = 10 * 1024 * 1024


def add_candidate(upload, position=None):
    """Read an uploaded resume and save the candidate. Raises ValueError with a message to show."""
    if upload.size > MAX_BYTES:
        raise ValueError("The file is larger than 10 MB.")
    text = engine.read_resume(upload, upload.name)
    resume = engine.parse_resume(text, Path(upload.name).stem.replace("_", " ").strip() or "Candidate")
    upload.seek(0)
    return Candidate.objects.create(
        name=resume.name[:160], email=resume.email[:254], phone=resume.phone[:40], years=resume.years,
        role=engine.identify_role(resume), skills=resume.skills, position=position,
        resume=upload, filename=upload.name[-255:], text=text)


@transaction.atomic
def make_questions(candidate, count):
    """Write a fresh set of questions, keeping any that already have a rating or notes."""
    resume = engine.parse_resume(candidate.text, candidate.name)
    title = candidate.position.title if candidate.position else ""
    role = next((r for r in engine.ROLES if r.lower() == title.lower()), candidate.role)
    focus = candidate.position.skills if candidate.position else []
    candidate.questions.filter(rating=None, notes="").delete()
    kept = set(candidate.questions.values_list("text", flat=True))
    return Question.objects.bulk_create([
        Question(candidate=candidate, category=category, text=text[:500])
        for category, items in engine.generate_questions(resume, role, focus, count).items()
        for text in items if text not in kept])
