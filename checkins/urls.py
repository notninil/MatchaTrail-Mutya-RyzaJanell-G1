from django.urls import path

from . import cafe_views, views

urlpatterns = [
    path("", views.checkin_list, name="checkin_list"),
    path("favorites/<int:cafe_id>/save/", views.save_favorite, name="favorite_save"),
    path("favorites/<int:cafe_id>/remove/", views.remove_favorite, name="favorite_remove"),
    path("new/", views.checkin_create, name="checkin_create"),
    path("<int:pk>/edit/", views.checkin_update, name="checkin_update"),
    path("<int:pk>/delete/", views.checkin_delete, name="checkin_delete"),
]

cafe_urlpatterns = [
    path("", cafe_views.discover, name="cafe_discover"),
    path("<int:pk>/", cafe_views.cafe_detail, name="cafe_detail"),
    path("manage/", cafe_views.manage_cafes, name="cafe_manage"),
    path("manage/new/", cafe_views.edit_cafe, name="cafe_create"),
    path("manage/<int:pk>/", cafe_views.manage_cafe, name="cafe_manage_detail"),
    path("manage/<int:pk>/edit/", cafe_views.edit_cafe, name="cafe_edit"),
    path("manage/<int:pk>/hours/", cafe_views.edit_hours, name="cafe_hours"),
    path("manage/<int:pk>/status/<str:action>/", cafe_views.cafe_visibility, name="cafe_visibility"),
    path("manage/<int:pk>/menu/new/", cafe_views.edit_menu_item, name="menu_create"),
    path("manage/<int:pk>/menu/<int:item_pk>/edit/", cafe_views.edit_menu_item, name="menu_edit"),
    path("manage/<int:pk>/menu/<int:item_pk>/archive/", cafe_views.archive_menu_item, name="menu_archive"),
]
