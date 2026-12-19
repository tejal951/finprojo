import uuid

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models


class StaffUserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("A staff email address is required.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("role", StaffUser.Role.SUPER_ADMIN)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("A superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("A superuser must have is_superuser=True.")
        return self.create_user(email, password, **extra_fields)


class StaffUser(AbstractBaseUser, PermissionsMixin):
    class Role(models.TextChoices):
        SUPER_ADMIN = "super_admin", "Super Admin"
        FINANCE = "finance", "Finance"
        REAL_ESTATE = "real_estate", "Real Estate"
        ARCHITECTURE = "architecture", "Architecture"
        INTERIOR = "interior", "Interior"
        SUPPORT = "support", "Support"
        UNASSIGNED = "unassigned", "No department access"

    email = models.EmailField(unique=True)
    name = models.CharField(max_length=150, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.SUPPORT)
    departments = models.JSONField(default=list, blank=True)
    is_staff = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    date_joined = models.DateTimeField(auto_now_add=True)

    objects = StaffUserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    def __str__(self):
        return self.email

    @property
    def display_role(self):
        if self.is_superuser or self.role == self.Role.SUPER_ADMIN:
            return self.get_role_display()
        if self.role == self.Role.SUPPORT:
            return self.get_role_display()
        labels = dict(self.Role.choices)
        departments = self.departments if isinstance(self.departments, list) else []
        if not departments and self.role in labels:
            departments = [self.role]
        department_labels = [
            labels[department]
            for department in departments
            if department in labels and department not in {
                self.Role.SUPER_ADMIN,
                self.Role.SUPPORT,
                self.Role.UNASSIGNED,
            }
        ]
        return ", ".join(department_labels) or labels[self.Role.UNASSIGNED]


class AdminBootstrap(models.Model):
    email = models.EmailField(primary_key=True)
    created_at = models.DateTimeField(auto_now_add=True)


class AdminItem(models.Model):
    id = models.TextField(primary_key=True)
    page = models.TextField()
    type = models.TextField(blank=True, default="")
    title = models.TextField()
    subtitle = models.TextField(blank=True, default="")
    location = models.TextField(blank=True, default="")
    badge = models.TextField(blank=True, default="")
    description = models.TextField(blank=True, default="")
    specs = models.TextField(blank=True, default="")
    image_url = models.TextField(blank=True, default="")
    visible = models.BooleanField(default=True)
    created_at = models.TextField()
    updated_at = models.TextField(null=True, blank=True)
    details_json = models.TextField(blank=True, default="{}")

    class Meta:
        managed = False
        db_table = "admin_items"
        verbose_name = "Property / Website Listing"
        verbose_name_plural = "Property / Website Listings"

    def __str__(self):
        return self.title


class BuildingInventory(models.Model):
    id = models.CharField(max_length=32, primary_key=True)
    property_id = models.TextField(db_index=True)
    building_name = models.CharField(max_length=150)
    flat_types = models.JSONField(default=dict)
    total_flats = models.PositiveIntegerField(default=0)
    available_flats = models.PositiveIntegerField(default=0)
    booked_flats = models.PositiveIntegerField(default=0)
    under_discussion_flats = models.PositiveIntegerField(default=0)
    last_updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["building_name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["property_id", "building_name"],
                name="unique_building_name_per_property",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    total_flats=models.F("available_flats")
                    + models.F("booked_flats")
                    + models.F("under_discussion_flats")
                ),
                name="building_inventory_total_matches_statuses",
            ),
        ]

    def __str__(self):
        return f"{self.building_name} ({self.property_id})"


