from core.models import CountryMembership

LEP_ADMIN_GROUP = "LEP Administrator"


def is_lep_administrator(user):
    return (
        user.is_authenticated
        and user.groups.filter(name=LEP_ADMIN_GROUP).exists()
    )


def has_country_access(user, country):
    if not user.is_authenticated:
        return False
    if is_lep_administrator(user):
        return True
    return CountryMembership.objects.filter(
        user=user, country=country, is_active=True,
    ).exists()


def has_country_role(user, country, role):
    if not user.is_authenticated:
        return False
    if is_lep_administrator(user):
        return True
    return CountryMembership.objects.filter(
        user=user, country=country, role=role, is_active=True,
    ).exists()


def can_manage_country(user, country):
    return has_country_role(
        user, country, CountryMembership.Role.ADMINISTRATOR,
    )


def can_access_operational_records(user, country):
    return (
        has_country_role(
            user, country, CountryMembership.Role.ADMINISTRATOR,
        )
        or has_country_role(
            user, country, CountryMembership.Role.OFFICER,
        )
    )
