import base64
import binascii
import io
import json
import logging
import mimetypes
import os
import re
import secrets
import time
import uuid
from collections import Counter, defaultdict
from datetime import datetime
from functools import wraps
from pathlib import Path
from urllib.parse import parse_qs

from PIL import Image, UnidentifiedImageError

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.contrib.auth.password_validation import validate_password
from django.db import IntegrityError, connection, transaction
from django.http import FileResponse, HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import csrf_exempt

import database as db
from portal.models import (
    ArchitectureAsset,
    ArchitectureContent,
    ArchitectureContentHistory,
    ArchitectureEnquiryHistory,
    BuildingInventory,
    BuildingInventoryHistory,
)


logger = logging.getLogger(__name__)
PAGE_FOR_ROLE = {
    "finance": "finance",
    "real_estate": "real-estate",
    "architecture": "architecture",
    "interior": "interior-design",
}
CONTENT_ROLES = set(PAGE_FOR_ROLE) | {"super_admin"}
ARCHITECTURE_SECTION_TYPES = {
    "project-showcase": ArchitectureContent.ContentType.PROJECT,
    "architectural-service": ArchitectureContent.ContentType.SERVICE,
    "floor-plan": ArchitectureContent.ContentType.FLOOR_PLAN,
    "visualization": ArchitectureContent.ContentType.VISUALIZATION,
    "interior-gallery": ArchitectureContent.ContentType.INTERIOR_GALLERY,
    "exterior-gallery": ArchitectureContent.ContentType.EXTERIOR_GALLERY,
    "document": ArchitectureContent.ContentType.DOCUMENT,
    "progress-update": ArchitectureContent.ContentType.PROGRESS,
    "consultation": ArchitectureContent.ContentType.CONSULTATION,
    "team-member": ArchitectureContent.ContentType.TEAM_MEMBER,
}
ARCHITECTURE_TYPE_SECTIONS = {
    content_type: section
    for section, content_type in ARCHITECTURE_SECTION_TYPES.items()
}
SUPPORT_ROLES = {"support", "super_admin"}
OTP_COOLDOWN_SECONDS = 60
OTP_MAX_ATTEMPTS = 5


def _json_body(request):
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return body if isinstance(body, dict) else None


def _json_error(message, status=400, error_code=None):
    result = {"success": False, "message": message}
    if error_code:
        result["error_code"] = error_code
    return JsonResponse(result, status=status)


def _role(user):
    if user.is_superuser:
        return "super_admin"
    return getattr(user, "role", "")


def _roles(user):
    if user.is_superuser:
        return {"super_admin"}
    role = getattr(user, "role", "")
    if role == "support":
        return {"support"}
    if role == "super_admin":
        return {"super_admin"}
    stored_departments = getattr(user, "departments", None)
    if not isinstance(stored_departments, list):
        stored_departments = []
    departments = {
        department
        for department in stored_departments
        if department in PAGE_FOR_ROLE
    }
    if departments:
        return departments
    if role in PAGE_FOR_ROLE:
        return {role}
    return set()


def _department_roles(roles):
    if isinstance(roles, str):
        roles = {roles}
    return set(roles or ()) & set(PAGE_FOR_ROLE)


