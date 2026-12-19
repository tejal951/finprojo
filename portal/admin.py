from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AdminItem, Customer, StaffUser, Submission


@admin.register(StaffUser)
class StaffUserAdmin(UserAdmin):
    model = StaffUser

    ordering = ("email",)
    list_display = ("email", "name", "role", "is_staff", "is_active")
    list_filter = ("role", "is_staff", "is_active")
    search_fields = ("email", "name")

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal Information", {"fields": ("name", "role")}),
        (
            "Permissions",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "name",
                    "role",
                    "password1",
                    "password2",
                    "is_staff",
                    "is_active",
                ),
            },
        ),
    )


@admin.register(AdminItem)
class AdminItemAdmin(admin.ModelAdmin):
    list_display = ("title", "page", "type", "location", "visible")
    list_filter = ("page", "type", "visible")
    search_fields = ("title", "location", "description")
    list_editable = ("visible",)
    ordering = ("-created_at",)


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "email",
        "phone",
        "page",
        "status",
        "created_at",
    )

    list_filter = ("page", "status")
    search_fields = ("name", "email", "phone", "subject")
    list_editable = ("status",)
    ordering = ("-created_at",)

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
        "user_public_id",
        "scheduled_at",
        "reminder_24h_sent",
        "reminder_2h_sent",
        "reminder_due_sent",
    )


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "email",
        "phone",
        "method",
        "created_at",
        "last_login_at",
    )

    search_fields = ("name", "email", "phone", "public_id")
    list_filter = ("method",)
    ordering = ("-created_at",)

    readonly_fields = (
        "id",
        "public_id",
        "email",
        "name",
        "phone",
        "method",
        "created_at",
        "last_login_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
