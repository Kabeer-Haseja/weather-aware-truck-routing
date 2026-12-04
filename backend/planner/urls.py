from django.urls import path

from . import views

urlpatterns = [
    path("places", views.places),
    path("plan", views.plan),
    path("heatmap", views.heatmap),
]