def _staff_required(roles=None):
    allowed = set(roles or ())

    def decorate(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated or not user.is_active:
                return _json_error("Sign in to the secure admin portal.", 401, "ADMIN_REQUIRED")
            if allowed and not (_roles(user) & (allowed | {"super_admin"})):
                return _json_error("Your staff role does not allow this action.", 403, "PERMISSION_DENIED")
            return view(request, *args, **kwargs)

        return wrapped

    return decorate


def _legacy_server():
    import server

    return server


def _allowed_submission_page(roles, requested_page):
    pages = {PAGE_FOR_ROLE[role] for role in _department_roles(roles)}
    if pages and requested_page and requested_page not in pages | {"all"}:
        return None, False
    if requested_page == "all" and pages:
        return None, True
    if requested_page:
        return requested_page, True
    return (next(iter(pages)) if len(pages) == 1 else None), True


def _can_manage_submission(user, submission):
    roles = _roles(user)
    if roles & SUPPORT_ROLES:
        return True
    pages = {PAGE_FOR_ROLE[role] for role in _department_roles(roles)}
    return bool(submission and submission.get("page") in pages)


def _submissions_for_role(roles):
    if isinstance(roles, str):
        roles = {roles}
    roles = set(roles or ())
    if roles & SUPPORT_ROLES:
        return db.get_submissions()
    pages = sorted(PAGE_FOR_ROLE[role] for role in _department_roles(roles))
    if not pages:
        return []
    records = [
        item
        for page in pages
        for item in db.get_submissions(page)
        if item.get("page") == page
    ]
    return sorted(records, key=lambda item: str(item.get("created_at") or ""), reverse=True)


def _client_submissions(roles, client):
    profile_id = (client.get("public_id") or "").upper()
    email = (client.get("email") or "").strip().lower()
    phone = db.phone_digits(client.get("phone"))
    return [
        item for item in _submissions_for_role(roles)
        if (
            (item.get("user_public_id") or "").upper() == profile_id
            or (email and (item.get("email") or "").strip().lower() == email)
            or (phone and db.phone_digits(item.get("phone")) == phone)
        )
    ]


def _can_manage_item(user, item):
    roles = _roles(user)
    if "super_admin" in roles:
        return True
    pages = {PAGE_FOR_ROLE[role] for role in _department_roles(roles)}
    return bool(item and item.get("page") in pages)


def api_status(request):
    if request.method != "GET":
        return _json_error("Method not allowed.", 405)
    stats = db.db_stats()
    server = _legacy_server()
    _, app_password = server.get_smtp_config()
    return JsonResponse({
        "server": "FinProp-Django",
        "smtp_configured": bool(app_password),
        "has_clients_api": True,
        "database": {
            "engine": "sqlite3",
            "users": stats["users"],
            "submissions": stats["submissions"],
            "listings": stats["listings"],
        },
    })


def health_check(request):
    if request.method != "GET":
        return _json_error("Method not allowed.", 405)
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        cursor.fetchone()
    return JsonResponse({"status": "ok"})


def admin_login(request):
    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    email = str(payload.get("email") or "").strip().lower()
    password = str(payload.get("password") or "")
    try:
        validate_email(email)
    except ValidationError:
        return _json_error("A valid email address is required.", 400, "INVALID_EMAIL")
    if not password:
        return _json_error("A valid email address and password are required.", 400, "INVALID_CREDENTIALS")

    user = authenticate(request, username=email, password=password)
    if not user or not user.is_active:
        return _json_error("Invalid email or password.", 401, "INVALID_ADMIN_CREDENTIALS")
    login(request, user)
    return JsonResponse({
        "success": True,
        "message": "Admin authorization granted.",
        "admin": {
            "email": user.email,
            "name": user.name or user.email,
            "role": user.display_role,
        },
    })


@_staff_required()
def admin_logout(request):
    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    logout(request)
    return JsonResponse({"success": True})


def _staff_departments(employee):
    departments = getattr(employee, "departments", None) or []
    if not isinstance(departments, list):
        departments = []
    if not departments and getattr(employee, "role", "") in PAGE_FOR_ROLE:
        departments = [employee.role]
    return [department for department in departments if department in PAGE_FOR_ROLE]


def _staff_data(employee):
    return {
        "id": employee.pk,
        "email": employee.email,
        "name": employee.name,
        "role": employee.role,
        "departments": _staff_departments(employee),
        "role_label": employee.display_role,
        "is_active": employee.is_active,
    }


def _staff_access(payload, current, valid_roles):
    role_value = payload.get("role", current.role if current else None)
    if "departments" not in payload:
        if current and "role" not in payload:
            return current.role, _staff_departments(current)
        if role_value not in valid_roles:
            raise ValueError("Choose a valid department role.")
        if role_value in PAGE_FOR_ROLE:
            return role_value, [role_value]
        return role_value, []

    departments = payload["departments"]
    if not isinstance(departments, list):
        raise ValueError("Choose departments from the department list.")
    if any(not isinstance(department, str) or department not in PAGE_FOR_ROLE for department in departments):
        raise ValueError("Choose valid departments.")
    departments = list(dict.fromkeys(departments))
    if role_value == "support":
        if departments:
            raise ValueError("Support access cannot be combined with department access.")
        return role_value, []
    if role_value is not None and role_value not in valid_roles:
        raise ValueError("Choose a valid department role.")
    if departments:
        return departments[0], departments
    return "unassigned", []


@_staff_required(set(PAGE_FOR_ROLE) | SUPPORT_ROLES)
def staff_api(request):
    User = get_user_model()
    roles = _roles(request.user)
    if request.method == "GET":
        employees = User.objects.filter(is_superuser=False).order_by("role", "email")
        if "super_admin" not in roles:
            employees = employees.filter(is_active=True)
            if not (roles & SUPPORT_ROLES):
                department_roles = _department_roles(roles)
                employees = [
                    employee for employee in employees
                    if set(_staff_departments(employee)) & department_roles
                ]
        return JsonResponse({
            "success": True,
            "staff": [_staff_data(employee) for employee in employees],
        })

    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    if "super_admin" not in roles:
        return _json_error("Only the Super Admin can manage employee accounts.", 403, "PERMISSION_DENIED")
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")

    valid_roles = {
        choice[0] for choice in User.Role.choices
        if choice[0] != User.Role.SUPER_ADMIN
    }
    if payload.get("id"):
        try:
            employee = User.objects.get(pk=int(payload["id"]), is_superuser=False)
        except (TypeError, ValueError, User.DoesNotExist):
            return _json_error("Employee account not found.", 404)
        if "is_active" in payload and not isinstance(payload["is_active"], bool):
            return _json_error("Account active state must be true or false.")
        try:
            role_value, departments = _staff_access(payload, employee, valid_roles)
        except ValueError as error:
            return _json_error(str(error))
        employee.name = str(payload.get("name", employee.name) or "").strip()[:150]
        employee.role = role_value
        employee.departments = departments
        if "is_active" in payload:
            employee.is_active = payload["is_active"]
        password = str(payload.get("password") or "")
        if password:
            try:
                validate_password(password, user=employee)
            except ValidationError as error:
                return _json_error(" ".join(error.messages))
            employee.set_password(password)
        employee.save()
    else:
        email = str(payload.get("email") or "").strip().lower()
        try:
            validate_email(email)
        except ValidationError:
            return _json_error("Enter a valid employee email address.")
        if User.objects.filter(email__iexact=email).exists():
            return _json_error("An account already exists for that email.", 409, "EMAIL_IN_USE")
        try:
            role_value, departments = _staff_access(payload, None, valid_roles)
        except ValueError as error:
            return _json_error(str(error))
        password = str(payload.get("password") or "")
        employee = User(
            email=email,
            name=str(payload.get("name") or "").strip()[:150],
            role=role_value,
            departments=departments,
        )
        try:
            validate_password(password, user=employee)
        except ValidationError as error:
            return _json_error(" ".join(error.messages))
        employee = User.objects.create_user(
            email=email,
            password=password,
            name=employee.name,
            role=role_value,
            departments=departments,
        )
    return JsonResponse({"success": True, "staff": _staff_data(employee)})


@_staff_required(set(PAGE_FOR_ROLE) | SUPPORT_ROLES)
def reports_api(request):
    if request.method != "GET":
        return _json_error("Method not allowed.", 405)
    records = _submissions_for_role(_roles(request.user))
    statuses = Counter((item.get("status") or "New") for item in records)
    pages = Counter((item.get("page") or "home") for item in records)
    monthly = defaultdict(lambda: {"enquiries": 0, "completed": 0})
    for item in records:
        created = str(item.get("created_at") or "")
        try:
            date = datetime.fromisoformat(created.replace("Z", "+00:00"))
        except ValueError:
            try:
                date = datetime.strptime(created[:10], "%Y-%m-%d")
            except ValueError:
                continue
        month = date.strftime("%Y-%m")
        monthly[month]["enquiries"] += 1
        if (item.get("status") or "").lower() == "completed":
            monthly[month]["completed"] += 1
    total = len(records)
    completed = sum(
        1 for item in records
        if (item.get("status") or "").lower() == "completed"
    )
    return JsonResponse({
        "success": True,
        "total": total,
        "completed": completed,
        "conversion_rate": round(completed * 100 / total, 1) if total else 0,
        "statuses": dict(statuses),
        "pages": dict(pages),
        "monthly": [
            {"month": month, **counts}
            for month, counts in sorted(monthly.items(), reverse=True)[:12]
        ],
    })



@csrf_exempt
def submissions_api(request):
    if request.method == "GET":
        if not request.user.is_authenticated or not request.user.is_active:
            return _json_error("Sign in to the secure admin portal.", 401, "ADMIN_REQUIRED")
        roles = _roles(request.user)
        page_filter = request.GET.get("page")
        if not (roles & (set(PAGE_FOR_ROLE) | SUPPORT_ROLES | {"super_admin"})):
            return _json_error("Your staff role does not allow this action.", 403, "PERMISSION_DENIED")
        effective_page, allowed = _allowed_submission_page(roles, page_filter)
        if not allowed:
            return _json_error("This enquiry section is outside your role.", 403, "PERMISSION_DENIED")
        if roles & SUPPORT_ROLES:
            items = db.get_submissions(effective_page)
        elif _department_roles(roles):
            items = _submissions_for_role(roles)
            if effective_page:
                items = [item for item in items if item.get("page") == effective_page]
        else:
            items = db.get_submissions(effective_page)
        return JsonResponse({"success": True, "submissions": items, "total": len(items)})

    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    saved = db.add_submission(payload)
    return JsonResponse({
        "success": True,
        "submission": saved,
        "message": "Submission recorded successfully.",
    })


@_staff_required(set(PAGE_FOR_ROLE) | SUPPORT_ROLES)
def submission_status_api(request):
    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    submission = db.get_submission(payload.get("id"))
    if not _can_manage_submission(request.user, submission):
        return _json_error("This enquiry is outside your role.", 403, "PERMISSION_DENIED")
    updated = db.update_submission_status(
        payload.get("id"), payload.get("status"), payload.get("notes")
    )
    return JsonResponse({
        "success": updated,
        "message": "Status updated." if updated else "Record not found.",
    })


@_staff_required(set(PAGE_FOR_ROLE) | SUPPORT_ROLES)
def submission_update_api(request):
    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    submission = db.get_submission(payload.get("id"))
    if not _can_manage_submission(request.user, submission):
        return _json_error("This enquiry is outside your role.", 403, "PERMISSION_DENIED")
    roles = _roles(request.user)
    role_pages = {PAGE_FOR_ROLE[role] for role in _department_roles(roles)}
    requested_page = payload.get("page", submission.get("page"))
    if role_pages and requested_page not in role_pages:
        return _json_error("You cannot reassign an enquiry to another department.", 403, "PERMISSION_DENIED")
    if "assigned_to" in payload:
        assigned_email = str(payload.get("assigned_to") or "").strip().lower()
        current_email = str(submission.get("assigned_to") or "").strip().lower()
        target_page = payload.get("page", submission.get("page"))
        if assigned_email and (
            assigned_email != current_email
            or target_page != submission.get("page")
        ):
            User = get_user_model()
            employee = User.objects.filter(
                email__iexact=assigned_email,
                is_active=True,
                is_superuser=False,
            ).first()
            if not employee:
                return _json_error("Choose an active staff account.", 400, "INVALID_ASSIGNEE")
            page_role = {page: code for code, page in PAGE_FOR_ROLE.items()}.get(target_page)
            employee_departments = set(_staff_departments(employee))
            if employee.role != "support" and page_role not in employee_departments:
                return _json_error("Assign the enquiry to Support or its matching department.", 400, "INVALID_ASSIGNEE")
            if role_pages and page_role not in role_pages:
                return _json_error("You can only assign enquiries to your own department.", 403, "PERMISSION_DENIED")
        payload["assigned_to"] = assigned_email
    updated = db.update_submission(payload.get("id"), payload)
    return JsonResponse({
        "success": updated,
        "message": "Submission updated successfully." if updated else "Record not found.",
    })


@_staff_required(set(PAGE_FOR_ROLE) | SUPPORT_ROLES)
def submission_delete_api(request):
    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    roles = _roles(request.user)
    role_pages = {PAGE_FOR_ROLE[role] for role in _department_roles(roles)}
    ids = payload.get("ids") or ([payload.get("id")] if payload.get("id") else [])
    page = payload.get("page")
    if role_pages:
        if page and page != "all" and page not in role_pages:
            return _json_error("This enquiry section is outside your role.", 403, "PERMISSION_DENIED")
        if page == "all":
            if not ids:
                removed = sum(db.delete_submissions(page=department_page) for department_page in role_pages)
                return JsonResponse({"success": True, "message": "Enquiry(s) deleted.", "removed": removed})
            page = None
        if ids:
            allowed_ids = [
                item_id for item_id in ids
                if _can_manage_submission(request.user, db.get_submission(item_id))
            ]
            if len(allowed_ids) != len(ids):
                return _json_error("One or more enquiries are outside your role.", 403, "PERMISSION_DENIED")
            ids = allowed_ids
    if not page and not ids:
        return _json_error("Specify an enquiry or section to delete.")
    removed = db.delete_submissions(ids=ids, page=page)
    return JsonResponse({"success": True, "message": "Enquiry(s) deleted.", "removed": removed})


def items_api(request):
    if request.method == "GET":
        page_filter = request.GET.get("page")
        roles = _roles(request.user) if request.user.is_authenticated and request.user.is_active else set()
        department_pages = {PAGE_FOR_ROLE[role] for role in _department_roles(roles)}
        if department_pages:
            if page_filter and page_filter != "all" and page_filter not in department_pages:
                return _json_error("This content section is outside your role.", 403, "PERMISSION_DENIED")
            if page_filter == "all" or not page_filter:
                page_filter = next(iter(department_pages)) if len(department_pages) == 1 else "all"
        elif "super_admin" in roles:
            pass
        else:
            page_filter = page_filter or "all"
        items = db.get_admin_items(page_filter)
        if department_pages and len(department_pages) > 1:
            items = [item for item in items if item.get("page") in department_pages]
        if "super_admin" not in roles and not department_pages:
            items = [item for item in items if item.get("visible")]
        return JsonResponse({"success": True, "items": items, "total": len(items)})

    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    if not request.user.is_authenticated or not request.user.is_active:
        return _json_error("Sign in to the secure admin portal.", 401, "ADMIN_REQUIRED")
    roles = _roles(request.user)
    if not (roles & CONTENT_ROLES):
        return _json_error("Your staff role cannot publish website content.", 403, "PERMISSION_DENIED")
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    page = str(payload.get("page") or "")
    role_pages = {PAGE_FOR_ROLE[role] for role in _department_roles(roles)}
    if role_pages and page not in role_pages:
        return _json_error("You can only publish content for your department.", 403, "PERMISSION_DENIED")
    if payload.get("id"):
        existing = next(
            (item for item in db.get_admin_items() if item.get("id") == payload.get("id")),
            None,
        )
        if not _can_manage_item(request.user, existing):
            return _json_error("This content item is outside your role.", 403, "PERMISSION_DENIED")
    payload = _legacy_server().attach_listing_coords(payload)
    saved = db.upsert_admin_item(payload)
    return JsonResponse({
        "success": True,
        "item": saved,
        "message": "Item published successfully and visible on main website.",
    })


@_staff_required(CONTENT_ROLES)
def items_delete_api(request):
    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    roles = _roles(request.user)
    role_pages = {PAGE_FOR_ROLE[role] for role in _department_roles(roles)}
    ids = payload.get("ids") or ([payload.get("id")] if payload.get("id") else [])
    page = payload.get("page")
    if role_pages:
        if page and page != "all" and page not in role_pages:
            return _json_error("This content section is outside your role.", 403, "PERMISSION_DENIED")
        if page == "all":
            if not ids:
                removed = sum(db.delete_admin_items(page=department_page) for department_page in role_pages)
                return JsonResponse({"success": True, "message": "Item(s) deleted from website.", "removed": removed})
            page = None
        if ids:
            all_items = {item.get("id"): item for item in db.get_admin_items()}
            if any(not _can_manage_item(request.user, all_items.get(item_id)) for item_id in ids):
                return _json_error("One or more content items are outside your role.", 403, "PERMISSION_DENIED")
    if not page and not ids:
        return _json_error("Specify a content item or section to delete.")
    removed = db.delete_admin_items(ids=ids, page=page)
    return JsonResponse({"success": True, "message": "Item(s) deleted from website.", "removed": removed})


def _architecture_content_is_public(entry):
    if (
        entry.publication_status != ArchitectureContent.PublicationStatus.PUBLISHED
        or not entry.is_active
    ):
        return False
    if entry.content_type == ArchitectureContent.ContentType.DOCUMENT:
        return (
            entry.approved
            and entry.data.get("documentVisibility") == "public"
            and entry.data.get("allowDownload") is True
        )
    return True


def _architecture_content_payload(entry):
    data = dict(entry.data or {})
    section = ARCHITECTURE_TYPE_SECTIONS[entry.content_type]
    details = dict(data)
    details.update({
        "contentSection": section,
        "publicationStatus": entry.publication_status,
        "active": entry.is_active,
        "displayOrder": entry.display_order,
        "featured": entry.featured,
        "approved": entry.approved,
        "projectRef": str(entry.project_id) if entry.project_id else "",
    })
    return {
        "id": str(entry.id),
        "page": "architecture",
        "type": section,
        "title": entry.title,
        "subtitle": data.get("subtitle", ""),
        "location": data.get("location", ""),
        "badge": "Featured" if entry.featured else "",
        "description": data.get("description", ""),
        "specs": "",
        "imageUrl": data.get("imageUrl", ""),
        "visible": _architecture_content_is_public(entry),
        "created_at": entry.created_at.isoformat(),
        "updated_at": entry.updated_at.isoformat(),
        "details": details,
    }


def _architecture_history_snapshot(entry):
    return {
        "id": str(entry.id),
        "content_type": entry.content_type,
        "title": entry.title,
        "data": entry.data,
        "publication_status": entry.publication_status,
        "approved": entry.approved,
        "is_active": entry.is_active,
        "featured": entry.featured,
        "display_order": entry.display_order,
        "project_id": str(entry.project_id) if entry.project_id else None,
    }


def _architecture_record_history(entry, action, user, snapshot=None):
    ArchitectureContentHistory.objects.create(
        entry=entry,
        entry_id_snapshot=str(entry.id),
        action=action,
        snapshot=snapshot or _architecture_history_snapshot(entry),
        changed_by=user,
    )


def _architecture_asset_ids(data):
    asset_ids = set()
    for key in ("documentFileId", "planPdfId", "cadFileId"):
        value = data.get(key)
        if not value:
            continue
        try:
            asset_ids.add(uuid.UUID(str(value)))
        except (ValueError, TypeError, AttributeError):
            return None
    return asset_ids


def _serialize_architecture_entries(entries):
    return [_architecture_content_payload(entry) for entry in entries]


def _architecture_entries(public_only):
    entries = list(ArchitectureContent.objects.select_related("project").all())
    if public_only:
        entries = [
            entry for entry in entries
            if _architecture_content_is_public(entry)
        ]
    return entries


def architecture_content_api(request):
    if request.method != "GET":
        return _json_error("Method not allowed.", 405)
    entries = _architecture_entries(public_only=True)
    return JsonResponse({
        "success": True,
        "items": _serialize_architecture_entries(entries),
        "total": len(entries),
    })


@_staff_required({"architecture", "super_admin"})
def admin_architecture_content_api(request):
    if request.method == "GET":
        entries = _architecture_entries(public_only=False)
        return JsonResponse({
            "success": True,
            "items": _serialize_architecture_entries(entries),
            "total": len(entries),
        })
    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")

    details = payload.get("details")
    if not isinstance(details, dict):
        return _json_error("Architecture content details are required.")
    section = str(details.get("contentSection") or "")
    content_type = ARCHITECTURE_SECTION_TYPES.get(section)
    if not content_type:
        return _json_error("Choose a valid Architecture content section.")
    title = str(payload.get("title") or "").strip()
    if not title:
        return _json_error("A title is required.")
    if len(title) > 250:
        return _json_error("The title must be 250 characters or fewer.")
    status = str(details.get("publicationStatus") or "draft")
    if status not in ArchitectureContent.PublicationStatus.values:
        return _json_error("Choose Draft, Published, or Archived.")
    active = details.get("active", True)
    featured = details.get("featured", False)
    approved = details.get("approved", False)
    if not all(isinstance(value, bool) for value in (active, featured, approved)):
        return _json_error("Active, featured, and approval values must be true or false.")
    display_order = details.get("displayOrder", 0)
    if isinstance(display_order, bool) or not isinstance(display_order, int) or display_order < 0:
        return _json_error("Display order must be a non-negative whole number.")
    if section == "project-showcase":
        project_code = str(details.get("projectCode") or "").strip()
        if not project_code:
            return _json_error("A Project ID is required.")
        if any(
            str(entry.data.get("projectCode") or "").strip().lower() == project_code.lower()
            and str(entry.id) != str(payload.get("id") or "")
            for entry in ArchitectureContent.objects.filter(
                content_type=ArchitectureContent.ContentType.PROJECT
            )
        ):
            return _json_error("Project ID must be unique.")
        project_category = details.get("projectCategory")
        if not isinstance(project_category, str) or project_category not in {"Residential", "Commercial", "Industrial", "Institutional", "Hospitality"}:
            return _json_error("Choose a valid project category.")

    progress = details.get("progressPercentage")
    if section == "progress-update" and progress not in (None, "") and (
        isinstance(progress, bool)
        or not isinstance(progress, int)
        or progress < 0
        or progress > 100
    ):
        return _json_error("Progress percentage must be a whole number from 0 to 100.")
    if section == "document":
        visibility = details.get("documentVisibility")
        if not isinstance(visibility, str) or visibility not in {"public", "private"}:
            return _json_error("Choose Public or Private document visibility.")
        if not isinstance(details.get("allowDownload"), bool):
            return _json_error("Choose whether the document can be downloaded.")
        if status == "published" and details.get("documentVisibility") == "public" and not approved:
            return _json_error("Approve a document before publishing it publicly.")

    entry_id = None
    if payload.get("id"):
        try:
            entry_id = uuid.UUID(str(payload["id"]))
        except (ValueError, TypeError, AttributeError):
            return _json_error("Architecture entry ID is invalid.")
    entry = ArchitectureContent.objects.filter(pk=entry_id).first() if entry_id else None
    if entry_id and not entry:
        return _json_error("Architecture entry not found.", 404)
    if entry and entry.content_type != content_type:
        return _json_error("An Architecture entry cannot be moved between content sections.")

    project = None
    project_ref = str(details.get("projectRef") or "").strip()
    if project_ref:
        try:
            project_id = uuid.UUID(project_ref)
        except (ValueError, TypeError, AttributeError):
            return _json_error("Choose a valid associated Architecture project.")
        project = ArchitectureContent.objects.filter(
            pk=project_id,
            content_type=ArchitectureContent.ContentType.PROJECT,
        ).first()
        if not project:
            return _json_error("Choose an existing Architecture project.")
        if entry and project.pk == entry.pk:
            return _json_error("A project cannot be associated with itself.")
    elif section == "progress-update":
        return _json_error("Choose the project for this progress update.")

    data = dict(details)
    for reserved in ("contentSection", "publicationStatus", "active", "featured", "approved", "displayOrder", "projectRef"):
        data.pop(reserved, None)
    asset_ids = _architecture_asset_ids(data)
    if asset_ids is None:
        return _json_error("One or more selected project documents are invalid.")
    assets = list(ArchitectureAsset.objects.filter(pk__in=asset_ids))
    if len(assets) != len(asset_ids):
        return _json_error("Upload each PDF, DWG, or DXF file before saving.")
    if any(
        asset.entry_id not in (None, entry.pk if entry else None)
        or (asset.entry_id is None and asset.uploaded_by_id != request.user.pk)
        for asset in assets
    ):
        return _json_error("You cannot attach a document uploaded by another staff member or entry.")

    previous_snapshot = _architecture_history_snapshot(entry) if entry else None
    with transaction.atomic():
        if entry is None:
            entry = ArchitectureContent(content_type=content_type, created_by=request.user)
        entry.content_type = content_type
        entry.title = title
        entry.data = data
        entry.publication_status = status
        entry.approved = approved
        entry.is_active = active
        entry.featured = featured
        entry.display_order = display_order
        entry.project = project
        entry.updated_by = request.user
        entry.save()
        for asset in assets:
            asset.entry = entry
            asset.save(update_fields=["entry"])
        _architecture_record_history(
            entry,
            "update" if previous_snapshot else "create",
            request.user,
            previous_snapshot,
        )
    entry.refresh_from_db()
    return JsonResponse({
        "success": True,
        "item": _architecture_content_payload(entry),
    })


@_staff_required({"architecture", "super_admin"})
def admin_architecture_content_delete_api(request):
    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    ids = payload.get("ids") or ([payload.get("id")] if payload.get("id") else [])
    if not isinstance(ids, list) or not ids:
        return _json_error("Choose at least one Architecture entry to delete.")
    try:
        parsed_ids = [uuid.UUID(str(entry_id)) for entry_id in ids]
    except (ValueError, TypeError, AttributeError):
        return _json_error("One or more Architecture entry IDs are invalid.")
    entries = list(ArchitectureContent.objects.filter(pk__in=parsed_ids))
    if len(entries) != len(parsed_ids):
        return _json_error("One or more Architecture entries no longer exist.")
    with transaction.atomic():
        for entry in entries:
            snapshot = _architecture_history_snapshot(entry)
            _architecture_record_history(entry, "delete", request.user, snapshot)
            entry.delete()
    return JsonResponse({"success": True, "removed": len(entries)})


@_staff_required({"architecture", "super_admin"})
def architecture_document_upload_api(request):
    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    filename = os.path.basename(str(payload.get("filename") or ""))[:255]
    extension = Path(filename).suffix.lower()
    if extension not in {".pdf", ".dwg", ".dxf"}:
        return _json_error("Use a PDF, DWG, or DXF document.")
    encoded = str(payload.get("data") or "").split(",", 1)[-1]
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        return _json_error("Could not read the uploaded document.")
    if len(raw) > 18 * 1024 * 1024:
        return _json_error("File is too large (max 18 MB).")
    if extension == ".pdf" and not raw.startswith(b"%PDF-"):
        return _json_error("Invalid PDF file.")
    if extension == ".dwg" and not re.match(rb"^AC10[0-9A-Z]{2}", raw[:6]):
        return _json_error("Invalid DWG file.")
    if extension == ".dxf" and not (
        raw.startswith(b"AutoCAD Binary DXF\r\n\x1a\x00")
        or raw.lstrip().startswith((b"0\nSECTION", b"0\r\nSECTION"))
    ):
        return _json_error("Invalid DXF file.")

    storage_key = secrets.token_hex(24) + extension
    storage_dir = settings.BASE_DIR / "uploads" / "architecture"
    storage_dir.mkdir(parents=True, exist_ok=True)
    storage_path = storage_dir / storage_key
    storage_path.write_bytes(raw)
    try:
        asset = ArchitectureAsset.objects.create(
            storage_key=storage_key,
            original_name=filename,
            content_type=mimetypes.guess_type(filename)[0] or "application/octet-stream",
            file_size=len(raw),
            uploaded_by=request.user,
        )
    except Exception:
        storage_path.unlink(missing_ok=True)
        raise
    return JsonResponse({
        "success": True,
        "document": {
            "id": str(asset.id),
            "name": asset.original_name,
            "extension": extension,
        },
    })


def architecture_document_download_api(request, asset_id):
    asset = ArchitectureAsset.objects.select_related("entry").filter(pk=asset_id).first()
    if not asset or not asset.entry:
        return _json_error("Document not found.", 404)
    entry = asset.entry
    data = entry.data or {}
    is_document = entry.content_type == ArchitectureContent.ContentType.DOCUMENT
    public_download = (
        _architecture_content_is_public(entry)
        and (not is_document or entry.approved)
    )
    if not public_download and (
        not request.user.is_authenticated
        or not (_roles(request.user) & {"architecture", "super_admin"})
    ):
        return _json_error("Document not found.", 404)
    storage_key = Path(asset.storage_key)
    if storage_key.name != asset.storage_key:
        return _json_error("Document not found.", 404)
    file_path = settings.BASE_DIR / "uploads" / "architecture" / storage_key
    if not file_path.is_file():
        return _json_error("Document file is unavailable.", 404)
    return FileResponse(
        file_path.open("rb"),
        as_attachment=True,
        filename=asset.original_name,
        content_type=asset.content_type,
    )


INVENTORY_FLAT_TYPES = ("1 BHK", "2 BHK", "3 BHK", "4 BHK")
INVENTORY_STATUSES = {
    "available": "available_flats",
    "booked": "booked_flats",
    "underDiscussion": "under_discussion_flats",
}


def _inventory_property(property_id, require_visible=False):
    property_item = next(
        (
            item for item in db.get_admin_items("real-estate")
            if str(item.get("id")) == property_id
        ),
        None,
    )
    if not property_item or (require_visible and not property_item.get("visible")):
        return None
    return property_item


def _inventory_snapshot(building):
    return {
        "id": building.id,
        "property_id": building.property_id,
        "building_name": building.building_name,
        "flat_types": building.flat_types,
        "total_flats": building.total_flats,
        "available_flats": building.available_flats,
        "booked_flats": building.booked_flats,
        "under_discussion_flats": building.under_discussion_flats,
        "last_updated": building.last_updated.isoformat(),
    }


def _inventory_history(building, action, user):
    snapshot = _inventory_snapshot(building)
    BuildingInventoryHistory.objects.create(
        id=secrets.token_hex(16),
        building_id=building.id,
        property_id=building.property_id,
        action=action,
        snapshot=snapshot,
        changed_by=user.email,
    )


def _inventory_building_payload(building):
    return _inventory_snapshot(building)


def property_inventory_api(request, property_id):
    if request.method != "GET":
        return _json_error("Method not allowed.", 405)
    if not _inventory_property(property_id, require_visible=True):
        return _json_error("Property not found.", 404, "PROPERTY_NOT_FOUND")
    buildings = BuildingInventory.objects.filter(property_id=property_id)
    return JsonResponse({
        "success": True,
        "buildings": [_inventory_building_payload(building) for building in buildings],
    })


@_staff_required({"real_estate", "super_admin"})
def admin_property_inventory_api(request):
    if request.method == "GET":
        property_id = request.GET.get("property_id", "").strip()
        if not property_id or not _inventory_property(property_id):
            return _json_error("Choose a valid Real Estate listing.", 404, "PROPERTY_NOT_FOUND")
        buildings = list(BuildingInventory.objects.filter(property_id=property_id))
        history = BuildingInventoryHistory.objects.filter(property_id=property_id)
        return JsonResponse({
            "success": True,
            "buildings": [_inventory_building_payload(building) for building in buildings],
            "history": [
                {
                    "id": record.id,
                    "building_id": record.building_id,
                    "action": record.action,
                    "snapshot": record.snapshot,
                    "changed_by": record.changed_by,
                    "created_at": record.created_at.isoformat(),
                }
                for record in history
            ],
        })

    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    property_id = str(payload.get("property_id") or "").strip()
    if not property_id or not _inventory_property(property_id):
        return _json_error("Choose a valid Real Estate listing.", 404, "PROPERTY_NOT_FOUND")

    action = payload.get("action", "save")
    building_id = str(payload.get("id") or "").strip()
    if action not in ("save", "delete"):
        return _json_error("Choose a valid inventory action.")

    if action == "delete":
        if not building_id:
            return _json_error("Choose a building to delete.")
        with transaction.atomic():
            building = BuildingInventory.objects.select_for_update().filter(
                id=building_id,
                property_id=property_id,
            ).first()
            if not building:
                return _json_error("Building not found.", 404, "BUILDING_NOT_FOUND")
            _inventory_history(building, "delete", request.user)
            building.delete()
        return JsonResponse({"success": True, "message": "Building inventory deleted."})

    building_name = str(payload.get("building_name") or "").strip()
    if not building_name or len(building_name) > 150:
        return _json_error("Enter a building name of 1 to 150 characters.")
    raw_types = payload.get("flat_types")
    if not isinstance(raw_types, dict) or set(raw_types) - set(INVENTORY_FLAT_TYPES):
        return _json_error("Provide flat counts for the supported BHK types.")

    flat_types = {}
    totals = {status: 0 for status in INVENTORY_STATUSES}
    for flat_type in INVENTORY_FLAT_TYPES:
        type_data = raw_types.get(flat_type, {"total": 0})
        allowed_counts = {"total", "available", "booked", "underDiscussion"}
        if (
            not isinstance(type_data, dict)
            or set(type_data) - allowed_counts
            or "total" not in type_data
        ):
            return _json_error("Flat-type availability contains an invalid status.")
        counts = {}
        for status in ("total", "booked", "underDiscussion"):
            count = type_data.get(status, 0)
            if type(count) is not int or count < 0 or count > 2147483647:
                return _json_error("Flat counts must be non-negative whole numbers.")
            counts[status] = count
        available = counts["total"] - counts["booked"] - counts["underDiscussion"]
        if available < 0:
            return _json_error("Booked and under-discussion flats cannot exceed the flat-type total.")
        if "available" in type_data and (
            type(type_data["available"]) is not int or type_data["available"] != available
        ):
            return _json_error("Available flats are calculated from the total and other statuses.")
        normalized = {
            "total": counts["total"],
            "available": available,
            "booked": counts["booked"],
            "underDiscussion": counts["underDiscussion"],
        }
        flat_types[flat_type] = normalized
        totals["available"] += available
        totals["booked"] += counts["booked"]
        totals["underDiscussion"] += counts["underDiscussion"]
    total_flats = sum(type_data["total"] for type_data in flat_types.values())
    if total_flats > 2147483647:
        return _json_error("Total flats exceed the supported inventory limit.")
    if "total_flats" in payload and (
        type(payload["total_flats"]) is not int or payload["total_flats"] != total_flats
    ):
        return _json_error("Total flats must equal available, booked, and under-discussion flats.")

    try:
        with transaction.atomic():
            if building_id:
                building = BuildingInventory.objects.select_for_update().filter(
                    id=building_id,
                    property_id=property_id,
                ).first()
                if not building:
                    return _json_error("Building not found.", 404, "BUILDING_NOT_FOUND")
                action_name = "update"
            else:
                building = BuildingInventory(
                    id=secrets.token_hex(16),
                    property_id=property_id,
                )
                action_name = "create"
            duplicate = BuildingInventory.objects.select_for_update().filter(
                property_id=property_id,
                building_name__iexact=building_name,
            ).exclude(pk=building.id if building_id else None)
            if duplicate.exists():
                return _json_error(
                    "A building with this name already exists in the project.",
                    409,
                    "DUPLICATE_BUILDING",
                )
            building.building_name = building_name
            building.flat_types = flat_types
            building.total_flats = total_flats
            building.available_flats = totals["available"]
            building.booked_flats = totals["booked"]
            building.under_discussion_flats = totals["underDiscussion"]
            building.save()
            _inventory_history(building, action_name, request.user)
    except IntegrityError:
        return _json_error("A building with this name already exists in the project.", 409, "DUPLICATE_BUILDING")

    return JsonResponse({
        "success": True,
        "building": _inventory_building_payload(building),
        "message": "Building inventory saved.",
    })


@_staff_required(set(PAGE_FOR_ROLE) | SUPPORT_ROLES)
def clients_api(request):
    if request.method != "GET":
        return _json_error("Method not allowed.", 405)
    client_id = request.GET.get("id", "").strip().upper()
    search = request.GET.get("q", "").strip()
    roles = _roles(request.user)
    has_department_scope = bool(_department_roles(roles))
    if client_id:
        profile = db.get_client_profile(client_id)
        if not profile:
            return _json_error("Client ID not found.", 404)
        if has_department_scope:
            forms = _client_submissions(roles, profile)
            if not forms:
                return _json_error("This client is outside your role.", 403, "PERMISSION_DENIED")
            profile["submissions"] = forms
            profile["form_count"] = len(forms)
        return JsonResponse({"success": True, "client": profile})
    clients = db.list_users(search)
    if has_department_scope:
        scoped_clients = []
        for client in clients:
            forms = _client_submissions(roles, client)
            if forms:
                client["form_count"] = len(forms)
                scoped_clients.append(client)
        clients = scoped_clients
    return JsonResponse({"success": True, "clients": clients, "total": len(clients)})


@_staff_required(SUPPORT_ROLES)
def admin_desk_api(request):
    if request.method != "GET":
        return _json_error("Method not allowed.", 405)
    after_id = request.GET.get("after", "").strip()
    return JsonResponse({
        "success": True,
        "desk": _legacy_server().desk_payload(after_id or None),
    })


@_staff_required(SUPPORT_ROLES)
def admin_chat_api(request):
    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    result = _legacy_server().handle_admin_chat(
        payload.get("message") or "", payload.get("after_id") or None
    )
    return JsonResponse(result)


@_staff_required(CONTENT_ROLES)
def listing_recommend_api(request):
    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    try:
        listing = _legacy_server().recommend_listing(
            (payload.get("notes") or "").strip(),
            payload.get("fields") if isinstance(payload.get("fields"), dict) else {},
        )
    except Exception:
        logger.exception("Listing recommendation failed")
        return _json_error("Could not build recommendation.", 500)
    page = listing.get("page") if isinstance(listing, dict) else None
    role_pages = {PAGE_FOR_ROLE[role] for role in _department_roles(_roles(request.user))}
    if role_pages and page and page not in role_pages:
        return _json_error("This recommendation is outside your role.", 403, "PERMISSION_DENIED")
    return JsonResponse({"success": True, "listing": listing})


@_staff_required(SUPPORT_ROLES)
def admin_mail_api(request):
    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    result = _legacy_server().send_admin_client_mail(
        client_id=payload.get("client_id") or "",
        to_email=payload.get("to") or payload.get("email") or "",
        name=payload.get("name") or "",
        subject=payload.get("subject") or "",
        message=payload.get("message") or "",
        form_id=payload.get("form_id") or "",
    )
    return JsonResponse(result, status=200 if result.get("success") else 400)


@_staff_required(CONTENT_ROLES)
def admin_upload_api(request):
    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    filename = os.path.basename(str(payload.get("filename") or "upload"))
    data = str(payload.get("data") or "")
    if not data:
        return _json_error("No file data received.")
    ext = os.path.splitext(filename)[1].lower()
    allowed = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".mp4", ".webm", ".mov", ".pdf"}
    if ext not in allowed:
        return _json_error("Unsupported file type. Use an image, video, or PDF.")
    encoded = data.split(",", 1)[1] if "," in data else data
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        return _json_error("Could not read the uploaded file.")
    if len(raw) > 18 * 1024 * 1024:
        return _json_error("File is too large (max 18 MB).")
    image_formats = {
        ".jpg": "JPEG",
        ".jpeg": "JPEG",
        ".png": "PNG",
        ".webp": "WEBP",
        ".gif": "GIF",
    }

    if ext in image_formats:
        try:
            image = Image.open(io.BytesIO(raw))
            image.verify()
            if image.format != image_formats[ext]:
                return _json_error("File content does not match its extension.")
        except (UnidentifiedImageError, OSError, ValueError):
            return _json_error("Invalid or corrupted image file.")

    elif ext == ".pdf" and not raw.startswith(b"%PDF-"):
        return _json_error("Invalid PDF file.")

    elif ext in {".mp4", ".mov"} and raw[4:8] != b"ftyp":
        return _json_error("Invalid video file.")

    elif ext == ".webm" and not raw.startswith(b"\x1A\x45\xDF\xA3"):
        return _json_error("Invalid WebM video file.")

    upload_dir = settings.BASE_DIR / "images" / "listings"
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", filename) or "file" + ext
    output_name = f"{int(time.time())}_{secrets.randbelow(900) + 100}_{safe_name}"
    (upload_dir / output_name).write_bytes(raw)
    return JsonResponse({
        "success": True,
        "path": f"images/listings/{output_name}",
        "message": "File uploaded.",
    })



