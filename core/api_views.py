from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.generics import ListAPIView, ListCreateAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from .exceptions import success_response
from .models import Country, OperationalRecord
from .permissions import (
    can_access_operational_records,
    has_country_access,
    is_lep_administrator,
)
from .serializers import (
    CountrySerializer,
    OperationalRecordSerializer,
    UserSerializer,
)
from .services.dashboard import central_dashboard, country_dashboard

User = get_user_model()


class CountryListAPIView(ListAPIView):
    serializer_class = CountrySerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = Country.objects.filter(is_active=True)
        if is_lep_administrator(self.request.user):
            return qs
        return qs.filter(
            memberships__user=self.request.user,
            memberships__is_active=True,
        ).distinct()


class CountryDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        country = get_object_or_404(Country, pk=pk, is_active=True)
        if not has_country_access(request.user, country):
            raise PermissionDenied("Country access denied.")
        return success_response(data=CountrySerializer(country).data)


class CentralDashboardAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not is_lep_administrator(request.user):
            raise PermissionDenied("LEP Administrator access required.")
        return success_response(data=central_dashboard())


class CountryDashboardAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        country = get_object_or_404(Country, pk=pk, is_active=True)
        if not has_country_access(request.user, country):
            raise PermissionDenied("Country access denied.")
        return success_response(data=country_dashboard(country))


class OperationalRecordListCreateAPIView(ListCreateAPIView):
    serializer_class = OperationalRecordSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = OperationalRecord.objects.select_related(
            "country", "program", "created_by",
        )
        if not is_lep_administrator(self.request.user):
            qs = qs.filter(
                country__memberships__user=self.request.user,
                country__memberships__is_active=True,
            ).distinct()

        country_id = self.request.query_params.get("country")
        status_value = self.request.query_params.get("status")
        if country_id:
            qs = qs.filter(country_id=country_id)
        if status_value:
            qs = qs.filter(status=status_value)
        return qs

    def perform_create(self, serializer):
        country = serializer.validated_data["country"]
        if not can_access_operational_records(self.request.user, country):
            raise PermissionDenied("Record access denied.")
        serializer.save(created_by=self.request.user)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return success_response(
            data=serializer.data,
            message="Record created.",
            status_code=status.HTTP_201_CREATED,
        )


class UserListAPIView(ListAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if is_lep_administrator(self.request.user):
            return User.objects.all()
        country_ids = self.request.user.country_memberships.filter(
            is_active=True,
        ).values_list("country_id", flat=True)
        return User.objects.filter(
            country_memberships__country_id__in=country_ids,
            country_memberships__is_active=True,
        ).distinct()
