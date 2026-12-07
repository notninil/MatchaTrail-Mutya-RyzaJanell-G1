from django.urls import path

from . import views

urlpatterns = [
    path("", views.checkin_list, name="checkin_list"),
    path("favorites/<int:cafe_id>/save/", views.save_favorite, name="favorite_save"),
    path("favorites/<int:cafe_id>/remove/", views.remove_favorite, name="favorite_remove"),
    path("new/", views.checkin_create, name="checkin_create"),
    path("<int:pk>/edit/", views.checkin_update, name="checkin_update"),
    path("<int:pk>/delete/", views.checkin_delete, name="checkin_delete"),
]
