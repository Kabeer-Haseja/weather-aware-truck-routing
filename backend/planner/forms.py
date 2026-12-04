from datetime import timedelta

from django import forms
from django.utils import timezone

from .planning import INTERVALS

MAX_DAYS_AHEAD = 10  # leaves room for a multi-day trip inside the 16-day forecast
MAX_LOAD_LB = 100_000


class TripForm(forms.Form):
    departure = forms.DateTimeField()
    load_lb = forms.IntegerField(min_value=0, max_value=MAX_LOAD_LB)

    def clean_departure(self):
        departure = self.cleaned_data["departure"]
        now = timezone.now()
        if departure < now - timedelta(hours=1):
            raise forms.ValidationError("Departure is in the past.")
        if departure > now + timedelta(days=MAX_DAYS_AHEAD):
            raise forms.ValidationError(
                f"Forecasts only reach departures in the next {MAX_DAYS_AHEAD} days."
            )
        return departure


def _latitude():
    return forms.FloatField(min_value=-90, max_value=90)


def _longitude():
    return forms.FloatField(min_value=-180, max_value=180)


class PlanForm(TripForm):
    origin_lat = _latitude()
    origin_lon = _longitude()
    destination_lat = _latitude()
    destination_lon = _longitude()
    interval_miles = forms.TypedChoiceField(choices=[(i, i) for i in INTERVALS], coerce=int)

    def clean(self):
        data = super().clean()
        origin = data.get("origin_lat"), data.get("origin_lon")
        if None not in origin and origin == (
            data.get("destination_lat"),
            data.get("destination_lon"),
        ):
            raise forms.ValidationError("Origin and destination are the same place.")
        return data


class HeatmapForm(TripForm):
    path = forms.JSONField()

    def clean_path(self):
        path = self.cleaned_data["path"]
        try:
            points = [(float(lat), float(lon)) for lat, lon in path]
        except (TypeError, ValueError):
            raise forms.ValidationError("Path must be a list of [lat, lon] pairs.") from None
        if len(points) > 1000 or any(abs(lat) > 90 or abs(lon) > 180 for lat, lon in points):
            raise forms.ValidationError("Path is too long or out of range.")
        return points
