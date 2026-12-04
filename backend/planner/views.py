import json

from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_GET, require_POST

from .errors import ServiceError
from .forms import HeatmapForm, PlanForm
from .geocoding import search
from .heatmap import build_heatmap
from .planning import build_plan


def _error(message: str, status: int) -> JsonResponse:
    return JsonResponse({"error": message}, status=status)


def _form_endpoint(form_class, build):
    """Validate a JSON body with a form, then respond with build(cleaned_data)."""

    @require_POST
    def view(request: HttpRequest) -> JsonResponse:
        try:
            body = json.loads(request.body)
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return _error("Expected a JSON object.", 400)
        form = form_class(body)
        if not form.is_valid():
            field, messages = next(iter(form.errors.items()))
            prefix = "" if field == "__all__" else f"{field.replace('_', ' ').capitalize()}: "
            return _error(prefix + messages[0], 400)
        try:
            return JsonResponse(build(form.cleaned_data))
        except ServiceError as error:
            return _error(str(error), 503)

    return view


plan = _form_endpoint(
    PlanForm,
    lambda data: build_plan(
        origin=(data["origin_lat"], data["origin_lon"]),
        destination=(data["destination_lat"], data["destination_lon"]),
        departure=data["departure"],
        load_lb=data["load_lb"],
        interval=data["interval_miles"],
    ),
)

heatmap = _form_endpoint(
    HeatmapForm,
    lambda data: build_heatmap(data["path"], data["departure"], data["load_lb"]),
)


@require_GET
def places(request: HttpRequest) -> JsonResponse:
    query = request.GET.get("q", "").strip()[:200]
    try:
        return JsonResponse({"places": search(query) if len(query) >= 2 else []})
    except ServiceError as error:
        return _error(str(error), 503)
