from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("set_component_value", views.set_component_value, name="set_component_value"),
]
