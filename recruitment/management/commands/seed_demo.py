from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand

from recruitment.models import Candidate, Position
from recruitment.services import add_candidate, make_questions

POSITIONS = [
    ("Full Stack Developer", "Engineering", "Remote", 3, ["react", "node.js", "typescript", "postgresql", "docker"]),
    ("Data Scientist", "Analytics", "Hybrid", 2, ["python", "machine learning", "sql", "pandas", "statistics"]),
]
RESUMES = {
    "priya_sharma.txt": (0, "Priya Sharma\npriya@example.com | +91 90000 00001\nFull Stack Developer with 4 years of experience\n"
                         "SKILLS\nReact, Node.js, TypeScript, PostgreSQL, Git\nPROJECTS\nLibrary Management System - tracks loans\n"
                         "ACHIEVEMENTS\nWinner, State Level Hackathon"),
    "rahul_menon.txt": (1, "Rahul Menon\nrahul@example.com\nData Scientist, 6 years of experience\nSKILLS\nPython, SQL, Pandas, Machine Learning, "
                        "Statistics, Tableau\nPROJECTS\nDemand Forecasting Model - weekly sales forecasts"),
    "meera_nair.txt": (0, "Meera Nair\nmeera@example.com\nFrontend Developer with 1 year of experience\nSKILLS\nHTML, CSS, JavaScript, React"),
}


class Command(BaseCommand):
    help = "Add fictional positions and candidates to try the app with. Does nothing if any candidates exist."

    def handle(self, **options):
        if Candidate.objects.exists():
            self.stdout.write("Candidates already exist, so nothing was added.")
            return
        positions = [Position.objects.get_or_create(title=t, defaults={
            "department": d, "location": l, "min_years": y, "skills": s})[0] for t, d, l, y, s in POSITIONS]
        for name, (index, text) in RESUMES.items():
            make_questions(add_candidate(ContentFile(text.encode(), name=name), positions[index]), 3)
        self.stdout.write(self.style.SUCCESS("Added 2 positions and 3 candidates."))
