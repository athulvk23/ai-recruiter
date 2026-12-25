"""Who can do what.

Admin    everything, including user accounts
HR       positions, resumes, questions and interviews
Manager  view candidates, score interviews and read reports
"""
from functools import wraps

from django.core.exceptions import PermissionDenied

ADMIN, HR, MANAGER = "Admin", "HR", "Manager"
ROLES = (ADMIN, HR, MANAGER)


def role_of(user):
    if not user.is_authenticated:
        return ""
    if user.is_superuser:
        return ADMIN
    group = user.groups.filter(name__in=ROLES).first()
    return group.name if group else ""


def allow(*roles):
    def decorate(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if role_of(request.user) not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapped
    return decorate


staff_only = allow(*ROLES)
recruiters = allow(ADMIN, HR)
admins = allow(ADMIN)


SECTIONS = {"candidate": "candidates", "interview": "interviews", "position_add": "positions",
            "position_edit": "positions", "user_add": "users", "user_edit": "users"}


def access(request):
    """Template context: the signed-in user's role and what to show them."""
    role = role_of(request.user) if hasattr(request, "user") else ""
    page = request.resolver_match.url_name if request.resolver_match else ""
    return {"active": SECTIONS.get(page, page), "role": role, "can_recruit": role in (ADMIN, HR), "is_admin": role == ADMIN}
