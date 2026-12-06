from django.core.management.base import BaseCommand

from core.models import Country

# Codes must come from COUNTRIES_ONLY (ve_platform/settings.py) - Westeros,
# Essos and Ulthos are fictional, so these are user-assigned ISO 3166-1
# codes (XA-XZ), not real country codes.
COUNTRIES = [
    {"name": "Westeros", "code": "XA", "sort_order": 1},
    {"name": "Essos", "code": "XE", "sort_order": 2},
    {"name": "Ulthos", "code": "XU", "sort_order": 3},
]


class Command(BaseCommand):
    help = "Create or update LEP demo countries"

    def handle(self, *args, **options):
        for item in COUNTRIES:
            Country.objects.update_or_create(
                name=item["name"],
                defaults={
                    "code": item["code"],
                    "sort_order": item["sort_order"],
                    "is_active": True,
                },
            )
        self.stdout.write(self.style.SUCCESS("Demo countries seeded."))
