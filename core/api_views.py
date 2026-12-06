from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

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
        return Response(CountrySerializer(country).data)


class CentralDashboardAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not is_lep_administrator(request.user):
            raise PermissionDenied("LEP Administrator access required.")
        return Response(central_dashboard())


class CountryDashboardAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        country = get_object_or_404(Country, pk=pk, is_active=True)
        if not has_country_access(request.user, country):
            raise PermissionDenied("Country access denied.")
        return Response(country_dashboard(country))


class OperationalRecordListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = OperationalRecord.objects.select_related(
            "country", "program", "created_by",
        )
        if is_lep_administrator(self.request.user):
            return qs
        return qs.filter(
            country__memberships__user=self.request.user,
            country__memberships__is_active=True,
        ).distinct()

    def get(self, request):
        records = self.get_queryset()
        country_id = request.query_params.get("country")
        status_value = request.query_params.get("status")
        if country_id:
            records = records.filter(country_id=country_id)
        if status_value:
            records = records.filter(status=status_value)
        serializer = OperationalRecordSerializer(records, many=True)
        return Response(serializer.data)

    def post(self, request):
        serializer = OperationalRecordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        country = serializer.validated_data["country"]
        if not can_access_operational_records(request.user, country):
            raise PermissionDenied("Record access denied.")
        serializer.save(created_by=request.user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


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