def geocode_api(request):
    if request.method != "GET":
        return _json_error("Method not allowed.", 405)
    query = request.GET.get("q", "").strip()
    if not query:
        return _json_error("Missing location query.")
    found = _legacy_server().resolve_maps_query(query)
    if not found:
        return _json_error("Location not found.", 404)
    return JsonResponse({"success": True, "lat": found["lat"], "lng": found["lng"], "query": query})


@csrf_exempt
def user_register_api(request):
    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    email = str(payload.get("email") or "").strip().lower()
    phone = _legacy_server().phone_digits(payload.get("phone"))
    if not email or "@" not in email:
        return _json_error("A valid email address is required.", 400, "INVALID_EMAIL")
    if len(phone) < 10:
        return _json_error("A valid 10-digit mobile number is required to create an account.", 400, "INVALID_PHONE")
    if email == _legacy_server().ADMIN_FIXED_EMAIL:
        return _json_error("This email is reserved for administration.", 400, "RESERVED_EMAIL")
    if settings.PERSISTENT_OTP:
        from . import persistent_otp

        user = persistent_otp.get_registered_client(email)
        if not user or user["phone"] != phone:
            return _json_error(
                "Verify your email and phone with an OTP before creating an account.",
                403,
                "OTP_REQUIRED",
            )
        return JsonResponse({"success": True, "user": user, "message": "Account verified."})
    user = db.upsert_user(payload)
    return JsonResponse({"success": True, "user": user, "message": "Account saved to the FinProp database."})


