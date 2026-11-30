from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from .models import Payroll, Project, Proposal, Tenant, User
from .services import ProposalPriorityService, UKPayrollCalculationService


class ProposalWorkflowTests(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(name="Encrypt", domain_restriction="encrypt.com")
        self.other_tenant = Tenant.objects.create(name="Other", domain_restriction="other.com")
        self.admin = User.objects.create_user(
            username="admin",
            email="admin@encrypt.com",
            password="Secure-test-password-9",
            tenant=self.tenant,
            role=User.Role.ADMIN,
        )
        self.creator = User.objects.create_user(
            username="creator",
            password="Secure-test-password-9",
            tenant=self.tenant,
            role=User.Role.CREATOR,
        )
        self.other_admin = User.objects.create_user(
            username="other-admin",
            password="Secure-test-password-9",
            tenant=self.other_tenant,
            role=User.Role.ADMIN,
        )
        self.client = APIClient()

    def create_proposal(self, tenant=None, submitted_by=None, **overrides):
        defaults = {
            "tenant": tenant or self.tenant,
            "submitted_by": submitted_by or self.creator,
            "title": "New Series",
            "project_type": "tv",
            "genre": "Drama",
            "duration": 6,
            "description": "A proposal",
            "est_budget": Decimal("80000.00"),
        }
        defaults.update(overrides)
        return Proposal.objects.create(**defaults)

    def test_priority_queue_prefers_tv_and_uses_heap_for_order(self):
        tv = self.create_proposal(title="TV", project_type="tv")
        video = self.create_proposal(title="Video", project_type="video")
        film = self.create_proposal(title="Film", project_type="film")

        self.assertGreater(
            ProposalPriorityService.calculate_priority_score(tv),
            ProposalPriorityService.calculate_priority_score(video),
        )
        self.assertGreater(
            ProposalPriorityService.calculate_priority_score(video),
            ProposalPriorityService.calculate_priority_score(film),
        )
        queue = ProposalPriorityService.get_priority_queue(self.tenant)
        self.assertEqual([item["title"] for item in queue], ["TV", "Video", "Film"])

    def test_proposal_submit_enforces_project_budget_limit(self):
        self.client.force_authenticate(self.creator)
        Project.objects.create(
            tenant=self.tenant,
            title="Approved project",
            budget_cap=Decimal("10000"),
        )
        response = self.client.post(
            "/api/proposals/submit/",
            {
                "title": "Over budget",
                "project_type": "tv",
                "genre": "Drama",
                "duration": 3,
                "description": "Too expensive",
                "est_budget": "10001",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Proposal.objects.exists())

    def test_queue_hides_score_and_foreign_tenant_proposals(self):
        own_proposal = self.create_proposal()
        self.create_proposal(
            tenant=self.other_tenant,
            submitted_by=self.other_admin,
            title="Private proposal",
        )
        self.client.force_authenticate(self.admin)

        response = self.client.get("/api/proposals/queue/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data["results"]], [own_proposal.pk])
        self.assertNotIn("priority_score", response.data["results"][0])

        foreign_score = self.client.get(
            f"/api/proposals/{Proposal.objects.get(title='Private proposal').pk}/priority/"
        )
        self.assertEqual(foreign_score.status_code, 404)

    def test_priority_score_is_revealed_only_by_scoped_endpoint(self):
        proposal = self.create_proposal()
        self.client.force_authenticate(self.admin)

        response = self.client.get(f"/api/proposals/{proposal.pk}/priority/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("priority_score", response.data)

    def test_approval_creates_tenant_project_once(self):
        proposal = self.create_proposal()
        self.client.force_authenticate(self.admin)

        response = self.client.post(
            f"/api/proposals/{proposal.pk}/review/",
            {"decision": Proposal.Status.APPROVED},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        proposal.refresh_from_db()
        project = Project.objects.get(pk=response.data["project_id"])
        self.assertEqual(proposal.status, Proposal.Status.APPROVED)
        self.assertEqual(project.tenant, self.tenant)
        self.assertEqual(project.budget_cap, proposal.est_budget)

        duplicate = self.client.post(
            f"/api/proposals/{proposal.pk}/review/",
            {"decision": Proposal.Status.APPROVED},
            format="json",
        )
        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(Project.objects.filter(tenant=self.tenant).count(), 1)

    def test_payroll_defaults_to_uk_jurisdiction(self):
        payroll = Payroll.objects.create(user=self.creator, gross_pay=Decimal("3000.00"))
        self.assertEqual(payroll.tax_jurisdiction, "GB")
        self.assertEqual(payroll.uk_nation, "ENG")
        self.assertEqual(payroll.tax_year, "2026/27")
        self.assertEqual(payroll.pay_frequency, Payroll.PayFrequency.MONTHLY)
        self.assertEqual(payroll.tax_deduction, Decimal("390.50"))
        self.assertEqual(payroll.national_insurance, Decimal("156.16"))

    def test_scottish_payroll_uses_scottish_income_tax_bands(self):
        tax, national_insurance = UKPayrollCalculationService.calculate(
            gross_pay=Decimal("3000.00"),
            pay_frequency=Payroll.PayFrequency.MONTHLY,
            uk_nation="SCT",
            tax_year="2026/27",
        )
        self.assertEqual(tax, Decimal("392.59"))
        self.assertEqual(national_insurance, Decimal("156.16"))

    def test_scottish_tax_keeps_lower_band_boundaries_fixed_during_allowance_taper(self):
        tax, _ = UKPayrollCalculationService.calculate(
            gross_pay=Decimal("10000.00"),
            pay_frequency=Payroll.PayFrequency.MONTHLY,
            uk_nation="SCT",
            tax_year="2026/27",
        )
        self.assertEqual(tax, Decimal("4519.34"))

    def test_payroll_update_fields_recalculates_only_for_calculation_inputs(self):
        payroll = Payroll.objects.create(user=self.creator, gross_pay=Decimal("3000.00"))
        original_tax = payroll.tax_deduction
        original_ni = payroll.national_insurance

        payroll.gross_pay = Decimal("5000.00")
        payroll.status = "PAID"
        payroll.save(update_fields=["status"])
        payroll.refresh_from_db()

        self.assertEqual(payroll.gross_pay, Decimal("3000.00"))
        self.assertEqual(payroll.tax_deduction, original_tax)
        self.assertEqual(payroll.national_insurance, original_ni)

        payroll.gross_pay = Decimal("4000.00")
        payroll.save(update_fields=["gross_pay"])
        payroll.refresh_from_db()
        self.assertEqual(payroll.tax_deduction, Decimal("590.50"))
        self.assertEqual(payroll.national_insurance, Decimal("236.16"))

    def test_negative_pay_is_rejected_by_model_validation_and_service(self):
        payroll = Payroll(user=self.creator, gross_pay=Decimal("-1.00"))
        with self.assertRaises(DjangoValidationError):
            payroll.full_clean()
        with self.assertRaises(ValueError):
            UKPayrollCalculationService.calculate(
                gross_pay=Decimal("-1.00"),
                pay_frequency=Payroll.PayFrequency.MONTHLY,
                uk_nation="ENG",
                tax_year="2026/27",
            )

    def test_session_login_requires_a_csrf_token(self):
        client = APIClient(enforce_csrf_checks=True)
        credentials = {
            "username": "creator",
            "password": "Secure-test-password-9",
        }

        rejected = client.post("/api/auth/login/", credentials, format="json")
        self.assertEqual(rejected.status_code, 403)

        client.get("/api/auth/csrf/")
        csrf_token = client.cookies["csrftoken"].value
        accepted = client.post(
            "/api/auth/login/",
            credentials,
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(accepted.status_code, 200)
