from django.urls import path
from .views import (
    CsrfTokenView,
    ProposalPriorityView,
    ProposalQueueView,
    ProposalReviewView,
    ProposalSubmitView,
    SessionCurrentView,
    SessionLoginView,
    SessionLogoutView,
)

urlpatterns = [
    path("auth/csrf/", CsrfTokenView.as_view(), name="csrf-token"),
    path("auth/login/", SessionLoginView.as_view(), name="session-login"),
    path("auth/logout/", SessionLogoutView.as_view(), name="session-logout"),
    path("auth/me/", SessionCurrentView.as_view(), name="session-current"),
    path("proposals/submit/", ProposalSubmitView.as_view(), name="proposal-submit"),
    path("proposals/queue/", ProposalQueueView.as_view(), name="proposal-queue"),
    path(
        "proposals/<int:proposal_id>/priority/",
        ProposalPriorityView.as_view(),
        name="proposal-priority",
    ),
    path(
        "proposals/<int:proposal_id>/review/",
        ProposalReviewView.as_view(),
        name="proposal-review",
    ),
]