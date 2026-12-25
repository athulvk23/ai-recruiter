from django import forms
from django.contrib.auth.models import Group, User
from django.contrib.auth.password_validation import validate_password

from .access import ADMIN, ROLES, role_of
from .models import Candidate, Position, Question

FIELD = ("w-full px-3 py-2 rounded-md bg-darkblue-700 border border-darkblue-600 text-gray-200 "
         "focus:outline-none focus:ring-2 focus:ring-darkgreen-400")


class Styled:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if not isinstance(field.widget, (forms.CheckboxInput, forms.FileInput)):
                field.widget.attrs.setdefault("class", FIELD)


class ManyFiles(forms.ClearableFileInput):
    allow_multiple_selected = True


class ResumesField(forms.FileField):
    def clean(self, data, initial=None):
        files = data if isinstance(data, (list, tuple)) else [data]
        return [super(ResumesField, self).clean(f, initial) for f in files if f] or super().clean(None, initial)


class UploadForm(Styled, forms.Form):
    resumes = ResumesField(widget=ManyFiles(attrs={"accept": ".pdf,.docx,.txt", "class": "sr-only", "id": "resumes"}))
    position = forms.ModelChoiceField(Position.objects.filter(is_open=True), required=False,
                                      empty_label="No position yet", label="Match against")


class PositionForm(Styled, forms.ModelForm):
    skills = forms.CharField(label="Required skills", help_text="Separate with commas, for example: Python, Django, SQL")

    class Meta:
        model = Position
        fields = ["title", "department", "location", "min_years", "skills", "is_open"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["skills"] = ", ".join(self.instance.skills)

    def clean_skills(self):
        skills = list(dict.fromkeys(s.strip().lower() for s in self.cleaned_data["skills"].split(",") if s.strip()))
        if not skills:
            raise forms.ValidationError("Enter at least one skill.")
        return skills


class CandidateForm(Styled, forms.ModelForm):
    class Meta:
        model = Candidate
        fields = ["name", "email", "phone", "years", "position", "status"]


class FilterForm(Styled, forms.Form):
    LEVELS = [("", "Any experience"), ("entry", "Entry (0-2 years)"), ("mid", "Mid (3-5 years)"), ("senior", "Senior (6+ years)")]
    SORTS = [("match", "Match score"), ("recent", "Most recent"), ("years", "Experience")]

    q = forms.CharField(required=False, label="Search", widget=forms.TextInput(attrs={"placeholder": "Name, email or resume text"}))
    position = forms.ModelChoiceField(Position.objects.all(), required=False, empty_label="All positions")
    status = forms.ChoiceField(required=False, choices=[("", "Any status"), *Candidate.Status.choices])
    level = forms.ChoiceField(required=False, choices=LEVELS, label="Experience")
    skills = forms.CharField(required=False, widget=forms.TextInput(attrs={"placeholder": "react, node.js"}))
    min_score = forms.IntegerField(required=False, min_value=0, max_value=100, label="Minimum match (%)")
    sort = forms.ChoiceField(required=False, choices=SORTS, label="Sort by")


class GenerateForm(Styled, forms.Form):
    candidate = forms.ModelChoiceField(Candidate.objects.all())
    count = forms.IntegerField(min_value=1, max_value=10, initial=5, label="Questions per category")


class RatingForm(Styled, forms.ModelForm):
    rating = forms.TypedChoiceField(choices=[("", "Not rated"), *[(n, f"{n} / 5") for n in range(1, 6)]],
                                    coerce=int, empty_value=None, required=False)

    class Meta:
        model = Question
        fields = ["rating", "notes"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 2, "placeholder": "Notes on the answer"})}


class UserForm(Styled, forms.ModelForm):
    role = forms.ChoiceField(choices=[(r, r) for r in ROLES])
    password = forms.CharField(required=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "is_active"]
        labels = {"is_active": "Can sign in"}
        help_texts = {"username": "", "is_active": ""}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["role"] = role_of(self.instance)
            self.fields["password"].help_text = "Leave empty to keep the current password."
        else:
            self.fields["password"].required = True

    def clean(self):
        data = super().clean()
        if data.get("password"):
            try:
                validate_password(data["password"], User(username=data.get("username", ""), email=data.get("email", "")))
            except forms.ValidationError as error:
                self.add_error("password", error)
        loses_admin = data.get("role") != ADMIN or not data.get("is_active")
        if self.instance.pk and role_of(self.instance) == ADMIN and loses_admin:
            others = [u for u in User.objects.filter(is_active=True).exclude(pk=self.instance.pk) if role_of(u) == ADMIN]
            if not others:
                raise forms.ValidationError("This is the only active admin, so it must stay an active admin.")
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        role = self.cleaned_data["role"]
        if self.cleaned_data["password"]:
            user.set_password(self.cleaned_data["password"])
        user.is_superuser = user.is_superuser and role == ADMIN
        user.save()
        user.groups.remove(*user.groups.filter(name__in=ROLES))
        user.groups.add(Group.objects.get_or_create(name=role)[0])
        return user
