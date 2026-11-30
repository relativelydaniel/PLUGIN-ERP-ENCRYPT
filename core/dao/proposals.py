from core.models import Proposal


class ProposalDAO:
    @staticmethod
    def for_tenant(tenant):
        return Proposal.objects.filter(tenant=tenant).select_related("submitted_by", "tenant")

    @classmethod
    def pending_for_tenant(cls, tenant):
        return cls.for_tenant(tenant).filter(status=Proposal.Status.PENDING)

    @classmethod
    def get_for_tenant(cls, tenant, proposal_id):
        return cls.for_tenant(tenant).get(pk=proposal_id)
