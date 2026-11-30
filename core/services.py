# core/services.py - business and algo logic
import heapq
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.db.models import Max

from .dao.proposals import ProposalDAO
from .models import AuditLog, Project, Proposal


class UKPayrollCalculationService:
    PERSONAL_ALLOWANCE = Decimal("12570")
    ALLOWANCE_TAPER_START = Decimal("100000")
    SCOTTISH_BANDS = (
        (Decimal("16537"), Decimal("0.19")),
        (Decimal("29526"), Decimal("0.20")),
        (Decimal("43662"), Decimal("0.21")),
        (Decimal("75000"), Decimal("0.42")),
        (Decimal("125140"), Decimal("0.45")),
        (None, Decimal("0.48")),
    )

    @classmethod
    def calculate(cls, gross_pay, pay_frequency, uk_nation, tax_year):
        if tax_year != "2026/27":
            raise ValueError(f"Unsupported UK tax year: {tax_year}")
        gross = Decimal(gross_pay)
        if gross < 0:
            raise ValueError("Gross pay cannot be negative.")
        if pay_frequency == "WEEKLY":
            periods = 52
            ni_primary_threshold = Decimal("242")
            ni_upper_earnings_limit = Decimal("967")
        elif pay_frequency == "MONTHLY":
            periods = 12
            ni_primary_threshold = Decimal("1048")
            ni_upper_earnings_limit = Decimal("4189")
        else:
            raise ValueError(f"Unsupported pay frequency: {pay_frequency}")

        annual_income = gross * periods
        personal_allowance = cls.PERSONAL_ALLOWANCE
        if annual_income > cls.ALLOWANCE_TAPER_START:
            personal_allowance = max(
                Decimal("0"),
                personal_allowance - (annual_income - cls.ALLOWANCE_TAPER_START) / 2,
            )
        taxable_income = max(Decimal("0"), annual_income - personal_allowance)
        if uk_nation == "SCT":
            fixed_taxable_boundaries = (
                Decimal("3967"),
                Decimal("16956"),
                Decimal("31092"),
                Decimal("62430"),
            )
            bands = tuple(
                (boundary, cls.SCOTTISH_BANDS[index][1])
                for index, boundary in enumerate(fixed_taxable_boundaries)
            ) + (
                (Decimal("125140") - personal_allowance, Decimal("0.45")),
                (None, Decimal("0.48")),
            )
        else:
            bands = (
                (Decimal("37700"), Decimal("0.20")),
                (Decimal("125140") - personal_allowance, Decimal("0.40")),
                (None, Decimal("0.45")),
            )

        annual_tax = Decimal("0")
        lower_limit = Decimal("0")
        for upper_limit, rate in bands:
            band_income = (
                max(Decimal("0"), taxable_income - lower_limit)
                if upper_limit is None
                else max(Decimal("0"), min(taxable_income, upper_limit) - lower_limit)
            )
            annual_tax += band_income * rate
            if upper_limit is None or taxable_income <= upper_limit:
                break
            lower_limit = upper_limit

        ni_at_main_rate = max(
            Decimal("0"),
            min(gross, ni_upper_earnings_limit) - ni_primary_threshold,
        )
        ni_above_upper_limit = max(Decimal("0"), gross - ni_upper_earnings_limit)
        national_insurance = ni_at_main_rate * Decimal("0.08") + ni_above_upper_limit * Decimal("0.02")
        pennies = Decimal("0.01")
        return (
            (annual_tax / periods).quantize(pennies, rounding=ROUND_HALF_UP),
            national_insurance.quantize(pennies, rounding=ROUND_HALF_UP),
        )


def normalize_project_type(value):
    normalized = str(value or "").strip().lower()
    if normalized in {"tv", "tv series", "series"}:
        return "tv"
    if normalized in {"video", "video project"}:
        return "video"
    if normalized in {"film", "movie", "feature"}:
        return "film"
    return normalized or "undefined"

class ProposalPriorityService:
    
    @staticmethod
    def calculate_priority_score(proposal: Proposal) -> int:
        score = 100
        proj_type = normalize_project_type(proposal.project_type)
        
        # Priority deductions based on project type rules
        if proj_type == "tv":
            score -= 0
        elif proj_type == "video":
            score -= 10
        elif proj_type == "film":
            score -= 20
        else:
            score -= 15

        budget = int(proposal.est_budget)
        score -= min(int(budget // 10000), 20)
        score -= min(proposal.duration, 10)

        genre_bonus = {"drama": 3, "comedy": 2, "action": 1}
        score += genre_bonus.get(proposal.genre.lower(), 0)

        title_penalty = min(10, len(proposal.title) // 10)
        score -= title_penalty

        max_budget = getattr(proposal, "budget_limit", None)
        if max_budget is not None and max_budget > 0:
            score -= min(5, max(0, budget // max(1000, int(max_budget) // 10)))

        return max(0, score)

    @classmethod
    def get_priority_queue(cls, tenant, proposals=None):
        """
        Dynamically extracts pending proposals from PostgreSQL, builds an in-memory heap,
        and outputs a sorted priority payload without relying on permanent RAM state.
        """
        pending_proposals = (
            proposals if proposals is not None else ProposalDAO.pending_for_tenant(tenant)
        )
        max_budget = Project.objects.filter(tenant=tenant).aggregate(
            max_budget=Max("budget_cap")
        )["max_budget"]
        proposal_heap = []

        for counter, proposal in enumerate(pending_proposals):
            proposal.budget_limit = max_budget
            score = cls.calculate_priority_score(proposal)
            # Tuple priority trick: (-score, counter, proposal_obj)
            heapq.heappush(proposal_heap, (-score, counter, proposal))

        sorted_list = []
        while proposal_heap:
            neg_score, _, proposal = heapq.heappop(proposal_heap)
            sorted_list.append({
                "id": proposal.id,
                "title": proposal.title,
                "submitted_by": proposal.submitted_by.username,
                "priority_score": -neg_score,
                "est_budget": proposal.est_budget,
                "created_at": proposal.created_at,
            })
            
        return sorted_list


class ProposalReviewService:
    @staticmethod
    @transaction.atomic
    def review(proposal_id, tenant, decision):
        proposal = Proposal.objects.select_for_update().get(
            pk=proposal_id,
            tenant=tenant,
        )
        if proposal.status != Proposal.Status.PENDING:
            raise ValueError("Only pending proposals can be reviewed.")

        if decision == Proposal.Status.APPROVED:
            project = Project.objects.create(
                tenant=tenant,
                title=proposal.title,
                project_type=proposal.project_type,
                genre=proposal.genre,
                budget_cap=proposal.est_budget,
            )
            proposal.approved_project = project
        elif decision != Proposal.Status.REJECTED:
            raise ValueError("Decision must be APPROVED or REJECTED.")

        proposal.status = decision
        proposal.save(update_fields=["status", "approved_project"])
        AuditLog.objects.create(
            tenant=tenant,
            project=proposal.approved_project,
            change_type=f"PROPOSAL_{decision}",
            new_value=f"Proposal {proposal.pk}: {proposal.title}",
        )
        return proposal