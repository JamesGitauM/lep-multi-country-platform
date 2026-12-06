import datetime

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from .models import Country, CountryMembership, OperationalRecord, Program
from .permissions import LEP_ADMIN_GROUP

User = get_user_model()


class HealthEndpointTests(TestCase):
    def test_health_endpoint_returns_ok(self):
        response = self.client.get(reverse("health"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})


class CountryAccessTests(TestCase):
    """A user assigned to Westeros must never see or reach Essos."""

    def setUp(self):
        self.westeros = Country.objects.create(name="Westeros", code="XA")
        self.essos = Country.objects.create(name="Essos", code="XE")
        self.officer = User.objects.create_user(
            username="officer", password="safe-test-password",
        )
        CountryMembership.objects.create(
            user=self.officer,
            country=self.westeros,
            role=CountryMembership.Role.OFFICER,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.officer)

    def test_country_list_is_scoped(self):
        response = self.client.get(reverse("countries"))
        self.assertEqual(response.status_code, 200)
        ids = {item["id"] for item in response.data["data"]["items"]}
        self.assertIn(self.westeros.id, ids)
        self.assertNotIn(self.essos.id, ids)

    def test_cannot_access_unassigned_country(self):
        response = self.client.get(
            reverse("country-detail", args=[self.essos.id])
        )
        self.assertEqual(response.status_code, 403)

    def test_can_access_assigned_country(self):
        response = self.client.get(
            reverse("country-detail", args=[self.westeros.id])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["id"], self.westeros.id)

    def test_cannot_access_unassigned_country_dashboard(self):
        response = self.client.get(
            reverse("country-dashboard", args=[self.essos.id])
        )
        self.assertEqual(response.status_code, 403)

    def test_inactive_membership_is_treated_as_no_access(self):
        CountryMembership.objects.filter(
            user=self.officer, country=self.westeros,
        ).update(is_active=False)

        response = self.client.get(reverse("countries"))
        ids = {item["id"] for item in response.data["data"]["items"]}
        self.assertNotIn(self.westeros.id, ids)

        detail = self.client.get(
            reverse("country-detail", args=[self.westeros.id])
        )
        self.assertEqual(detail.status_code, 403)


class ThrottlingTests(TestCase):
    """DEFAULT_THROTTLE_RATES caps anonymous traffic at 30/min; this proves
    the limit actually triggers and returns the standardized envelope."""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_anonymous_requests_are_throttled_past_the_limit(self):
        client = APIClient()
        responses = [
            client.post(
                reverse("token"),
                {"username": "no-such-user", "password": "wrong"},
                format="json",
            )
            for _ in range(31)
        ]
        # First 30 are allowed through to normal auth handling (401 for bad
        # credentials); the 31st is rejected by the throttle itself.
        self.assertTrue(
            all(r.status_code == 401 for r in responses[:30])
        )
        throttled = responses[30]
        self.assertEqual(throttled.status_code, 429)
        self.assertEqual(throttled.data["status"], "error")
        self.assertEqual(throttled.data["code"], "RATE_LIMIT_EXCEEDED")
        self.assertIn("wait_time", throttled.data)


