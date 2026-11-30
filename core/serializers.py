from decimal import Decimal

from django.db.models import Max
from rest_framework import serializers

from .models import Project, Proposal
from .services import normalize_project_type


class ProposalSerializer(serializers.ModelSerializer):
    project_type = serializers.CharField(max_length=50)
    duration = serializers.IntegerField(min_value=1)
    est_budget = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0"))

    class Meta:
        model = Proposal
        fields = [
            "id", "title", "project_type", "genre", "duration", "description",
            "est_budget", "status", "created_at",
        ]
        read_only_fields = ["id", "status", "created_at"]

    def validate_project_type(self, value):
        project_type = normalize_project_type(value)
        if project_type not in {"tv", "video", "film"}:
            raise serializers.ValidationError("Choose TV, Video, or Film.")
        return project_type

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("A title is required.")
        return value

    def validate_description(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("A description is required.")
        return value

    def validate(self, attrs):
        user = self.context["request"].user
        if not user.tenant_id:
            raise serializers.ValidationError("Your account is not assigned to a tenant.")

        title_limit = 60 if attrs["project_type"] == "video" else 30
        if len(attrs["title"]) > title_limit:
            raise serializers.ValidationError(
                {"title": f"Title cannot exceed {title_limit} characters for this project type."}
            )

        max_budget = Project.objects.filter(tenant_id=user.tenant_id).aggregate(
            max_budget=Max("budget_cap")
        )["max_budget"]
        if max_budget is not None and attrs["est_budget"] > max_budget:
            raise serializers.ValidationError(
                {"est_budget": f"Budget exceeds the tenant project cap of {max_budget}."}
            )
        return attrs

    def create(self, validated_data):
        user = self.context["request"].user
        return Proposal.objects.create(
            **validated_data,
            submitted_by=user,
            tenant=user.tenant,
        )
