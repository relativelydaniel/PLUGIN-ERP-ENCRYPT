"""Compatibility imports for the proposal-priority logic now owned by Django."""

from core.services import ProposalPriorityService, normalize_project_type


class ManagementSystem:
    def __init__(self, *args, **kwargs):
        self.current_user = None
        self.current_user_type = None
        self.current_user_first_name = None

    def get_current_username(self):
        return self.current_user or getattr(self, "username", None) or "Unknown"

    @staticmethod
    def priority_score(proposal):
        return ProposalPriorityService.calculate_priority_score(proposal)

    @staticmethod
    def _normalize_project_type(project_type):
        return normalize_project_type(project_type)
