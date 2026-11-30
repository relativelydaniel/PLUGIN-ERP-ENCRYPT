from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import AuditLog, Payroll, Tenant, User, Proposal, Project, Pod


class TenantScopedAdminMixin:
    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.user.is_superuser:
            return queryset
        if not request.user.tenant_id:
            return queryset.none()
        if self.model is Tenant:
            return queryset.filter(pk=request.user.tenant_id)
        if self.model is Payroll:
            return queryset.filter(user__tenant_id=request.user.tenant_id)
        return queryset.filter(tenant_id=request.user.tenant_id)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if not request.user.is_superuser and request.user.tenant_id:
            if db_field.remote_field.model is Tenant:
                kwargs["queryset"] = Tenant.objects.filter(pk=request.user.tenant_id)
            elif db_field.remote_field.model is User:
                kwargs["queryset"] = User.objects.filter(tenant_id=request.user.tenant_id)
            elif db_field.remote_field.model is Project:
                kwargs["queryset"] = Project.objects.filter(tenant_id=request.user.tenant_id)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if not request.user.is_superuser and request.user.tenant_id:
            if db_field.remote_field.model is User:
                kwargs["queryset"] = User.objects.filter(tenant_id=request.user.tenant_id)
            elif db_field.remote_field.model is Project:
                kwargs["queryset"] = Project.objects.filter(tenant_id=request.user.tenant_id)
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        if not request.user.is_superuser and hasattr(obj, "tenant_id"):
            obj.tenant_id = request.user.tenant_id
        super().save_model(request, obj, form, change)


@admin.register(User)
class CustomUserAdmin(TenantScopedAdminMixin, UserAdmin):
    """Custom User Admin to display Tenant and Role attributes."""

    fieldsets = UserAdmin.fieldsets + (
        ("Encrypt Workspace Info", {"fields": ("tenant", "role", "uk_nation")}),
    )
    list_display = [
        "username",
        "email",
        "role",
        "tenant",
        "is_staff",
        "is_superuser",
    ]
    list_filter = ["role", "tenant", "is_staff"]


@admin.register(Tenant)
class TenantAdmin(TenantScopedAdminMixin, admin.ModelAdmin):
    list_display = ["name", "domain_restriction", "currency_default"]

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(Project)
class ProjectAdmin(TenantScopedAdminMixin, admin.ModelAdmin):
    list_display = ["title", "tenant", "project_type", "budget_cap", "current_phase"]
    list_filter = ["tenant", "project_type", "current_phase"]


@admin.register(Proposal)
class ProposalAdmin(TenantScopedAdminMixin, admin.ModelAdmin):
    list_display = [
        "title",
        "tenant",
        "project_type",
        "genre",
        "submitted_by",
        "est_budget",
        "status",
    ]
    list_filter = ["tenant", "project_type", "genre", "status"]
    search_fields = ["title", "description"]


@admin.register(Pod)
class PodAdmin(TenantScopedAdminMixin, admin.ModelAdmin):
    list_display = ["id", "tenant"]


@admin.register(Payroll)
class PayrollAdmin(TenantScopedAdminMixin, admin.ModelAdmin):
    list_display = ["user", "gross_pay", "uk_nation", "tax_year", "pay_frequency", "status"]
    list_filter = ["tax_jurisdiction", "pay_frequency", "status"]
    readonly_fields = ["tax_deduction", "national_insurance"]


@admin.register(AuditLog)
class AuditLogAdmin(TenantScopedAdminMixin, admin.ModelAdmin):
    list_display = ["project", "change_type", "timestamp"]
    list_filter = ["change_type"]