class ResponseEnvelopeTests(TestCase):
    """The custom exception handler and DefaultPaginator standardize every
    DRF response into a consistent {status, message, data/errors} shape."""

    def setUp(self):
        self.westeros = Country.objects.create(name="Westeros", code="XA")
        self.officer = User.objects.create_user(
            username="officer4", password="safe-test-password",
        )
        CountryMembership.objects.create(
            user=self.officer, country=self.westeros,
            role=CountryMembership.Role.OFFICER,
        )
        self.client = APIClient()

    def test_unauthenticated_request_returns_standard_401_envelope(self):
        response = self.client.get(reverse("countries"))
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data["status"], "error")
        self.assertIn("code", response.data)
        self.assertIn("message", response.data)

    def test_missing_country_returns_standard_404_envelope(self):
        self.client.force_authenticate(self.officer)
        response = self.client.get(
            reverse("country-detail", args=[999999])
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data["status"], "error")
        self.assertEqual(response.data["code"], "NOT_FOUND")
        self.assertIn("No Country matches", response.data["message"])

    def test_list_endpoint_uses_default_paginator_envelope(self):
        self.client.force_authenticate(self.officer)
        response = self.client.get(reverse("countries"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "success")
        for key in (
            "items", "current_page", "items_per_page", "total_pages",
            "total_items", "prev_page_url", "next_page_url",
            "sort_by", "sort_direction", "search_query",
        ):
            self.assertIn(key, response.data["data"])
        self.assertEqual(response.data["data"]["total_items"], 1)

    def test_detail_endpoint_uses_success_envelope(self):
        self.client.force_authenticate(self.officer)
        response = self.client.get(
            reverse("country-detail", args=[self.westeros.id])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "success")
        self.assertEqual(response.data["data"]["id"], self.westeros.id)


class LepAdministratorAccessTests(TestCase):
    """LEP Administrator membership is a global Group, not a country row."""

    def setUp(self):
        self.westeros = Country.objects.create(name="Westeros", code="XA")
        self.essos = Country.objects.create(name="Essos", code="XE")
        self.admin_user = User.objects.create_user(
            username="lep-admin", password="safe-test-password",
        )
        group, _ = Group.objects.get_or_create(name=LEP_ADMIN_GROUP)
        self.admin_user.groups.add(group)
        self.client = APIClient()
        self.client.force_authenticate(self.admin_user)

    def test_sees_every_active_country(self):
        response = self.client.get(reverse("countries"))
        ids = {item["id"] for item in response.data["data"]["items"]}
        self.assertEqual(ids, {self.westeros.id, self.essos.id})

    def test_can_access_any_country_detail(self):
        response = self.client.get(
            reverse("country-detail", args=[self.essos.id])
        )
        self.assertEqual(response.status_code, 200)

    def test_can_access_central_dashboard(self):
        response = self.client.get(reverse("api-dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["total_countries"], 2)

    def test_non_administrator_cannot_access_central_dashboard(self):
        officer = User.objects.create_user(
            username="officer2", password="safe-test-password",
        )
        CountryMembership.objects.create(
            user=officer, country=self.westeros,
            role=CountryMembership.Role.OFFICER,
        )
        client = APIClient()
        client.force_authenticate(officer)
        response = client.get(reverse("api-dashboard"))
        self.assertEqual(response.status_code, 403)


class OperationalRecordAccessTests(TestCase):
    def setUp(self):
        self.westeros = Country.objects.create(name="Westeros", code="XA")
        self.essos = Country.objects.create(name="Essos", code="XE")
        self.westeros_program = Program.objects.create(
            country=self.westeros, name="Relief",
        )
        self.essos_program = Program.objects.create(
            country=self.essos, name="Relief",
        )
        self.officer = User.objects.create_user(
            username="officer3", password="safe-test-password",
        )
        CountryMembership.objects.create(
            user=self.officer, country=self.westeros,
            role=CountryMembership.Role.OFFICER,
        )
        self.outsider = User.objects.create_user(
            username="outsider", password="safe-test-password",
        )
        self.client = APIClient()
        self.client.force_authenticate(self.officer)

    def _payload(self, **overrides):
        payload = {
            "country": self.westeros.id,
            "program": self.westeros_program.id,
            "beneficiary_name": "Jon Snow",
            "beneficiary_reference": "REF-001",
            "district": "North",
            "registration_date": "2026-01-01",
        }
        payload.update(overrides)
        return payload

    def test_authorized_user_can_create_record(self):
        response = self.client.post(reverse("records"), self._payload())
        self.assertEqual(response.status_code, 201)
        record = OperationalRecord.objects.get(
            beneficiary_reference="REF-001",
        )
        self.assertEqual(record.created_by, self.officer)

    def test_created_by_cannot_be_spoofed_by_client(self):
        response = self.client.post(
            reverse("records"), self._payload(created_by=self.outsider.id),
        )
        self.assertEqual(response.status_code, 201)
        record = OperationalRecord.objects.get(
            beneficiary_reference="REF-001",
        )
        self.assertEqual(record.created_by, self.officer)

    def test_program_must_belong_to_selected_country(self):
        response = self.client.post(
            reverse("records"),
            self._payload(program=self.essos_program.id),
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("program", response.data["errors"])

    def test_unauthorized_user_cannot_create_record_in_unassigned_country(self):
        client = APIClient()
        client.force_authenticate(self.outsider)
        response = client.post(
            reverse("records"),
            self._payload(
                country=self.essos.id, program=self.essos_program.id,
            ),
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            OperationalRecord.objects.filter(
                beneficiary_reference="REF-001",
            ).exists()
        )

    def test_record_list_is_scoped_to_accessible_countries(self):
        OperationalRecord.objects.create(
            country=self.westeros, program=self.westeros_program,
            beneficiary_name="Jon Snow", beneficiary_reference="REF-W",
            district="North", registration_date=datetime.date(2026, 1, 1),
            created_by=self.officer,
        )
        OperationalRecord.objects.create(
            country=self.essos, program=self.essos_program,
            beneficiary_name="Daenerys", beneficiary_reference="REF-E",
            district="Meereen", registration_date=datetime.date(2026, 1, 1),
            created_by=self.officer,
        )
        response = self.client.get(reverse("records"))
        references = {
            row["beneficiary_reference"] for row in response.data["data"]["items"]
        }
        self.assertIn("REF-W", references)
        self.assertNotIn("REF-E", references)

    def test_duplicate_beneficiary_reference_in_same_country_is_rejected(self):
        OperationalRecord.objects.create(
            country=self.westeros, program=self.westeros_program,
            beneficiary_name="Jon Snow", beneficiary_reference="REF-DUP",
            district="North", registration_date=datetime.date(2026, 1, 1),
            created_by=self.officer,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                OperationalRecord.objects.create(
                    country=self.westeros, program=self.westeros_program,
                    beneficiary_name="Arya Stark",
                    beneficiary_reference="REF-DUP",
                    district="North",
                    registration_date=datetime.date(2026, 1, 1),
                    created_by=self.officer,
                )

    def test_same_reference_is_allowed_in_a_different_country(self):
        OperationalRecord.objects.create(
            country=self.westeros, program=self.westeros_program,
            beneficiary_name="Jon Snow", beneficiary_reference="REF-SHARED",
            district="North", registration_date=datetime.date(2026, 1, 1),
            created_by=self.officer,
        )
        # Does not raise: the uniqueness constraint is scoped per country.
        OperationalRecord.objects.create(
            country=self.essos, program=self.essos_program,
            beneficiary_name="Daenerys", beneficiary_reference="REF-SHARED",
            district="Meereen", registration_date=datetime.date(2026, 1, 1),
            created_by=self.officer,
        )
