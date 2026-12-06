
from django.conf import settings
from django.db import models
from django_countries.fields import CountryField


class Country(models.Model):
    """Tenant root for all country-scoped data."""

    name = models.CharField(max_length=100, unique=True)
    code = CountryField(
        unique=True,
        help_text=(
            "ISO-style code restricted to LEP's countries "
            "via COUNTRIES_ONLY."
        ),
    )
    is_active = models.BooleanField(
        default=True,
        help_text=(
            "Inactive countries are hidden from dashboards "
            "and API listings."
        ),
    )
    sort_order = models.PositiveSmallIntegerField(
        default=0,
        help_text=(
            "Lower values are listed first; ties fall back "
            "to name."
        ),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = "Country"
        verbose_name_plural = "Countries"
        indexes = [
            models.Index(
                fields=["sort_order", "name"],
            ),
            models.Index(fields=["is_active"]),
        ]

    def __str__(self):
        return self.name


class CountryMembership(models.Model):
    """Assigns users roles within specific countries."""

    class Role(models.TextChoices):
        ADMINISTRATOR = (
            "COUNTRY_ADMIN",
            "Country Administrator",
        )
        OFFICER = (
            "COUNTRY_OFFICER",
            "Country Officer",
        )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="country_memberships",
    )
    country = models.ForeignKey(
        Country,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    role = models.CharField(
        max_length=30,
        choices=Role.choices,
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["country__name", "user__email"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "country"],
                name="unique_user_country_membership",
            ),
        ]
        indexes = [
            models.Index(
                fields=["country", "role", "is_active"],
            ),
            models.Index(
                fields=["user", "is_active"],
            ),
        ]

    def __str__(self):
        return (
            f"{self.user} - {self.country} - {self.role}"
        )


class Program(models.Model):
    """Programs managed within individual countries."""

    country = models.ForeignKey(
        Country,
        on_delete=models.PROTECT,
        related_name="programs",
    )
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["country__name", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["country", "name"],
                name="unique_program_per_country",
            ),
        ]
        indexes = [
            models.Index(
                fields=["country", "is_active"],
            ),
        ]

    def __str__(self):
        return f"{self.country.name} - {self.name}"


class CountryConfiguration(models.Model):
    """Stores configurable settings for each country."""

    country = models.ForeignKey(
        Country,
        on_delete=models.CASCADE,
        related_name="configurations",
    )
    key = models.SlugField(max_length=100)
    value = models.JSONField(
        default=dict,
        help_text=(
            "JSON configuration value. Supports country-specific "
            "settings and workflow definitions."
        ),
    )
    description = models.CharField(
        max_length=255,
        blank=True,
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["country__name", "key"]
        constraints = [
            models.UniqueConstraint(
                fields=["country", "key"],
                name="unique_country_configuration_key",
            ),
        ]
        indexes = [
            models.Index(
                fields=["country", "is_active"],
            ),
        ]

    def __str__(self):
        return f"{self.country.name} - {self.key}"


class OperationalRecord(models.Model):
    """Country-scoped beneficiary and operational records."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        COMPLETED = "COMPLETED", "Completed"

    country = models.ForeignKey(
        Country,
        on_delete=models.PROTECT,
        related_name="operational_records",
    )
    program = models.ForeignKey(
        Program,
        on_delete=models.PROTECT,
        related_name="operational_records",
    )
    beneficiary_name = models.CharField(max_length=200)
    beneficiary_reference = models.CharField(max_length=100)
    district = models.CharField(max_length=150)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    registration_date = models.DateField()
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_operational_records",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-registration_date", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["country", "beneficiary_reference"],
                name="unique_beneficiary_reference_per_country",
            ),
        ]
        indexes = [
            models.Index(
                fields=["country", "status"],
            ),
            models.Index(
                fields=["country", "registration_date"],
            ),
            models.Index(
                fields=["program", "status"],
            ),
        ]

    def __str__(self):
        return (
            f"{self.beneficiary_reference} - "
            f"{self.beneficiary_name}"
        )



# Assessment task:
# Design the user assignment, country configuration, and operational record
# models. Add constraints and indexes where appropriate.
