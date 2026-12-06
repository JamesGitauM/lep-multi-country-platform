from django.contrib import admin

from .models import (
    Country,
    CountryConfiguration,
    CountryMembership,
    OperationalRecord,
    Program,
)


@admin.register(Country)
class CountryAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "sort_order", "is_active", "updated_at")
    list_editable = ("sort_order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "code")
    ordering = ("sort_order", "name")


@admin.register(CountryMembership)
class CountryMembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "country", "role", "is_active", "updated_at")
    list_filter = ("country", "role", "is_active")
    search_fields = ("user__username", "user__email", "country__name")
    autocomplete_fields = ("user", "country")
    list_select_related = ("user", "country")


@admin.register(Program)
class ProgramAdmin(admin.ModelAdmin):
    list_display = ("name", "country", "is_active", "updated_at")
    list_filter = ("country", "is_active")
    search_fields = ("name", "country__name")
    autocomplete_fields = ("country",)
    list_select_related = ("country",)


@admin.register(CountryConfiguration)
class CountryConfigurationAdmin(admin.ModelAdmin):
    list_display = ("country", "key", "description", "is_active", "updated_at")
    list_filter = ("country", "is_active")
    search_fields = ("key", "description", "country__name")
    autocomplete_fields = ("country",)
    list_select_related = ("country",)


@admin.register(OperationalRecord)
class OperationalRecordAdmin(admin.ModelAdmin):
    list_display = (
        "beneficiary_reference",
        "beneficiary_name",
        "country",
        "program",
        "status",
        "registration_date",
    )
    list_filter = ("country", "program", "status")
    search_fields = ("beneficiary_name", "beneficiary_reference", "district")
    date_hierarchy = "registration_date"
    autocomplete_fields = ("country", "program", "created_by")
    list_select_related = ("country", "program")
