from getpass import getpass

from django.contrib.auth import authenticate
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError
from rest_framework.exceptions import ValidationError
from types import SimpleNamespace

from core.models import Payroll, Project, Proposal, User
from core.serializers import ProposalSerializer
from core.services import ProposalPriorityService, ProposalReviewService


class Command(BaseCommand):
    help = "Start the Django-backed Encrypt terminal interface."

    def handle(self, *args, **options):
        username = input("Username: ").strip()
        user = authenticate(username=username, password=getpass("Password: "))
        if user is None:
            raise CommandError("Invalid username or password.")
        if not user.tenant_id:
            raise CommandError("This account is not assigned to a tenant.")

        self.stdout.write(f"Welcome, {user.first_name or user.username}.")
        if user.role == User.Role.ADMIN:
            self.admin_interface(user)
        else:
            self.talent_interface(user)

    def admin_interface(self, user):
        while True:
            self.stdout.write(
                "\n--- ADMIN DASHBOARD ---\n"
                "1. View tenant table\n"
                "2. Manage proposals\n"
                "3. Sign periodic employee\n"
                "4. Exit"
            )
            choice = input("Select an option: ").strip()
            if choice == "1":
                self.view_tenant_table(user)
            elif choice == "2":
                self.manage_proposals(user)
            elif choice == "3":
                self.sign_employee(user)
            elif choice == "4":
                return
            else:
                self.stderr.write("Choose an option from 1 to 4.")

    def view_tenant_table(self, user):
        table = input("Table (projects/proposals/payroll): ").strip().lower()
        if table == "projects":
            records = Project.objects.filter(tenant=user.tenant).values(
                "id", "title", "project_type", "budget_cap", "current_phase"
            )
        elif table == "proposals":
            records = Proposal.objects.filter(tenant=user.tenant).values(
                "id", "title", "project_type", "est_budget", "status"
            )
        elif table == "payroll":
            records = Payroll.objects.filter(user__tenant=user.tenant).values(
                "id", "user__username", "gross_pay", "tax_jurisdiction",
                "pay_frequency", "status",
            )
        else:
            self.stderr.write("Table not allowed. Choose projects, proposals, or payroll.")
            return
        for record in records:
            self.stdout.write(str(record))

    def manage_proposals(self, user):
        proposals = ProposalPriorityService.get_priority_queue(user.tenant)
        if not proposals:
            self.stdout.write("No pending proposals.")
            return
        for item in proposals:
            self.stdout.write(
                f'{item["id"]}: {item["title"]} | Priority Score: {item["priority_score"]}'
            )
        proposal_id = input("Proposal ID to review (blank to return): ").strip()
        if not proposal_id:
            return
        decision = input("Decision (approve/reject): ").strip().lower()
        decisions = {
            "approve": Proposal.Status.APPROVED,
            "reject": Proposal.Status.REJECTED,
        }
        try:
            proposal = ProposalReviewService.review(
                proposal_id=proposal_id,
                tenant=user.tenant,
                decision=decisions[decision],
            )
        except (KeyError, Proposal.DoesNotExist, ValueError) as exc:
            self.stderr.write(f"Proposal review failed: {exc}")
            return
        self.stdout.write(f"Proposal {proposal.pk} {proposal.status.lower()}.")

    def sign_employee(self, admin):
        username = input("Employee username: ").strip()
        email = input("Employee email: ").strip()
        password = getpass("Temporary password: ")
        try:
            employee = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                tenant=admin.tenant,
                role=User.Role.EMPLOYEE,
            )
        except IntegrityError:
            self.stderr.write("That username is already in use.")
            return
        self.stdout.write(f"Periodic employee '{employee.username}' created.")

    def talent_interface(self, user):
        while True:
            self.stdout.write(
                "\n--- TALENT DASHBOARD ---\n"
                "1. View my records\n"
                "2. Submit project proposal\n"
                "3. Exit"
            )
            choice = input("Select an option: ").strip()
            if choice == "1":
                self.view_own_records(user)
            elif choice == "2":
                self.submit_proposal(user)
            elif choice == "3":
                return
            else:
                self.stderr.write("Choose an option from 1 to 3.")

    def view_own_records(self, user):
        proposals = Proposal.objects.filter(
            tenant=user.tenant,
            submitted_by=user,
        ).values("id", "title", "project_type", "est_budget", "status")
        payroll = Payroll.objects.filter(user=user).values(
            "gross_pay", "tax_deduction", "national_insurance", "pension_cont", "status"
        )
        self.stdout.write(f"Proposals: {list(proposals)}")
        self.stdout.write(f"Payroll: {list(payroll)}")

    def submit_proposal(self, user):
        try:
            duration = int(input("Estimated duration (months): ").strip())
            budget = input("Estimated budget (GBP): ").strip()
        except ValueError:
            self.stderr.write("Duration must be a whole number.")
            return

        data = {
            "title": input("Project title: ").strip(),
            "project_type": input("Project type (TV/Video/Film): ").strip(),
            "genre": input("Genre: ").strip(),
            "duration": duration,
            "description": input("Description (max 250 characters): ").strip(),
            "est_budget": budget,
        }
        serializer = ProposalSerializer(
            data=data,
            context={"request": SimpleNamespace(user=user)},
        )
        if not serializer.is_valid():
            self.stderr.write(str(serializer.errors))
            return
        proposal = serializer.save()
        self.stdout.write(f"Proposal '{proposal.title}' submitted for admin review.")
