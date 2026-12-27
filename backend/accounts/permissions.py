from rest_framework.permissions import BasePermission

ADMIN = "ADMIN"
ANALYST = "ANALYST"

def role_for_user(user):
    if not user.is_authenticated or not user.is_active:
        return None
    if user.is_superuser or user.groups.filter(name=ADMIN).exists():
        return ADMIN
    if user.groups.filter(name=ANALYST).exists():
        return ANALYST
    return None

class IsOperator(BasePermission):
    message = "An ADMIN or ANALYST role is required."

    def has_permission(self, request, view):
        return role_for_user(request.user) in (ADMIN, ANALYST)

class IsAdministrator(BasePermission):
    message = "An ADMIN role is required."

    def has_permission(self, request, view):
        return role_for_user(request.user) == ADMIN
