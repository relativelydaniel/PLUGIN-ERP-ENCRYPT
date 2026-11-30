import django_filters

from .models import Proposal


class ProposalFilter(django_filters.FilterSet):
    project_type = django_filters.CharFilter(lookup_expr="iexact")
    genre = django_filters.CharFilter(lookup_expr="iexact")
    status = django_filters.ChoiceFilter(choices=Proposal.Status.choices)
    submitted_by = django_filters.CharFilter(
        field_name="submitted_by__username",
        lookup_expr="iexact",
    )
    created_after = django_filters.IsoDateTimeFilter(field_name="created_at", lookup_expr="gte")
    created_before = django_filters.IsoDateTimeFilter(field_name="created_at", lookup_expr="lte")

    class Meta:
        model = Proposal
        fields = ["project_type", "genre", "status", "submitted_by"]