@csrf_exempt
def send_otp_api(request):
    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    email = str(payload.get("email") or "").strip().lower()
    name = str(payload.get("name") or "").strip() or "Client"
    phone = str(payload.get("phone") or "").strip()
    server = _legacy_server()
    digits = server.phone_digits(phone)
    if not email or "@" not in email:
        return _json_error("A valid recipient email address is required.", 400, "INVALID_EMAIL")
    try:
        validate_email(email)
    except ValidationError:
        return _json_error("A valid recipient email address is required.", 400, "INVALID_EMAIL")
    if len(name) > 150:
        return _json_error("Name must be 150 characters or fewer.", 400, "INVALID_NAME")
    if len(digits) < 10:
        return _json_error("A valid 10-digit mobile number is required before sending OTP.", 400, "INVALID_PHONE")
    if len(digits) > 32:
        return _json_error("Please enter a valid mobile number.", 400, "INVALID_PHONE")
    if email == server.ADMIN_FIXED_EMAIL:
        return _json_error("This email is reserved. Please use Sign In.", 400, "RESERVED_EMAIL")
    if settings.PERSISTENT_OTP:
        from . import persistent_otp

        try:
            return JsonResponse(persistent_otp.send_otp(email, name, digits))
        except persistent_otp.OTPError as error:
            response = _json_error(error.message, error.status, error.code)
            if error.retry_after:
                response["Retry-After"] = str(error.retry_after)
            return response

    existing = db.get_otp(email)
    if existing:
        remaining = OTP_COOLDOWN_SECONDS - (
            time.time() - float(existing.get("last_sent_at") or 0)
        )
        if remaining > 0:
            retry_after = int(remaining) + 1
            response = _json_error(
                f"Please wait {retry_after} seconds before requesting another OTP.",
                429,
                "OTP_RATE_LIMITED",
            )
            response["Retry-After"] = str(retry_after)
            return response
    otp_code = f"{secrets.randbelow(900000) + 100000:06d}"
    db.set_otp(email, otp_code, time.time() + 600, digits)
    subject = f"{otp_code} is your FinProp verification code"
    html = server.build_otp_html(name, otp_code, email)
    text = (
        f"Hello {name},\n\nYour FinProp verification code is: {otp_code}\n\n"
        f"This code verifies your email ({email}) and mobile ending {digits[-4:]}.\n"
        "This code is valid for 10 minutes. If you did not request it, please ignore this email."
    )
    result = server.send_real_email(email, subject, html, text)
    db.log_email(email, subject, "otp", result.get("success"), result.get("error_code", ""))
    response = {
        "success": bool(result.get("success")),
        "delivered": bool(result.get("success")),
        "recipient": email,
        "message": (
            f"Verification code delivered to {email}. Please check your inbox."
            if result.get("success") else result.get("message", "Email delivery is unavailable.")
        ),
    }
    if not result.get("success"):
        response["error_code"] = result.get("error_code")
        if settings.DEBUG:
            response["demo_otp"] = otp_code
    return JsonResponse(response, status=200 if result.get("success") or settings.DEBUG else 503)


