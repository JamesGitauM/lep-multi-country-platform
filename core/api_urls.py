from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .api_views import (
    CentralDashboardAPIView,
    CountryDashboardAPIView,
    CountryDetailAPIView,
    CountryListAPIView,
    OperationalRecordListCreateAPIView,
    UserListAPIView,
)

urlpatterns = [
    path("token/", TokenObtainPairView.as_view(), name="token"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("countries/", CountryListAPIView.as_view(), name="countries"),
    path(
        "countries/<int:pk>/",
        CountryDetailAPIView.as_view(),
        name="country-detail",
    ),
    path("dashboard/", CentralDashboardAPIView.as_view(), name="api-dashboard"),
    path(
        "countries/<int:pk>/dashboard/",
        CountryDashboardAPIView.as_view(),
        name="country-dashboard",
    ),
    path("records/", OperationalRecordListCreateAPIView.as_view(), name="records"),
    path("users/", UserListAPIView.as_view(), name="users"),
]
