from django.contrib.auth import authenticate, login, logout
from django.db.models import Max
from django.http import Http404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie, csrf_protect
from rest_framework import generics, permissions, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from .dao.proposals import ProposalDAO
from .filters import ProposalFilter
from .models import Project, Proposal
from .permissions import IsTenantAdmin
from .serializers import ProposalSerializer
from .services import ProposalPriorityService, ProposalReviewService


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfTokenView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        return Response({"detail": "CSRF cookie set."})


@method_decorator(csrf_protect, name="dispatch")
class SessionLoginView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        username = request.data.get("username")
        password = request.data.get("password")
        if not isinstance(username, str) or not isinstance(password, str):
            return Response(
                {"detail": "Username and password are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user = authenticate(request, username=username, password=password)
        if user is None:
            return Response(
                {"detail": "Invalid username or password."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not user.tenant_id:
            return Response(
                {"detail": "This account is not assigned to a tenant."},
                status=status.HTTP_403_FORBIDDEN,
            )
        login(request, user)
        return Response({"username": user.username, "role": user.role})


class SessionLogoutView(APIView):
    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SessionCurrentView(APIView):
    def get(self, request):
        return Response({"username": request.user.username, "role": request.user.role})


class ProposalSubmitView(generics.CreateAPIView):
    serializer_class = ProposalSerializer
    permission_classes = [permissions.IsAuthenticated]

    def perform_create(self, serializer):
        if not self.request.user.tenant_id:
            raise PermissionDenied("Your account is not assigned to a tenant.")
        serializer.save()


class ProposalQueueView(generics.ListAPIView):
    serializer_class = ProposalSerializer
    permission_classes = [IsTenantAdmin]
    filterset_class = ProposalFilter

    def get_queryset(self):
        tenant = self.request.user.tenant
        if self.request.query_params.get("status"):
            return ProposalDAO.for_tenant(tenant)
        return ProposalDAO.pending_for_tenant(tenant)

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        ranked = ProposalPriorityService.get_priority_queue(
            tenant=request.user.tenant,
            proposals=queryset,
        )
        results = [
            {
                "id": item["id"],
                "title": item["title"],
                "submitted_by": item["submitted_by"],
                "est_budget": item["est_budget"],
                "created_at": item["created_at"],
            }
            for item in ranked
        ]
        return Response({"results": results})


class ProposalPriorityView(APIView):
    permission_classes = [IsTenantAdmin]

    def get(self, request, proposal_id):
        try:
            proposal = ProposalDAO.get_for_tenant(request.user.tenant, proposal_id)
        except Proposal.DoesNotExist as exc:
            raise Http404 from exc

        budget_limit = Project.objects.filter(tenant=request.user.tenant).aggregate(
            max_budget=Max("budget_cap")
        )["max_budget"]
        proposal.budget_limit = budget_limit
        return Response(
            {"priority_score": ProposalPriorityService.calculate_priority_score(proposal)}
        )


class ProposalReviewView(APIView):
    permission_classes = [IsTenantAdmin]

    def post(self, request, proposal_id):
        decision = request.data.get("decision")
        try:
            proposal = ProposalReviewService.review(
                proposal_id=proposal_id,
                tenant=request.user.tenant,
                decision=decision,
            )
        except Proposal.DoesNotExist as exc:
            raise Http404 from exc
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "id": proposal.pk,
                "status": proposal.status,
                "project_id": proposal.approved_project_id,
            }
        )