@csrf_exempt
def verify_otp_api(request):
    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    email = str(payload.get("email") or "").strip().lower()
    submitted_otp = str(payload.get("otp") or "").strip()
    phone = str(payload.get("phone") or "").strip()
    digits = _legacy_server().phone_digits(phone)
    if not email or "@" not in email:
        return _json_error("A valid email address is required.", 400, "INVALID_EMAIL")
    try:
        validate_email(email)
    except ValidationError:
        return _json_error("A valid email address is required.", 400, "INVALID_EMAIL")
    if len(digits) < 10:
        return _json_error("A valid 10-digit mobile number is required to verify your account.", 400, "INVALID_PHONE")
    if len(digits) > 32:
        return _json_error("Please enter a valid mobile number.", 400, "INVALID_PHONE")
    if not re.fullmatch(r"\d{6}", submitted_otp):
        return _json_error("Enter the 6-digit verification code.", 400, "INVALID_OTP")
    name = str(payload.get("name") or "").strip()
    if len(name) > 150:
        return _json_error("Name must be 150 characters or fewer.", 400, "INVALID_NAME")
    if settings.PERSISTENT_OTP:
        from . import persistent_otp

        try:
            return JsonResponse(persistent_otp.verify_otp(
                email,
                submitted_otp,
                name,
                digits,
            ))
        except persistent_otp.OTPError as error:
            return _json_error(error.message, error.status, error.code)

    record = db.get_otp(email)
    if not record:
        return _json_error("No active OTP found for this email. Please request a new code.", 400, "NO_OTP_FOUND")
    if time.time() > record["expires_at"]:
        db.delete_otp(email)
        return _json_error("The OTP code has expired. Please request a new one.", 400, "OTP_EXPIRED")
    if record.get("phone") and _legacy_server().phone_digits(record["phone"]) != digits:
        return _json_error("This OTP was issued for a different mobile number. Request a new code.", 400, "PHONE_MISMATCH")
    attempts = int(record.get("attempts") or 0)
    if attempts >= OTP_MAX_ATTEMPTS:
        db.delete_otp(email)
        return _json_error(
            "Too many incorrect verification attempts. Please request a new code.",
            400,
            "OTP_ATTEMPTS_EXCEEDED",
        )
    if not secrets.compare_digest(submitted_otp, str(record["otp"])):
        db.increment_otp_attempts(email)
        if attempts + 1 >= OTP_MAX_ATTEMPTS:
            db.delete_otp(email)
            return _json_error(
                "Too many incorrect verification attempts. Please request a new code.",
                400,
                "OTP_ATTEMPTS_EXCEEDED",
            )
        return _json_error(
            f"Incorrect verification code. Please check and try again. "
            f"{OTP_MAX_ATTEMPTS - attempts - 1} attempts remaining.",
            400,
            "INVALID_OTP",
        )
    db.delete_otp(email)
    user = db.upsert_user({
        "email": email,
        "name": name,
        "phone": phone,
        "method": "otp",
    })
    return JsonResponse({"success": True, "message": "OTP verified successfully.", "user": user})


