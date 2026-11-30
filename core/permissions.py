from rest_framework.permissions import BasePermission


class IsTenantAdmin(BasePermission):
    message = "Tenant administrator access is required."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.role == user.Role.ADMIN
            and user.tenant_id
        )
