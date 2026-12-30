from django.urls import path, re_path

from . import views

urlpatterns = [
    path("", views.page, name="transfer"),
    path("transfer/", views.page, name="transfer"),
    re_path(r"^transfer/(?P<provider>esewa|khalti)/$", views.page),
    re_path(r"^api/transfer/wallet/(?P<provider>esewa|khalti)$", views.wallet),
    re_path(r"^api/transfer/sim/(?P<number>[0-9]{10})$", views.sim),
    path("api/transfer/start", views.start),
    path("api/transfer/<uuid:transfer_id>/resend", views.resend),
    path("api/transfer/<uuid:transfer_id>/confirm", views.confirm),
]