@csrf_exempt
def send_email_api(request):
    if request.method != "POST":
        return _json_error("Method not allowed.", 405)
    payload = _json_body(request)
    if payload is None:
        return _json_error("A valid JSON request is required.")
    recipient = str(payload.get("to") or "").strip()
    name = str(payload.get("name") or "").strip() or "Client"
    subject = payload.get("subject") or "Notification from FinProp Management"
    message = payload.get("message") or "Thank you for contacting FinProp."
    details = payload.get("details") if isinstance(payload.get("details"), dict) else {}
    if not recipient or "@" not in recipient:
        return _json_error("Valid recipient email is required.", 400, "INVALID_EMAIL")
    recent_emails = db.count_recent_emails(recipient, minutes=10)
    if recent_emails >= 5:
        return _json_error(
            "Too many emails requested. Please try again after 10 minutes.",
            429,
            "EMAIL_RATE_LIMITED",
        )
    server = _legacy_server()
    try:
        user = db.upsert_user({
            "name": name,
            "email": recipient,
            "phone": details.get("Phone") or details.get("Client Phone") or payload.get("phone", ""),
            "method": "form",
        })
        client_id = (user or {}).get("public_id") or ""
        if client_id:
            details = dict(details)
            details["Client ID"] = client_id
    except Exception:
        logger.exception("Could not attach a client ID to an email")
    slot = payload.get("slot") or details.get("Slot") or ""
    visit_timestamp = db.parse_scheduled_at(slot)
    if visit_timestamp:
        visit_when = db.format_scheduled_at(visit_timestamp)
        details = dict(details)
        details["Visit Date & Time"] = visit_when
        details["Email reminders"] = "24 hours before, 2 hours before, and at the scheduled time"
        if "we will email reminders" not in str(message).lower():
            message = (
                str(message).rstrip()
                + f" We will email reminders to {recipient} 24 hours before, 2 hours before, "
                + f"and at your visit time ({visit_when})."
            )
    html = server.build_notification_html(name, subject, message, details)
    result = server.send_real_email(recipient, subject, html, str(message))
    db.log_email(recipient, subject, "notification", result.get("success"), result.get("error_code", ""))
    return JsonResponse(result, status=200 if result.get("success") else 502)