class BuildingInventoryHistory(models.Model):
    id = models.CharField(max_length=32, primary_key=True)
    building_id = models.CharField(max_length=32, db_index=True)
    property_id = models.TextField(db_index=True)
    action = models.CharField(max_length=10)
    snapshot = models.JSONField()
    changed_by = models.EmailField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class ArchitectureContent(models.Model):
    class ContentType(models.TextChoices):
        PROJECT = "project", "Project Showcase"
        SERVICE = "service", "Architectural Service"
        FLOOR_PLAN = "floor_plan", "2D Floor Plan"
        VISUALIZATION = "visualization", "3D Visualization"
        INTERIOR_GALLERY = "interior_gallery", "Interior Design Gallery"
        EXTERIOR_GALLERY = "exterior_gallery", "Exterior Design Gallery"
        DOCUMENT = "document", "Drawing or Document"
        PROGRESS = "progress", "Construction Progress"
        CONSULTATION = "consultation", "Consultation"
        TEAM_MEMBER = "team_member", "Architect or Team Member"

    class PublicationStatus(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    content_type = models.CharField(max_length=24, choices=ContentType.choices)
    title = models.CharField(max_length=250)
    data = models.JSONField(default=dict)
    publication_status = models.CharField(
        max_length=12,
        choices=PublicationStatus.choices,
        default=PublicationStatus.DRAFT,
    )
    approved = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    featured = models.BooleanField(default=False)
    display_order = models.PositiveIntegerField(default=0)
    project = models.ForeignKey(
        "self",
        blank=True,
        null=True,
        limit_choices_to={"content_type": "project"},
        on_delete=models.SET_NULL,
        related_name="architecture_content",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="architecture_content_created",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="architecture_content_updated",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "-updated_at", "id"]
        indexes = [
            models.Index(
                fields=["content_type", "publication_status", "approved", "is_active"],
                name="arch_content_public_idx",
            ),
            models.Index(
                fields=["project", "content_type"],
                name="arch_content_proj_idx",
            ),
        ]


class ArchitectureAsset(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    storage_key = models.CharField(max_length=255, unique=True)
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=120)
    file_size = models.PositiveBigIntegerField()
    uploaded_at = models.DateTimeField(auto_now_add=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="architecture_assets",
    )
    entry = models.ForeignKey(
        ArchitectureContent,
        blank=True,
        null=True,
        on_delete=models.CASCADE,
        related_name="assets",
    )

    class Meta:
        ordering = ["uploaded_at", "id"]


class ArchitectureContentHistory(models.Model):
    entry_id_snapshot = models.CharField(max_length=36, db_index=True)
    action = models.CharField(max_length=12)
    snapshot = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="architecture_content_history",
    )
    entry = models.ForeignKey(
        ArchitectureContent,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="history",
    )

    class Meta:
        ordering = ["-created_at", "-id"]


class ArchitectureEnquiryHistory(models.Model):
    submission_id = models.CharField(max_length=255, db_index=True)
    action = models.CharField(max_length=24)
    snapshot = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="architecture_enquiry_history",
    )

    class Meta:
        ordering = ["-created_at", "-id"]


class Submission(models.Model):
    id = models.TextField(primary_key=True)
    page = models.TextField(default="home")
    origin_page = models.TextField(blank=True, default="")
    name = models.TextField(blank=True, default="")
    email = models.TextField(blank=True, default="")
    phone = models.TextField(blank=True, default="")
    service = models.TextField(blank=True, default="")
    slot = models.TextField(blank=True, default="")
    message = models.TextField(blank=True, default="")
    subject = models.TextField(blank=True, default="")
    status = models.TextField(default="New")
    admin_notes = models.TextField(blank=True, default="")
    details_json = models.TextField(blank=True, default="{}")
    created_at = models.TextField()
    updated_at = models.TextField(null=True, blank=True)
    user_public_id = models.TextField(blank=True, default="")
    scheduled_at = models.FloatField(null=True, blank=True)
    reminder_24h_sent = models.BooleanField(default=False)
    reminder_2h_sent = models.BooleanField(default=False)
    reminder_due_sent = models.BooleanField(default=False)
    assigned_to = models.TextField(blank=True, default="")

    class Meta:
        managed = False
        db_table = "submissions"
        verbose_name = "Customer Enquiry"
        verbose_name_plural = "Customer Enquiries"

    def __str__(self):
        return f"{self.name} - {self.subject or self.page}"


class Customer(models.Model):
    id = models.AutoField(primary_key=True)
    public_id = models.TextField(null=True, blank=True)
    email = models.EmailField()
    name = models.TextField(default="")
    phone = models.TextField(blank=True, default="")
    method = models.TextField(default="otp")
    created_at = models.TextField()
    last_login_at = models.TextField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "users"
        verbose_name = "Registered Customer"
        verbose_name_plural = "Registered Customers"

    def __str__(self):
        return self.email
