# core/services.py - business and algo logic
import heapq
from django.db import transaction
from django.db.models import Max

from .dao.proposals import ProposalDAO
from .models import AuditLog, Project, Proposal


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