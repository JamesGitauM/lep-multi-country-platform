import logging
import traceback

from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, Throttled
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


def success_response(data=None, message="Success", status_code=status.HTTP_200_OK):
    return Response(
        {"status": "success", "message": message, "data": data},
        status=status_code,
    )


def error_response(message, status_code):
    return Response(
        {
            "status": "error",
            "message": message,
        },
        status=status_code,
    )


def custom_exception_handler(exc, context):
    """Custom exception handler to return proper status codes"""
    response = exception_handler(exc, context)

    # Handle AuthenticationFailed with 401 instead of 403
    if isinstance(exc, AuthenticationFailed):
        detail = exc.detail
        return Response(
            {
                "status": "error",
                "code": detail.get("code", "AUTHENTICATION_FAILED")
                if isinstance(detail, dict)
                else "AUTHENTICATION_FAILED",
                "message": detail.get("message", str(detail))
                if isinstance(detail, dict)
                else str(detail),
            },
            status=status.HTTP_401_UNAUTHORIZED,
        )

    # Handle 429 Too Many Requests (Throttled)
    if isinstance(exc, Throttled):
        wait_time = int(exc.wait) if getattr(exc, "wait", None) is not None else None
        wait_message = (
            f"Too many requests. Try again in {wait_time} seconds."
            if wait_time
            else "Too many requests."
        )
        return Response(
            {
                "status": "error",
                "message": wait_message,
                "wait_time": wait_time,
                "code": "RATE_LIMIT_EXCEEDED",
            },
            status=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    # Handle other DRF exceptions
    if response is not None:
        error_data = {"status": "error"}
        data = response.data if isinstance(response.data, dict) else {}

        if response.status_code == status.HTTP_401_UNAUTHORIZED:
            error_data["code"] = "UNAUTHORIZED"
            error_data["message"] = data.get("detail", "Authentication required")

        elif response.status_code == status.HTTP_403_FORBIDDEN:
            error_data["code"] = "FORBIDDEN"
            error_data["message"] = data.get("detail", "Permission denied")

        elif response.status_code == status.HTTP_404_NOT_FOUND:
            error_data["code"] = "NOT_FOUND"
            error_data["message"] = data.get("detail", "Resource not found")

        elif response.status_code == status.HTTP_400_BAD_REQUEST:
            error_data["code"] = "BAD_REQUEST"
            error_data["message"] = data.get("detail", "Invalid request")
            # Field-level errors (e.g. {"program": [...]}) always surface,
            # not only when there's more than one of them.
            field_errors = {k: v for k, v in data.items() if k != "detail"}
            if field_errors:
                error_data["errors"] = field_errors

        elif response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR:
            error_data["code"] = "INTERNAL_SERVER_ERROR"
            error_data["message"] = "Server error. Please try again later."
            logger.error("Server error: %s - Context: %s", exc, context)

        else:
            error_data["code"] = "ERROR"
            error_data["message"] = data.get("detail", "An error occurred")

        response.data = error_data
        return response

    # Unhandled exception
    logger.error("Unhandled server error: %s - Context: %s", exc, context)
    logger.error(traceback.format_exc())

    return Response(
        {
            "status": "error",
            "code": "INTERNAL_SERVER_ERROR",
            "message": "Server error. Please try again later.",
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