def admin_portal_entry(request):
    from django.shortcuts import redirect

    if request.user.is_authenticated and request.user.is_active:
        return redirect("/admin/dashboard.html?stay=1")
    return redirect("/auth.html?next=admin#login")


def website_file(request, path=""):
    path = path or "index.html"
    if path == "admin/dashboard.html":
        if not request.user.is_authenticated or not request.user.is_active:
            from django.shortcuts import redirect

            return redirect("/admin-portal/")
        path_on_disk = settings.BASE_DIR / "admin" / "dashboard.html"
        role_label = request.user.display_role
        boot = {
            "email": request.user.email,
            "name": request.user.name or request.user.email,
            "role": _role(request.user),
            "role_label": role_label,
            "departments": _staff_departments(request.user),
        }
        try:
            content = path_on_disk.read_text(encoding="utf-8")
        except OSError:
            return HttpResponse("Dashboard not found.", status=404)
        injection = (
            "<script>window.__FP_ADMIN_BOOT="
            + json.dumps(boot, ensure_ascii=True)
            + ";</script>"
        )
        content = content.replace("<head>", "<head>" + injection, 1)
        get_token(request)
        response = HttpResponse(content, content_type="text/html; charset=utf-8")
        response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response["Pragma"] = "no-cache"
        return response

    if path.startswith("/") or "\\" in path or "\x00" in path:
        return HttpResponse("Not found.", status=404)
    segments = Path(path).parts
    if any(segment.startswith(".") for segment in segments):
        return HttpResponse("Not found.", status=404)
    if any(segment in {"backend", "portal", "data", "uploads", "__pycache__"} for segment in segments):
        return HttpResponse("Not found.", status=404)
    if path.lower() in {
        "manage.py", "server.py", "database.py", "requirements.txt",
        "readme.md", "run_instructions.txt", "quick_start.txt",
    } or path.lower().endswith((".py", ".pyc", ".db", ".sqlite", ".sqlite3", ".json", ".md", ".txt")):
        return HttpResponse("Not found.", status=404)
    if not Path(path).suffix:
        candidate = settings.BASE_DIR / (path + ".html")
        if candidate.is_file():
            path += ".html"
    if Path(path).suffix.lower() not in {
        ".html", ".css", ".js", ".png", ".jpg", ".jpeg", ".webp", ".gif",
        ".svg", ".ico", ".mp4", ".m4v", ".webm", ".mov", ".ogg", ".ogv",
        ".woff", ".woff2", ".ttf", ".pdf",
    }:
        return HttpResponse("Not found.", status=404)
    resolved = (settings.BASE_DIR / path).resolve()
    try:
        resolved.relative_to(settings.BASE_DIR.resolve())
    except ValueError:
        return HttpResponse("Not found.", status=404)
    if not resolved.is_file():
        return HttpResponse("Not found.", status=404)
    if path.lower() in {"auth.html", "login.html", "signup.html"}:
        query = parse_qs(request.META.get("QUERY_STRING", ""))
        if query.get("embed", [""])[0] != "1" and query.get("next", [""])[0] != "admin":
            from django.shortcuts import redirect

            return redirect("/index.html")
        if (
            query.get("next", [""])[0] == "admin"
            and request.user.is_authenticated
            and request.user.is_active
        ):
            from django.shortcuts import redirect

            return redirect("/admin/dashboard.html")
    import mimetypes

    content_type = mimetypes.guess_type(str(resolved))[0]
    if resolved.suffix.lower() in {".mp4", ".m4v", ".webm", ".mov", ".ogg", ".ogv"}:
        from django.http import StreamingHttpResponse

        size = resolved.stat().st_size
        range_header = request.headers.get("Range", "")
        range_match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
        if range_header and not range_match:
            response = HttpResponse(status=416)
            response["Content-Range"] = f"bytes */{size}"
            return response
        start, end, status = 0, size - 1, 200
        if range_match:
            first, last = range_match.groups()
            if first:
                start = int(first)
            if last:
                end = int(last)
            end = min(end, size - 1)
            if start > end or start >= size:
                response = HttpResponse(status=416)
                response["Content-Range"] = f"bytes */{size}"
                return response
            status = 206

        def file_chunks():
            with resolved.open("rb") as media_file:
                media_file.seek(start)
                remaining = end - start + 1
                while remaining:
                    chunk = media_file.read(min(65536, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk

        response = StreamingHttpResponse(
            file_chunks(), status=status, content_type=content_type
        )
        response["Content-Length"] = str(end - start + 1)
        response["Accept-Ranges"] = "bytes"
        if status == 206:
            response["Content-Range"] = f"bytes {start}-{end}/{size}"
    else:
        response = FileResponse(resolved.open("rb"), content_type=content_type)
    if resolved.suffix.lower() in {".html", ".js"}:
        get_token(request)
        response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response["Pragma"] = "no-cache"
    return response
