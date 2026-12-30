from django.contrib import admin
from django.urls import include, path

from pay import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("transfer.urls")),
    path("checkout/", views.checkout, name="checkout"),
    path("api/config", views.api_config, name="api_config"),
    path("api/pay/esewa", views.esewa_initiate, name="esewa_initiate"),
    path("api/pay/khalti", views.khalti_initiate, name="khalti_initiate"),
    path("esewa/success", views.esewa_success, name="esewa_success"),
    path("esewa/failure", views.esewa_failure, name="esewa_failure"),
    path("khalti/return", views.khalti_return, name="khalti_return"),
]
