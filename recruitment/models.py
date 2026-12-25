import uuid
from pathlib import Path

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from .engine import match_score


def resume_path(_instance, filename):
    """Store under a random name; the original name is kept in the database."""
    return f"resumes/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class Position(models.Model):
    title = models.CharField(max_length=120)
    department = models.CharField(max_length=80, blank=True)
    location = models.CharField(max_length=80, blank=True)
    min_years = models.PositiveSmallIntegerField("minimum years", default=0)
    skills = models.JSONField(default=list)
    is_open = models.BooleanField("open", default=True)

    class Meta:
        ordering = ["-is_open", "title"]

    def __str__(self):
        return self.title


class Candidate(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "New"
        SHORTLISTED = "shortlisted", "Shortlisted"
        INTERVIEW = "interview", "Interviewing"
        HIRED = "hired", "Hired"
        REJECTED = "rejected", "Rejected"

    name = models.CharField(max_length=160)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    role = models.CharField(max_length=80, blank=True)
    years = models.FloatField(default=0)
    skills = models.JSONField(default=list)
    position = models.ForeignKey(Position, null=True, blank=True, on_delete=models.SET_NULL, related_name="candidates")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    resume = models.FileField(upload_to=resume_path)
    filename = models.CharField(max_length=255)
    text = models.TextField()
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created", "-id"]

    def __str__(self):
        return self.name

    @property
    def initials(self):
        words = self.name.split()
        return "".join(w[0] for w in (words[:1] + words[-1:] if len(words) > 1 else words)).upper()

    @property
    def score(self):
        """Share of the position's skills on the resume, or None without a position to compare to."""
        return match_score(self.skills, self.position.skills) if self.position and self.position.skills else None


class Question(models.Model):
    class Category(models.TextChoices):
        ROLE = "role", "Role"
        SKILL = "skill", "Skills"
        PROJECT = "project", "Projects"
        ACHIEVEMENT = "achievement", "Achievements"

    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="questions")
    category = models.CharField(max_length=20, choices=Category.choices)
    text = models.CharField(max_length=500)
    rating = models.PositiveSmallIntegerField(null=True, blank=True,
                                              validators=[MinValueValidator(1), MaxValueValidator(5)])
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.text
