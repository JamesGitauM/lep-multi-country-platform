from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render

from .permissions import is_lep_administrator
from .services.dashboard import central_dashboard


@login_required
def dashboard(request):
    if is_lep_administrator(request.user):
        context = central_dashboard()
        return render(request, "core/dashboard.html", context)

    memberships = request.user.country_memberships.filter(
        is_active=True,
        country__is_active=True,
    ).select_related("country")
    return render(
        request,
        "core/country_dashboard.html",
        {"memberships": memberships},
    )


def health(request):
    return JsonResponse({"status": "ok"})
