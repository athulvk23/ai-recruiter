from django.urls import path

from . import views

urlpatterns = [
    path("", views.upload, name="upload"),
    path("candidates/", views.candidates, name="candidates"),
    path("candidates/<int:pk>/", views.candidate, name="candidate"),
    path("candidates/<int:pk>/resume/", views.resume, name="resume"),
    path("candidates/<int:pk>/delete/", views.candidate_delete, name="candidate_delete"),
    path("questions/", views.generate, name="generate"),
    path("interviews/", views.interviews, name="interviews"),
    path("interviews/<int:pk>/", views.interview, name="interview"),
    path("reports/", views.reports, name="reports"),
    path("positions/", views.positions, name="positions"),
    path("positions/add/", views.position_edit, name="position_add"),
    path("positions/<int:pk>/", views.position_edit, name="position_edit"),
    path("users/", views.users, name="users"),
    path("users/add/", views.user_edit, name="user_add"),
    path("users/<int:pk>/", views.user_edit, name="user_edit"),
]
