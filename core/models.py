from django.db import models
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from decimal import Decimal


class UKNation(models.TextChoices):
    ENGLAND = "ENG", "England"
    WALES = "WLS", "Wales"
    NORTHERN_IRELAND = "NIR", "Northern Ireland"
    SCOTLAND = "SCT", "Scotland"


class Tenant(models.Model):
    name = models.CharField(max_length=255, unique=True)
    domain_restriction = models.CharField(max_length=100, help_text="e.g., encrypt.com")
    currency_default = models.CharField(max_length=3, default="GBP")

    def __str__(self):
        return self.name

class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = 'ADMIN', 'Admin / In-house Head'
        CREATOR = 'CREATOR', 'Talent / Creator'
        EMPLOYEE = 'EMPLOYEE', 'Periodic Employee / Rotating Subcontractor'

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, null=True, blank=True, related_name="users")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.EMPLOYEE)
    uk_nation = models.CharField(max_length=3, choices=UKNation.choices, default=UKNation.ENGLAND)
    is_ex_talent = models.BooleanField(default=False)

    def clean(self):
        super().clean()
        domain = self.tenant.domain_restriction.lstrip("@").lower() if self.tenant else ""
        if self.role == self.Role.ADMIN and domain and not self.email.lower().endswith(f"@{domain}"):
            raise ValidationError(f"Admins for this tenant must use @{self.tenant.domain_restriction}")

class Project(models.Model):
    class Phase(models.TextChoices):
        NOT_STARTED = 'NOT_STARTED', 'Not Started'
        PRODUCTION = 'PRODUCTION', 'Filming and Production'
        APPROVED = 'APPROVED', 'Approved / Complete'

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="projects")
    title = models.CharField(max_length=255)
    project_type = models.CharField(max_length=50, default="tv")
    genre = models.CharField(max_length=50, blank=True)
    budget_cap = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('500000.00'))
    production_costs = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    gross_revenue = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    current_phase = models.CharField(max_length=50, choices=Phase.choices, default=Phase.NOT_STARTED)

    def __str__(self):
        return f"[{self.tenant.name}] {self.title}"

class Pod(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE)
    admins = models.ManyToManyField(User, limit_choices_to={'role': User.Role.ADMIN}, related_name="admin_pods")
    creators = models.ManyToManyField(User, limit_choices_to={'role': User.Role.CREATOR}, related_name="creator_pods")
    projects = models.ManyToManyField(Project, related_name="pod_assignments")

class Proposal(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="proposals")
    title = models.CharField(max_length=60)
    project_type = models.CharField(max_length=50)
    genre = models.CharField(max_length=50)
    duration = models.IntegerField(help_text="Duration in months")
    description = models.TextField(max_length=250)
    est_budget = models.DecimalField(max_digits=12, decimal_places=2)
    submitted_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="proposals")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    approved_project = models.OneToOneField(
        Project, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="source_proposal",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def clean(self):
        super().clean()
        if self.tenant_id and self.submitted_by_id and self.submitted_by.tenant_id != self.tenant_id:
            raise ValidationError("The submitter and proposal must belong to the same tenant.")


class Payroll(models.Model):
    class PayFrequency(models.TextChoices):
        WEEKLY = "WEEKLY", "Weekly"
        MONTHLY = "MONTHLY", "Monthly"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="payrolls")
    gross_pay = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )
    tax_deduction = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    national_insurance = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    pension_cont = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    tax_jurisdiction = models.CharField(max_length=2, default="GB")
    uk_nation = models.CharField(max_length=3, choices=UKNation.choices, blank=True, default="")
    tax_year = models.CharField(
        max_length=7,
        choices=[("2026/27", "2026/27")],
        default="2026/27",
    )
    pay_frequency = models.CharField(
        max_length=10, choices=PayFrequency.choices, default=PayFrequency.MONTHLY,
    )
    status = models.CharField(max_length=20, default="PENDING")
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def net_pay(self):
        return self.gross_pay - (self.tax_deduction + self.national_insurance + self.pension_cont)

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        if update_fields is None:
            should_calculate = True
        else:
            update_fields = set(update_fields)
            kwargs["update_fields"] = update_fields
            calculation_inputs = {
                "gross_pay",
                "pay_frequency",
                "uk_nation",
                "tax_year",
                "user",
                "user_id",
            }
            should_calculate = bool(update_fields.intersection(calculation_inputs))

        if should_calculate:
            from .services import UKPayrollCalculationService

            if not self.uk_nation:
                self.uk_nation = self.user.uk_nation
                if update_fields is not None:
                    update_fields.add("uk_nation")
            self.tax_deduction, self.national_insurance = UKPayrollCalculationService.calculate(
                gross_pay=self.gross_pay,
                pay_frequency=self.pay_frequency,
                uk_nation=self.uk_nation,
                tax_year=self.tax_year,
            )
            if update_fields is not None:
                update_fields.update({"tax_deduction", "national_insurance"})
        super().save(*args, **kwargs)


class AuditLog(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="audit_logs")
    project = models.ForeignKey(Project, on_delete=models.CASCADE, null=True, blank=True)
    change_type = models.CharField(max_length=50)
    old_value = models.TextField(blank=True, null=True)
    new_value = models.TextField(blank=True, null=True)
    timestamp = models.DateTimeField(auto_now_add=True)
