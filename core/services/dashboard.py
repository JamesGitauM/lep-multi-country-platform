from django.db.models import Count

from core.models import Country, OperationalRecord


def country_dashboard(country):
    records = OperationalRecord.objects.filter(country=country)
    statuses = records.values("status").annotate(total=Count("id"))
    return {
        "country": {
            "id": country.id,
            "name": country.name,
            "code": str(country.code),
        },
        "total_records": records.count(),
        "status_counts": {row["status"]: row["total"] for row in statuses},
    }


def central_dashboard():
    countries = Country.objects.filter(is_active=True)
    records = OperationalRecord.objects.filter(country__in=countries)
    totals = (
        records.values("country_id", "country__name")
        .annotate(total=Count("id"))
        .order_by("country__name")
    )
    return {
        "total_countries": countries.count(),
        "total_records": records.count(),
        "countries": list(totals),
    }
