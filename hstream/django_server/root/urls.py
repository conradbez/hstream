from django.urls import include, path

urlpatterns = [
    path("", include("hs.urls")),
]
