from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from .exceptions import success_response
from .models import Country, OperationalRecord
from .pagination import paginate_and_respond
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


class CountryListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = Country.objects.filter(is_active=True)
        if not is_lep_administrator(request.user):
            qs = qs.filter(
                memberships__user=request.user,
                memberships__is_active=True,
            ).distinct()
        return paginate_and_respond(
            request, qs, CountrySerializer,
            message="Countries fetched successfully.",
        )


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


class OperationalRecordListCreateAPIView(APIView):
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

    def get(self, request):
        self.request = request
        return paginate_and_respond(
            request, self.get_queryset(), OperationalRecordSerializer,
            message="Records fetched successfully.",
        )

    def post(self, request):
        serializer = OperationalRecordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        country = serializer.validated_data["country"]
        if not can_access_operational_records(request.user, country):
            raise PermissionDenied("Record access denied.")
        serializer.save(created_by=request.user)
        return success_response(
            data=serializer.data,
            message="Record created successfully.",
            status_code=status.HTTP_201_CREATED,
        )


class UserListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if is_lep_administrator(request.user):
            qs = User.objects.all()
        else:
            country_ids = request.user.country_memberships.filter(
                is_active=True,
            ).values_list("country_id", flat=True)
            qs = User.objects.filter(
                country_memberships__country_id__in=country_ids,
                country_memberships__is_active=True,
            ).distinct()
        return paginate_and_respond(
            request, qs, UserSerializer,
            message="Users fetched successfully.",
        )
