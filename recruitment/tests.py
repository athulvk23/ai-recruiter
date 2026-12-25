import shutil
import tempfile
from pathlib import Path

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.signals import request_finished
from django.db import close_old_connections
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Candidate, Position, Question

RESUME = b"""Priya Sharma
priya@example.com
Full Stack Developer with 4 years of experience
SKILLS
React, Node.js, Git
PROJECTS
Library System - tracks loans
"""


class AppTest(TestCase):
    def setUp(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        settings = override_settings(
            MEDIA_ROOT=media, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
        settings.enable()
        self.addCleanup(settings.disable)
        self.media = Path(media)
        self.people = {}
        for role in ("Admin", "HR", "Manager"):
            user = User.objects.create_user(role.lower(), password="pass-word-1")
            user.groups.add(Group.objects.get_or_create(name=role)[0])
            self.people[role] = user
        self.position = Position.objects.create(title="Full Stack Developer", skills=["react", "docker"])

    def sign_in(self, role):
        self.client.force_login(self.people[role])

    def upload(self, name="cv.txt", data=RESUME, **extra):
        return self.client.post(reverse("upload"), {
            "resumes": SimpleUploadedFile(name, data), "position": self.position.pk, **extra}, follow=True)

    def add(self):
        self.sign_in("HR")
        self.upload()
        return Candidate.objects.get()


class UploadTests(AppTest):
    def test_resume_becomes_a_scored_candidate(self):
        person = self.add()
        self.assertEqual((person.name, person.email, person.years), ("Priya Sharma", "priya@example.com", 4))
        self.assertEqual(person.score, 50)
        self.assertNotIn("cv", person.resume.name)

    def test_several_files_and_one_bad_one(self):
        self.sign_in("HR")
        response = self.client.post(reverse("upload"), {"resumes": [
            SimpleUploadedFile("a.txt", RESUME), SimpleUploadedFile("b.pdf", b"junk"), SimpleUploadedFile("c.exe", b"x")]}, follow=True)
        self.assertEqual(Candidate.objects.count(), 1)
        self.assertContains(response, "b.pdf: This file could not be read")
        self.assertContains(response, "c.exe: Unsupported file type")

    def test_no_file(self):
        self.sign_in("HR")
        self.assertContains(self.client.post(reverse("upload"), {}), "This field is required")

    def test_resume_text_is_escaped(self):
        self.sign_in("HR")
        self.upload(data=b"Eve Mallory\n<script>alert(1)</script>")
        self.assertNotContains(self.client.get(reverse("candidate", args=[Candidate.objects.get().pk])), "<script>alert(1)")

    def test_resume_downloads_and_is_removed_with_the_candidate(self):
        person = self.add()
        response = self.client.get(reverse("resume", args=[person.pk]))
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertEqual(b"".join(response.streaming_content), RESUME)
        # Closing a response also closes the database connection, which this test still needs
        request_finished.disconnect(close_old_connections)
        response.close()
        request_finished.connect(close_old_connections)
        self.client.post(reverse("candidate_delete", args=[person.pk]))
        self.assertFalse(Candidate.objects.exists())
        self.assertEqual([p for p in self.media.rglob("*") if p.is_file()], [])


class FilterTests(AppTest):
    def names(self, **query):
        return [c.name for c in self.client.get(reverse("candidates"), query).context["page"]]

    def test_filters(self):
        self.add()
        self.upload(data=b"Rahul Menon\nData Scientist\n8 years of experience\nSKILLS\nPython, Docker, React")
        self.assertEqual(self.names(), ["Rahul Menon", "Priya Sharma"])  # best match first
        self.assertEqual(self.names(skills="node.js"), ["Priya Sharma"])
        self.assertEqual(self.names(level="senior"), ["Rahul Menon"])
        self.assertEqual(self.names(min_score=60), ["Rahul Menon"])
        self.assertEqual(self.names(q="priya@"), ["Priya Sharma"])
        self.assertEqual(self.names(status="hired"), [])
        self.assertEqual(len(self.names(min_score="abc", page="99")), 2)


class InterviewTests(AppTest):
    def rate(self, person, **values):
        questions = list(person.questions.all())
        data = {"form-TOTAL_FORMS": len(questions), "form-INITIAL_FORMS": len(questions)}
        for i, q in enumerate(questions):
            data.update({f"form-{i}-id": q.pk, f"form-{i}-rating": "", f"form-{i}-notes": ""})
        data.update(values)
        return self.client.post(reverse("interview", args=[person.pk]), data, follow=True)

    def test_generate_rate_and_regenerate(self):
        person = self.add()
        make = lambda: self.client.post(reverse("generate"), {"candidate": person.pk, "count": 3}, follow=True)
        self.assertContains(make(), "Library System")
        self.assertEqual(person.questions.count(), 12)
        self.sign_in("Manager")
        self.assertContains(self.rate(person, **{"form-0-rating": "4", "form-0-notes": "Clear"}), "Average 4.0 / 5")
        person.refresh_from_db()
        self.assertEqual(person.status, "interview")
        self.sign_in("HR")
        make()
        self.assertEqual(person.questions.count(), 12)
        self.assertEqual(person.questions.get(rating=4).notes, "Clear")
        self.assertContains(self.client.get(reverse("reports")), "4.0 / 5")
        self.assertContains(self.client.get(reverse("interviews")), "1 of 12")

    def test_rating_must_be_in_range(self):
        person = self.add()
        self.client.post(reverse("generate"), {"candidate": person.pk, "count": 1})
        self.rate(person, **{"form-0-rating": "9"})
        self.assertFalse(Question.objects.exclude(rating=None).exists())


class AccessTests(AppTest):
    def test_everything_needs_sign_in(self):
        for name in ("upload", "candidates", "generate", "interviews", "reports", "positions", "users"):
            self.assertRedirects(self.client.get(reverse(name)), f"{reverse('login')}?next={reverse(name)}")

    def test_roles(self):
        person = self.add()
        allowed = {"generate": ("Admin", "HR"), "position_add": ("Admin", "HR"), "users": ("Admin",), "user_add": ("Admin",),
                   "candidates": ("Admin", "HR", "Manager"), "reports": ("Admin", "HR", "Manager")}
        for role in self.people:
            self.sign_in(role)
            for name, roles in allowed.items():
                self.assertEqual(self.client.get(reverse(name)).status_code, 200 if role in roles else 403, (role, name))
        self.sign_in("Manager")
        self.assertEqual(self.client.post(reverse("candidate_delete", args=[person.pk])).status_code, 403)
        self.client.post(reverse("candidate", args=[person.pk]), {"name": "Changed", "years": 1, "status": "hired"})
        person.refresh_from_db()
        self.assertEqual(person.name, "Priya Sharma")

    def test_account_without_a_role(self):
        self.client.force_login(User.objects.create_user("nobody"))
        self.assertContains(self.client.get(reverse("upload")), "no role yet", status_code=403)

    def test_login_and_logout(self):
        self.client.post(reverse("login"), {"username": "hr", "password": "wrong"})
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertRedirects(self.client.post(reverse("login"), {"username": "hr", "password": "pass-word-1"}), reverse("upload"))
        self.client.post(reverse("logout"))
        self.assertNotIn("_auth_user_id", self.client.session)


class ManagementTests(AppTest):
    def test_admin_manages_users(self):
        self.sign_in("Admin")
        data = {"username": "new", "role": "HR", "is_active": "on", "password": "short"}
        self.assertContains(self.client.post(reverse("user_add"), data), "too short")
        self.client.post(reverse("user_add"), {**data, "password": "violet-Tram-82"})
        user = User.objects.get(username="new")
        self.assertTrue(user.check_password("violet-Tram-82"))
        self.client.post(reverse("user_edit", args=[user.pk]), {"username": "new", "role": "Manager", "is_active": "on"})
        self.assertEqual([g.name for g in user.groups.all()], ["Manager"])
        self.assertTrue(User.objects.get(pk=user.pk).check_password("violet-Tram-82"))

    def test_last_admin_cannot_be_locked_out(self):
        self.sign_in("Admin")
        admin = self.people["Admin"]
        self.assertContains(self.client.post(reverse("user_edit", args=[admin.pk]), {"username": "admin", "role": "HR", "is_active": "on"}), "only active admin")

    def test_positions(self):
        self.sign_in("HR")
        self.client.post(reverse("position_add"), {"title": "Tester", "min_years": 0, "skills": "Selenium, selenium , SQL", "is_open": "on"})
        self.assertEqual(Position.objects.get(title="Tester").skills, ["selenium", "sql"])
        self.assertContains(self.client.get(reverse("position_edit", args=[self.position.pk])), "react, docker")

    def test_demo_data(self):
        call_command("seed_demo", verbosity=0)
        call_command("seed_demo", verbosity=0)
        self.assertEqual(Candidate.objects.count(), 3)
        self.sign_in("Admin")
        for name in ("upload", "candidates", "interviews", "reports", "positions", "users"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)
