from django.contrib import admin
from django.urls import path, re_path

from portal import views


urlpatterns = [
    path("admin-portal", views.admin_portal_entry),
    path("admin-portal/", views.admin_portal_entry, name="admin_portal_entry"),
    path(
        "admin/dashboard.html",
        views.website_file,
        {"path": "admin/dashboard.html"},
    ),
    path("admin/admin.css", views.website_file, {"path": "admin/admin.css"}),
    path("admin/admin.js", views.website_file, {"path": "admin/admin.js"}),
    path("admin/session.js", views.website_file, {"path": "admin/session.js"}),
    path("admin/", admin.site.urls),
    path("health", views.health_check),
    path("api/status", views.api_status),
    path("api/admin/login", views.admin_login),
    path("api/admin/logout", views.admin_logout),
    path("api/admin/staff", views.staff_api),
    path("api/admin/reports", views.reports_api),
    path("api/submissions", views.submissions_api),
    path("api/submissions/status", views.submission_status_api),
    path("api/submissions/update", views.submission_update_api),
    path("api/submissions/delete", views.submission_delete_api),
    path("api/admin/items", views.items_api),
    path("api/admin/items/delete", views.items_delete_api),
    path("api/architecture/content", views.architecture_content_api),
    path("api/admin/architecture/content", views.admin_architecture_content_api),
    path("api/admin/architecture/content/delete", views.admin_architecture_content_delete_api),
    path("api/admin/architecture/documents", views.architecture_document_upload_api),
    path(
        "api/architecture/documents/<uuid:asset_id>/download",
        views.architecture_document_download_api,
    ),
    path("api/property-inventory/<str:property_id>", views.property_inventory_api),
    path("api/admin/property-inventory", views.admin_property_inventory_api),
    path("api/admin/clients", views.clients_api),
    path("api/clients", views.clients_api),
    path("api/admin/desk", views.admin_desk_api),
    path("api/admin/chat", views.admin_chat_api),
    path("api/admin/listing-recommend", views.listing_recommend_api),
    path("api/admin/mail", views.admin_mail_api),
    path("api/admin/upload", views.admin_upload_api),
    path("api/geocode", views.geocode_api),
    path("api/users/register", views.user_register_api),
    path("api/send-otp", views.send_otp_api),
    path("api/verify-otp", views.verify_otp_api),
    path("api/send-email", views.send_email_api),
    re_path(r"^(?P<path>.*)$", views.website_file),
]
