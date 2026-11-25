from django.urls import path

from . import views

app_name = "tickets"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("tickets/", views.ticket_list, name="list"),
    path("tickets/nouveau/", views.ticket_create, name="create"),
    path("tickets/<int:pk>/", views.ticket_detail, name="detail"),
    path("tickets/<int:pk>/commenter/", views.ticket_comment, name="comment"),
    path("tickets/<int:pk>/statut/", views.ticket_status, name="status"),
    path("tickets/<int:pk>/attribuer/", views.ticket_assign, name="assign"),
    path("tickets/<int:pk>/priorite/", views.ticket_priority, name="priority"),
]
