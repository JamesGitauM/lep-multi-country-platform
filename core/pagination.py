from django.conf import settings
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from .exceptions import success_response


class DefaultPaginator(PageNumberPagination):
    """Project-wide list envelope: metadata keys instead of DRF's defaults."""

    page_size_query_param = "page_size"
    max_page_size = 100

    def force_https(self, url):
        # Local/dev traffic is plain http; only upgrade real deployments.
        if url and url.startswith("http://") and not settings.DEBUG:
            return url.replace("http://", "https://", 1)
        return url

    def get_paginated_response(self, data):
        request = self.request
        return Response(
            {
                "items": data,
                "current_page": self.page.number,
                "items_per_page": self.get_page_size(request),
                "total_pages": self.page.paginator.num_pages,
                "total_items": self.page.paginator.count,
                "prev_page_url": self.force_https(self.get_previous_link()),
                "next_page_url": self.force_https(self.get_next_link()),
                "sort_by": request.query_params.get("sort_by", "id"),
                "sort_direction": request.query_params.get("sort_dir", "desc"),
                "search_query": request.query_params.get("search", ""),
            }
        )


def paginate_and_respond(request, queryset, serializer_class, message="Success", context=None):
    """Page a queryset and nest the paginator's envelope under data, so
    plain APIView list endpoints look like every other success_response."""
    paginator = DefaultPaginator()
    page = paginator.paginate_queryset(queryset, request)
    serializer_context = context or {"request": request}

    if page is not None:
        serializer = serializer_class(page, many=True, context=serializer_context)
        paginated_data = paginator.get_paginated_response(serializer.data).data
        return success_response(paginated_data, message)

    # Pagination disabled or not applicable: fall back to a plain list.
    serializer = serializer_class(queryset, many=True, context=serializer_context)
    return success_response(serializer.data, message)
