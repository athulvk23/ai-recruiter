from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q
from django.forms import modelformset_factory
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .access import admins, recruiters, role_of, staff_only
from .forms import CandidateForm, FilterForm, GenerateForm, PositionForm, RatingForm, UploadForm, UserForm
from .models import Candidate, Position, Question
from .services import add_candidate, make_questions


@staff_only
def upload(request):
    if role_of(request.user) == "Manager":
        return redirect("candidates")
    form = UploadForm(request.POST, request.FILES) if request.method == "POST" else UploadForm()
    if request.method == "POST" and form.is_valid():
        added = []
        for file in form.cleaned_data["resumes"]:
            try:
                added.append(add_candidate(file, form.cleaned_data["position"]))
            except ValueError as error:
                messages.error(request, f"{file.name}: {error}")
        if added:
            messages.success(request, f"Added {', '.join(c.name for c in added)}.")
        return redirect("upload")
    positions = Position.objects.filter(is_open=True).annotate(applicants=Count("candidates"))
    recent = Candidate.objects.select_related("position")[:5]
    return render(request, "recruitment/upload.html", {"form": form, "recent": recent, "positions": positions})


@staff_only
def candidates(request):
    form = FilterForm(request.GET)
    found = Candidate.objects.select_related("position")
    f = form.cleaned_data if form.is_valid() else {}
    if f.get("q"):
        found = found.filter(Q(name__icontains=f["q"]) | Q(email__icontains=f["q"]) | Q(text__icontains=f["q"]))
    if f.get("position"):
        found = found.filter(position=f["position"])
    if f.get("status"):
        found = found.filter(status=f["status"])
    if f.get("level"):
        found = found.filter(**{"entry": {"years__lt": 3}, "mid": {"years__gte": 3, "years__lt": 6}, "senior": {"years__gte": 6}}[f["level"]])
    rows = list(found)
    # Skills and scores are derived from JSON, so these run in Python on every database.
    wanted = {s.strip().lower() for s in f.get("skills", "").split(",") if s.strip()}
    if wanted:
        rows = [c for c in rows if wanted <= set(c.skills)]
    if f.get("min_score"):
        rows = [c for c in rows if (c.score or 0) >= f["min_score"]]
    sort = f.get("sort") or "match"
    if sort == "match":
        rows.sort(key=lambda c: -1 if c.score is None else c.score, reverse=True)
    elif sort == "years":
        rows.sort(key=lambda c: c.years, reverse=True)
    page = Paginator(rows, 10).get_page(request.GET.get("page"))
    query = request.GET.copy()
    query.pop("page", None)
    return render(request, "recruitment/candidates.html", {"form": form, "page": page, "query": query.urlencode()})


@staff_only
def candidate(request, pk):
    person = get_object_or_404(Candidate.objects.select_related("position"), pk=pk)
    can_edit = role_of(request.user) != "Manager"
    form = CandidateForm(request.POST or None, instance=person) if can_edit else None
    if request.method == "POST" and form and form.is_valid():
        form.save()
        messages.success(request, "Changes saved.")
        return redirect("candidate", pk)
    required = person.position.skills if person.position else []
    return render(request, "recruitment/candidate.html", {
        "person": person, "form": form, "missing": [s for s in required if s not in person.skills], "required": required})


@staff_only
def resume(request, pk):
    person = get_object_or_404(Candidate, pk=pk)
    # Always a download: an uploaded file is never rendered on this site.
    return FileResponse(person.resume.open("rb"), as_attachment=True, filename=person.filename)


@recruiters
@require_POST
def candidate_delete(request, pk):
    person = get_object_or_404(Candidate, pk=pk)
    file = person.resume
    person.delete()
    file.delete(save=False)
    messages.success(request, f"Deleted {person.name} and their resume.")
    return redirect("candidates")


@recruiters
def generate(request):
    form = GenerateForm(request.POST or None, initial={"candidate": request.GET.get("candidate")})
    if request.method == "POST" and form.is_valid():
        person = form.cleaned_data["candidate"]
        make_questions(person, form.cleaned_data["count"])
        messages.success(request, f"Questions are ready for {person.name}.")
        return redirect("interview", person.pk)
    return render(request, "recruitment/generate.html", {"form": form})


@staff_only
def interviews(request):
    people = Candidate.objects.select_related("position").annotate(
        total=Count("questions"), rated=Count("questions__rating"), average=Avg("questions__rating")).filter(total__gt=0)
    return render(request, "recruitment/interviews.html", {"people": people})


@staff_only
def interview(request, pk):
    person = get_object_or_404(Candidate.objects.select_related("position"), pk=pk)
    Ratings = modelformset_factory(Question, form=RatingForm, extra=0)
    formset = Ratings(request.POST or None, queryset=person.questions.all())
    if request.method == "POST" and formset.is_valid():
        formset.save()
        if person.status in (Candidate.Status.NEW, Candidate.Status.SHORTLISTED) and person.questions.exclude(rating=None).exists():
            person.status = Candidate.Status.INTERVIEW
            person.save(update_fields=["status"])
        messages.success(request, "Interview saved.")
        return redirect("interview", pk)
    average = person.questions.aggregate(value=Avg("rating"))["value"]
    return render(request, "recruitment/interview.html", {"person": person, "formset": formset, "average": average})


@staff_only
def reports(request):
    counts = dict(Candidate.objects.order_by().values_list("status").annotate(n=Count("id")))
    total = sum(counts.values())
    statuses = [{"label": label, "count": counts.get(value, 0), "percent": round(100 * counts.get(value, 0) / total) if total else 0}
                for value, label in Candidate.Status.choices]
    positions = []
    for position in Position.objects.prefetch_related("candidates"):
        people = list(position.candidates.all())
        scores = [c.score for c in people if c.score is not None]
        positions.append({"position": position, "applicants": len(people),
                          "hired": sum(c.status == Candidate.Status.HIRED for c in people),
                          "average": round(sum(scores) / len(scores)) if scores else None})
    top = [c for c in Candidate.objects.select_related("position").annotate(average=Avg("questions__rating"))
           .exclude(average=None).order_by("-average")[:5]]
    return render(request, "recruitment/reports.html", {"statuses": statuses, "total": total, "positions": positions, "top": top})


@staff_only
def positions(request):
    return render(request, "recruitment/positions.html", {"positions": Position.objects.annotate(applicants=Count("candidates"))})


@recruiters
def position_edit(request, pk=None):
    item = get_object_or_404(Position, pk=pk) if pk else None
    form = PositionForm(request.POST or None, instance=item)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Position saved.")
        return redirect("positions")
    return render(request, "recruitment/form.html", {
        "form": form, "title": "Edit Position" if item else "Add Position", "back": "positions"})


@admins
def users(request):
    people = [{"user": u, "role": role_of(u) or "None"} for u in User.objects.prefetch_related("groups").order_by("username")]
    return render(request, "recruitment/users.html", {"people": people})


@admins
def user_edit(request, pk=None):
    account = get_object_or_404(User, pk=pk) if pk else None
    form = UserForm(request.POST or None, instance=account)
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        if saved == request.user:
            update_session_auth_hash(request, saved)
        messages.success(request, "User saved.")
        return redirect("users")
    return render(request, "recruitment/form.html", {
        "form": form, "title": "Edit User" if account else "Add New User", "back": "users"})
