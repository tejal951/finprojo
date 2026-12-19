import base64
import io
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from PIL import Image

import database as legacy_db
from portal.models import BuildingInventory, BuildingInventoryHistory
import server


class DatabaseDeletionTests(TestCase):
    def test_delete_all_rows_persists_after_database_reinitializes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch.multiple(
                legacy_db,
                DATA_DIR=temp_dir,
                DB_PATH=os.path.join(temp_dir, "finprop.db"),
                SUBMISSIONS_JSON=os.path.join(temp_dir, "submissions.json"),
                ADMIN_ITEMS_JSON=os.path.join(temp_dir, "admin_items.json"),
                _initialized=False,
            ):
                legacy_db.init_db()
                legacy_db.add_submission({
                    "id": "delete-all-test",
                    "page": "finance",
                    "name": "Test Client",
                })
                self.assertEqual(legacy_db.delete_submissions(page="all"), 1)
                self.assertEqual(legacy_db.get_submissions(), [])

                existing_items = legacy_db.get_admin_items()
                self.assertTrue(existing_items)
                self.assertEqual(
                    legacy_db.delete_admin_items(page="all"),
                    len(existing_items),
                )
                self.assertEqual(legacy_db.get_admin_items(), [])

                legacy_db._initialized = False
                self.assertEqual(legacy_db.get_admin_items(), [])


class PublicPageRoutingTests(TestCase):
    def test_extensionless_page_url_serves_matching_html_file(self):
        response = self.client.get("/real-estate")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/html")
        self.assertContains(response, "<html")

    def test_admin_portal_uses_separate_login_entry_and_public_signup_hides_admin_link(self):
        response = self.client.get("/admin-portal/")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/auth.html?next=admin#login")
        signup = self.client.get("/auth.html?embed=1#signup")
        self.assertEqual(signup.status_code, 200)
        self.assertNotContains(signup, "Authorized access?")

    def test_admin_portal_assets_are_served_before_django_admin_routes(self):
        assets = [
            ("/admin/admin.css", "text/css"),
            ("/admin/admin.js", "javascript"),
            ("/admin/session.js", "javascript"),
        ]
        for path, expected_type in assets:
            with self.subTest(path=path):
                response = self.client.get(path)

                self.assertEqual(response.status_code, 200)
                self.assertIn(expected_type, response["Content-Type"])

    def test_health_endpoint_checks_database_connection(self):
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})


class ListingLocationTests(TestCase):
    def test_explicit_admin_coordinates_replace_any_previous_coordinates(self):
        payload = {
            "page": "real-estate",
            "details": {
                "maps": "18.5912, 73.7389",
                "lat": 18.5204,
                "lng": 73.8567,
                "address": "Hinjewadi Phase 1, Pune",
            },
        }
        with patch("server.resolve_maps_query") as resolve:
            result = server.attach_listing_coords(payload)

        resolve.assert_not_called()
        self.assertEqual(result["details"]["lat"], 18.5912)
        self.assertEqual(result["details"]["lng"], 73.7389)
        self.assertEqual(result["details"]["locationCoordinatesSource"], "admin")

    def test_unresolved_maps_link_falls_back_to_the_admin_address(self):
        payload = {
            "page": "real-estate",
            "location": "Loni Kalbhor, Pune",
            "details": {
                "maps": "https://maps.app.goo.gl/example",
                "lat": 18.5204,
                "lng": 73.8567,
                "address": "Kawadigaon Road",
                "locality": "Loni Kalbhor",
                "city": "Pune",
                "state": "Maharashtra",
            },
        }
        with patch(
            "server.resolve_maps_query",
            side_effect=[None, {"lat": 18.516, "lng": 73.94}],
        ) as resolve:
            result = server.attach_listing_coords(payload)

        self.assertEqual(
            resolve.call_args_list[1].args[0],
            "Kawadigaon Road, Loni Kalbhor, Pune, Maharashtra",
        )
        self.assertEqual(result["details"]["lat"], 18.516)
        self.assertEqual(result["details"]["lng"], 73.94)
        self.assertEqual(result["details"]["locationCoordinatesSource"], "admin")

    def test_unresolved_maps_link_does_not_keep_stale_city_coordinates(self):
        payload = {
            "page": "real-estate",
            "location": "Pune, Maharashtra",
            "details": {
                "maps": "https://maps.app.goo.gl/example",
                "lat": 18.5204,
                "lng": 73.8567,
                "city": "Pune",
                "state": "Maharashtra",
            },
        }
        with patch("server.resolve_maps_query", return_value=None):
            result = server.attach_listing_coords(payload)

        self.assertNotIn("lat", result["details"])
        self.assertNotIn("lng", result["details"])
        self.assertNotIn("locationCoordinatesSource", result["details"])


class PropertyInventoryApiTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.staff = get_user_model().objects.create_user(
            email="property-manager@finprop.test",
            password="secure-password-123",
            role="real_estate",
        )
        self.property = {"id": "property-1", "page": "real-estate", "visible": True}
        self.items_patch = patch("portal.views.db.get_admin_items", return_value=[self.property])
        self.items_patch.start()
        self.addCleanup(self.items_patch.stop)
        self.client.force_login(self.staff)
        self.payload = {
            "property_id": "property-1",
            "building_name": "Tower A",
            "flat_types": {
                "1 BHK": {"total": 4, "booked": 1, "underDiscussion": 0},
                "2 BHK": {"total": 7, "booked": 2, "underDiscussion": 1},
            },
            "total_flats": 11,
        }

    def save_inventory(self, payload):
        return self.client.post(
            "/api/admin/property-inventory",
            data=json.dumps(payload),
            content_type="application/json",
        )

    def test_staff_can_create_update_publish_and_delete_building_inventory_with_history(self):
        created = self.save_inventory(self.payload)

        self.assertEqual(created.status_code, 200)
        building = BuildingInventory.objects.get(property_id="property-1")
        self.assertEqual(building.total_flats, 11)
        self.assertEqual(building.available_flats, 7)
        self.assertEqual(building.booked_flats, 3)
        self.assertEqual(building.under_discussion_flats, 1)

        self.client.logout()
        public = self.client.get("/api/property-inventory/property-1")
        self.assertEqual(public.status_code, 200)
        self.assertEqual(public.json()["buildings"][0]["flat_types"]["2 BHK"]["available"], 4)

        self.client.force_login(self.staff)
        updated_payload = dict(self.payload, id=building.id, building_name="Tower A - North")
        updated_payload["flat_types"] = {
            "2 BHK": {"total": 4, "booked": 2, "underDiscussion": 0}
        }
        updated_payload["total_flats"] = 4
        updated = self.save_inventory(updated_payload)
        self.assertEqual(updated.status_code, 200)

        deleted = self.save_inventory({
            "action": "delete",
            "id": building.id,
            "property_id": "property-1",
        })
        self.assertEqual(deleted.status_code, 200)
        self.assertFalse(BuildingInventory.objects.filter(id=building.id).exists())
        self.assertCountEqual(
            list(BuildingInventoryHistory.objects.filter(building_id=building.id).values_list("action", flat=True)),
            ["create", "update", "delete"],
        )

    def test_inventory_rejects_negative_counts_and_inconsistent_totals(self):
        negative = json.loads(json.dumps(self.payload))
        negative["flat_types"]["1 BHK"]["booked"] = -1
        inconsistent = dict(self.payload, total_flats=12)
        overbooked = json.loads(json.dumps(self.payload))
        overbooked["flat_types"]["1 BHK"]["booked"] = 5
        overbooked["flat_types"]["1 BHK"]["available"] = 0

        for payload in (negative, inconsistent, overbooked):
            with self.subTest(payload=payload):
                response = self.save_inventory(payload)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(BuildingInventory.objects.count(), 0)

    def test_inventory_admin_api_requires_real_estate_staff_and_public_listing_visibility(self):
        self.client.logout()
        unauthenticated = self.client.get("/api/admin/property-inventory?property_id=property-1")
        self.assertEqual(unauthenticated.status_code, 401)

        finance_user = get_user_model().objects.create_user(
            email="finance-manager@finprop.test",
            password="secure-password-123",
            role="finance",
        )
        self.client.force_login(finance_user)
        forbidden = self.save_inventory(self.payload)
        self.assertEqual(forbidden.status_code, 403)

        self.property["visible"] = False
        public_hidden = self.client.get("/api/property-inventory/property-1")
        self.assertEqual(public_hidden.status_code, 404)

    def test_inventory_rejects_duplicate_building_names_case_insensitively(self):
        first = self.save_inventory(self.payload)
        self.assertEqual(first.status_code, 200)

        duplicate = json.loads(json.dumps(self.payload))
        duplicate["building_name"] = "tower a"
        duplicate_response = self.save_inventory(duplicate)

        self.assertEqual(duplicate_response.status_code, 409)
        self.assertEqual(duplicate_response.json()["error_code"], "DUPLICATE_BUILDING")

    def test_database_rejects_inventory_with_inconsistent_aggregate_counts(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                BuildingInventory.objects.create(
                    id="inconsistent-inventory",
                    property_id="property-1",
                    building_name="Tower B",
                    total_flats=2,
                    available_flats=2,
                    booked_flats=1,
                    under_discussion_flats=0,
                )


class OtpProtectionTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.payload = {
            "email": "client@finprop.test",
            "name": "Client",
            "phone": "4155550100",
        }

    def set_legacy_server_phone_parser(self, legacy_server):
        legacy_server.return_value.ADMIN_FIXED_EMAIL = "admin@finprop.test"
        legacy_server.return_value.phone_digits.side_effect = lambda value: "".join(
            character for character in str(value or "") if character.isdigit()
        )

    def test_fourth_incorrect_attempt_keeps_otp_active(self):
        otp_record = {
            "otp": "123456",
            "expires_at": 2000,
            "phone": "4155550100",
            "attempts": 3,
            "last_sent_at": 950,
        }
        with patch("portal.views._legacy_server") as legacy_server:
            self.set_legacy_server_phone_parser(legacy_server)
            with patch(
                "portal.views.db.get_otp", return_value=otp_record
            ), patch("portal.views.db.increment_otp_attempts") as increment, patch(
                "portal.views.db.delete_otp"
            ) as delete_otp, patch(
                "portal.views.secrets.compare_digest", return_value=False
            ), patch("portal.views.time.time", return_value=1000):
                response = self.client.post(
                    "/api/verify-otp",
                    data=json.dumps(dict(self.payload, otp="654321")),
                    content_type="application/json",
                )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error_code"], "INVALID_OTP")
        increment.assert_called_once_with(self.payload["email"])
        delete_otp.assert_not_called()

    def test_send_otp_enforces_cooldown(self):
        with patch("portal.views._legacy_server") as legacy_server:
            self.set_legacy_server_phone_parser(legacy_server)
            with patch(
                "portal.views.db.get_otp", return_value={"last_sent_at": 950}
            ), patch("portal.views.db.set_otp") as set_otp, patch(
                "portal.views.time.time", return_value=1000
            ):
                response = self.client.post(
                    "/api/send-otp",
                    data=json.dumps(self.payload),
                    content_type="application/json",
                )

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()["error_code"], "OTP_RATE_LIMITED")
        self.assertEqual(response["Retry-After"], "11")
        set_otp.assert_not_called()

    def test_fifth_incorrect_attempt_deletes_otp(self):
        otp_record = {
            "otp": "123456",
            "expires_at": 2000,
            "phone": "4155550100",
            "attempts": 4,
            "last_sent_at": 950,
        }
        with patch("portal.views._legacy_server") as legacy_server:
            self.set_legacy_server_phone_parser(legacy_server)
            with patch(
                "portal.views.db.get_otp", return_value=otp_record
            ), patch("portal.views.db.increment_otp_attempts") as increment, patch(
                "portal.views.db.delete_otp"
            ) as delete_otp, patch(
                "portal.views.db.upsert_user"
            ) as upsert_user, patch(
                "portal.views.secrets.compare_digest", return_value=False
            ), patch("portal.views.time.time", return_value=1000):
                response = self.client.post(
                    "/api/verify-otp",
                    data=json.dumps(dict(self.payload, otp="654321")),
                    content_type="application/json",
                )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error_code"], "OTP_ATTEMPTS_EXCEEDED")
        increment.assert_called_once_with(self.payload["email"])
        delete_otp.assert_called_once_with(self.payload["email"])
        upsert_user.assert_not_called()

    def test_email_delivery_failure_is_not_reported_as_success(self):
        with patch("portal.views._legacy_server") as legacy_server:
            self.set_legacy_server_phone_parser(legacy_server)
            legacy_server.return_value.build_otp_html.return_value = "<p>OTP</p>"
            legacy_server.return_value.send_real_email.return_value = {
                "success": False,
                "error_code": "SEND_ERROR",
                "message": "Unavailable",
            }
            with patch("portal.views.db.get_otp", return_value=None), patch(
                "portal.views.db.set_otp"
            ), patch("portal.views.db.log_email"), patch(
                "portal.views.time.time", return_value=1000
            ):
                response = self.client.post(
                    "/api/send-otp",
                    data=json.dumps(self.payload),
                    content_type="application/json",
                )

        self.assertFalse(response.json()["success"])
        self.assertFalse(response.json()["delivered"])


class PersistentOtpApiTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.payload = {
            "email": "client@finprop.test",
            "name": "Client",
            "phone": "4155550100",
        }

    def set_legacy_server_phone_parser(self, legacy_server):
        legacy_server.return_value.ADMIN_FIXED_EMAIL = "admin@finprop.test"
        legacy_server.return_value.phone_digits.side_effect = lambda value: "".join(
            character for character in str(value or "") if character.isdigit()
        )

    @override_settings(PERSISTENT_OTP=True)
    def test_send_otp_uses_persistent_delivery_service(self):
        with patch("portal.views._legacy_server") as legacy_server:
            self.set_legacy_server_phone_parser(legacy_server)
            with patch(
                "portal.persistent_otp.send_otp",
                return_value={
                    "success": True,
                    "delivered": True,
                    "recipient": self.payload["email"],
                    "message": "Verification code delivered.",
                },
            ) as send_otp:
                response = self.client.post(
                    "/api/send-otp",
                    data=json.dumps(self.payload),
                    content_type="application/json",
                )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["delivered"])
        send_otp.assert_called_once_with(
            self.payload["email"],
            self.payload["name"],
            "4155550100",
        )

    @override_settings(PERSISTENT_OTP=True)
    def test_verify_otp_uses_persistent_service(self):
        payload = dict(self.payload, otp="123456")
        with patch("portal.views._legacy_server") as legacy_server:
            self.set_legacy_server_phone_parser(legacy_server)
            with patch(
                "portal.persistent_otp.verify_otp",
                return_value={"success": True, "message": "OTP verified.", "user": {}},
            ) as verify_otp:
                response = self.client.post(
                    "/api/verify-otp",
                    data=json.dumps(payload),
                    content_type="application/json",
                )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        verify_otp.assert_called_once_with(
            self.payload["email"],
            "123456",
            self.payload["name"],
            "4155550100",
        )


class AdminBootstrapTests(TestCase):
    def test_initial_admin_is_created_once_from_environment(self):
        email = "admin-bootstrap@finprop.test"
        initial_password = "A-Random-Strong-Phrase-930!"
        with patch.dict(
            os.environ,
            {
                "INITIAL_ADMIN_EMAIL": email,
                "INITIAL_ADMIN_PASSWORD": initial_password,
            },
        ):
            call_command("bootstrap_admin")
            user = get_user_model().objects.get(email=email)
            self.assertTrue(user.is_superuser)
            self.assertTrue(user.is_staff)
            self.assertTrue(user.check_password(initial_password))
            response = self.client.post(
                "/api/admin/login",
                data=json.dumps({"email": email, "password": initial_password}),
                content_type="application/json",
            )
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.json()["success"])
            dashboard = self.client.get("/admin/dashboard.html")
            self.assertEqual(dashboard.status_code, 200)

            user.set_password("Changed-after-bootstrap-934!")
            user.save()
            call_command("bootstrap_admin")

        user.refresh_from_db()
        self.assertTrue(user.check_password("Changed-after-bootstrap-934!"))


class EmailRateLimitTests(TestCase):
    def test_send_email_blocks_recipient_at_five_recent_emails(self):
        recipient = "client@finprop.test"
        with patch("portal.views.db.count_recent_emails", return_value=5) as count_recent, patch(
            "portal.views._legacy_server"
        ) as legacy_server:
            response = Client().post(
                "/api/send-email",
                data=json.dumps({"to": recipient}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()["error_code"], "EMAIL_RATE_LIMITED")
        count_recent.assert_called_once_with(recipient, minutes=10)
        legacy_server.assert_not_called()


class AdminUploadValidationTests(TestCase):
    def setUp(self):
        admin = get_user_model().objects.create_superuser(
            email="upload-admin@finprop.test",
            password="Secure-test-password-2026",
        )
        self.client = Client()
        self.client.force_login(admin)

    def image_data(self, image_format):
        image_buffer = io.BytesIO()
        Image.new("RGB", (1, 1)).save(image_buffer, format=image_format)
        return image_buffer.getvalue()

    def upload(self, filename, content):
        return self.client.post(
            "/api/admin/upload",
            data=json.dumps({
                "filename": filename,
                "data": base64.b64encode(content).decode("ascii"),
            }),
            content_type="application/json",
        )

    def test_valid_image_is_uploaded(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with override_settings(BASE_DIR=Path(temp_dir)):
                response = self.upload("valid.jpg", self.image_data("JPEG"))
                self.assertEqual(response.status_code, 200)
                self.assertTrue((Path(temp_dir) / response.json()["path"]).is_file())

    def test_rejects_image_with_mismatched_extension(self):
        response = self.upload("mismatch.jpg", self.image_data("PNG"))

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json()["message"],
            "File content does not match its extension.",
        )

    def test_rejects_corrupt_images_and_invalid_file_signatures(self):
        invalid_files = [
            ("corrupt.jpg", b"not an image", "Invalid or corrupted image file."),
            ("invalid.pdf", b"not a pdf", "Invalid PDF file."),
            ("invalid.mp4", b"not a video", "Invalid video file."),
            ("invalid.webm", b"not a video", "Invalid WebM video file."),
        ]
        for filename, content, message in invalid_files:
            with self.subTest(filename=filename):
                response = self.upload(filename, content)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["message"], message)


class StaffPortalTests(TestCase):
    def create_staff(self, role, email=None):
        return get_user_model().objects.create_user(
            email=email or f"{role}@finprop.test",
            password="Secure-test-password-2026",
            role=role,
            name=role.replace("_", " ").title(),
        )

    def test_staff_login_requires_csrf_and_creates_session(self):
        self.create_staff("finance", email="Finance@finprop.test")
        client = Client(enforce_csrf_checks=True)
        client.get("/admin-portal/", follow=True)

        rejected = client.post(
            "/api/admin/login",
            data='{"email":"finance@finprop.test","password":"Secure-test-password-2026"}',
            content_type="application/json",
        )
        self.assertEqual(rejected.status_code, 403)

        csrf_token = client.cookies["csrftoken"].value
        response = client.post(
            "/api/admin/login",
            data='{"email":"finance@finprop.test","password":"Secure-test-password-2026"}',
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        self.assertTrue("_auth_user_id" in client.session)

    def test_department_enquiry_lists_are_scoped_and_cross_department_filters_are_denied(self):
        user = self.create_staff("finance")
        client = Client()
        client.force_login(user)
        finance_rows = [{"id": "finance-1", "page": "finance"}]
        with patch("portal.views.db.get_submissions", return_value=finance_rows) as get_rows:
            response = client.get("/api/submissions")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["submissions"], finance_rows)
            get_rows.assert_called_once_with("finance")

            denied = client.get("/api/submissions?page=real-estate")
            self.assertEqual(denied.status_code, 403)

    def test_department_cannot_update_another_departments_enquiry(self):
        user = self.create_staff("finance")
        client = Client()
        client.force_login(user)
        with patch(
            "portal.views.db.get_submission",
            return_value={"id": "re-1", "page": "real-estate"},
        ), patch("portal.views.db.update_submission") as update:
            response = client.post(
                "/api/submissions/update",
                data='{"id":"re-1","status":"Completed"}',
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 403)
        update.assert_not_called()

    def test_department_can_update_its_own_enquiry(self):
        user = self.create_staff("finance")
        client = Client()
        client.force_login(user)
        with patch(
            "portal.views.db.get_submission",
            return_value={"id": "finance-1", "page": "finance"},
        ), patch("portal.views.db.update_submission", return_value=True) as update:
            response = client.post(
                "/api/submissions/update",
                data='{"id":"finance-1","status":"In Review"}',
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 200)
        update.assert_called_once()

    def test_departments_cannot_read_or_publish_another_departments_content(self):
        user = self.create_staff("finance")
        client = Client()
        client.force_login(user)
        with patch("portal.views.db.get_admin_items", return_value=[]):
            denied_read = client.get("/api/admin/items?page=real-estate")
            denied_write = client.post(
                "/api/admin/items",
                data='{"page":"real-estate","title":"Restricted"}',
                content_type="application/json",
            )
        self.assertEqual(denied_read.status_code, 403)
        self.assertEqual(denied_write.status_code, 403)

    def test_support_can_read_enquiries_but_cannot_publish(self):
        user = self.create_staff("support")
        client = Client()
        client.force_login(user)
        with patch(
            "portal.views.db.get_submissions",
            return_value=[{"id": "finance-1"}, {"id": "re-1"}],
        ):
            enquiries = client.get("/api/submissions")
        denied_write = client.post(
            "/api/admin/items",
            data='{"page":"finance","title":"Restricted"}',
            content_type="application/json",
        )
        self.assertEqual(enquiries.status_code, 200)
        self.assertEqual(enquiries.json()["total"], 2)
        self.assertEqual(denied_write.status_code, 403)

    def test_super_admin_can_view_any_department(self):
        admin = get_user_model().objects.create_superuser(
            email="admin@finprop.test",
            password="Secure-test-password-2026",
        )
        client = Client()
        client.force_login(admin)
        rows = [{"id": "re-1", "page": "real-estate"}]
        with patch("portal.views.db.get_submissions", return_value=rows) as get_rows:
            response = client.get("/api/submissions?page=real-estate")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["submissions"], rows)
        get_rows.assert_called_once_with("real-estate")

    def test_department_client_profile_only_contains_its_own_enquiries(self):
        user = self.create_staff("finance")
        client = Client()
        client.force_login(user)
        profile = {
            "public_id": "FP-CLIENT",
            "email": "client@example.test",
            "phone": "9999999999",
            "submissions": [
                {"id": "finance-1", "page": "finance"},
                {"id": "re-1", "page": "real-estate"},
            ],
            "form_count": 2,
        }
        with patch("portal.views.db.get_client_profile", return_value=profile), patch(
            "portal.views.db.get_submissions",
            return_value=[{"id": "finance-1", "page": "finance", "user_public_id": "FP-CLIENT"}],
        ):
            response = client.get("/api/admin/clients?id=FP-CLIENT")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["id"] for row in response.json()["client"]["submissions"]],
            ["finance-1"],
        )
        self.assertEqual(response.json()["client"]["form_count"], 1)

    def test_public_enquiry_submission_does_not_require_admin_login(self):
        client = Client(enforce_csrf_checks=True)
        submission = {"id": "new-1", "page": "finance"}
        with patch("portal.views.db.add_submission", return_value=submission) as add:
            response = client.post(
                "/api/submissions",
                data='{"page":"finance"}',
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["submission"], submission)
        add.assert_called_once()

    def test_public_items_api_never_returns_unpublished_content(self):
        client = Client()
        items = [
            {"id": "visible", "page": "finance", "visible": True},
            {"id": "draft", "page": "finance", "visible": False},
        ]
        with patch("portal.views.db.get_admin_items", return_value=items):
            response = client.get("/api/admin/items?page=finance")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.json()["items"]], ["visible"])

    def test_dashboard_requires_an_authenticated_staff_session(self):
        anonymous = Client().get("/admin/dashboard.html")
        self.assertEqual(anonymous.status_code, 302)
        self.assertEqual(anonymous["Location"], "/admin-portal/")

        user = self.create_staff("support")
        client = Client()
        client.force_login(user)
        response = client.get("/admin/dashboard.html")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '"role": "support"')

    def test_authenticated_staff_admin_portal_entry_redirects_to_dashboard(self):
        user = self.create_staff("support")
        client = Client()
        client.force_login(user)

        response = client.get("/admin-portal/")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/admin/dashboard.html?stay=1")

    def test_only_super_admin_can_create_and_deactivate_staff_accounts(self):
        admin = get_user_model().objects.create_superuser(
            email="admin@finprop.test",
            password="Secure-test-password-2026",
        )
        client = Client()
        client.force_login(admin)
        payload = {
            "email": "new.finance@finprop.test",
            "name": "New Finance",
            "role": "finance",
            "password": "N0tCommon-Strong!Password-2026",
        }
        created = client.post(
            "/api/admin/staff",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(created.status_code, 200)
        employee_id = created.json()["staff"]["id"]

        deactivated = client.post(
            "/api/admin/staff",
            data='{"id":%d,"is_active":false}' % employee_id,
            content_type="application/json",
        )
        self.assertEqual(deactivated.status_code, 200)
        employee = get_user_model().objects.get(pk=employee_id)
        self.assertFalse(employee.is_active)

        department_client = Client()
        department_client.force_login(self.create_staff("finance"))
        denied = department_client.post(
            "/api/admin/staff",
            data='{"email":"another@finprop.test","role":"support","password":"N0tCommon-Strong!Password-2026"}',
            content_type="application/json",
        )
        self.assertEqual(denied.status_code, 403)

    def test_staff_list_is_scoped_to_active_department_employees(self):
        self.create_staff("finance", email="active.finance@finprop.test")
        inactive = self.create_staff("finance", email="inactive.finance@finprop.test")
        inactive.is_active = False
        inactive.save()
        self.create_staff("support", email="support@finprop.test")
        client = Client()
        client.force_login(self.create_staff("finance", email="manager@finprop.test"))

        response = client.get("/api/admin/staff")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [staff["email"] for staff in response.json()["staff"]],
            ["active.finance@finprop.test", "manager@finprop.test"],
        )

    def test_super_admin_can_assign_multiple_departments_and_remove_all_access(self):
        admin = get_user_model().objects.create_superuser(
            email="admin@finprop.test",
            password="Secure-test-password-2026",
        )
        client = Client()
        client.force_login(admin)
        created = client.post(
            "/api/admin/staff",
            data=json.dumps({
                "email": "multi.department@finprop.test",
                "name": "Multi Department",
                "role": "finance",
                "departments": ["finance", "architecture"],
                "password": "N0tCommon-Strong!Password-2026",
            }),
            content_type="application/json",
        )

        self.assertEqual(created.status_code, 200)
        self.assertEqual(created.json()["staff"]["departments"], ["finance", "architecture"])
        employee = get_user_model().objects.get(email="multi.department@finprop.test")
        self.assertEqual(employee.role, "finance")
        self.assertEqual(employee.departments, ["finance", "architecture"])

        cleared = client.post(
            "/api/admin/staff",
            data=json.dumps({
                "id": employee.pk,
                "role": "unassigned",
                "departments": [],
            }),
            content_type="application/json",
        )
        self.assertEqual(cleared.status_code, 200)
        employee.refresh_from_db()
        self.assertEqual(employee.role, "unassigned")
        self.assertEqual(employee.departments, [])

        employee_client = Client()
        employee_client.force_login(employee)
        denied = employee_client.get("/api/submissions")
        self.assertEqual(denied.status_code, 403)

    def test_multi_department_employee_sees_only_assigned_enquiries_and_content(self):
        employee = self.create_staff("finance")
        employee.departments = ["finance", "architecture"]
        employee.save(update_fields=["departments"])
        client = Client()
        client.force_login(employee)
        submissions = {
            "finance": [{"id": "finance-1", "page": "finance"}],
            "architecture": [{"id": "architecture-1", "page": "architecture"}],
            "real-estate": [{"id": "real-estate-1", "page": "real-estate"}],
        }
        items = [
            {"id": "finance-item", "page": "finance", "visible": True},
            {"id": "architecture-item", "page": "architecture", "visible": True},
            {"id": "real-estate-item", "page": "real-estate", "visible": True},
        ]
        with patch(
            "portal.views.db.get_submissions",
            side_effect=lambda page: submissions.get(page, []),
        ), patch("portal.views.db.get_admin_items", return_value=items):
            enquiry_response = client.get("/api/submissions")
            denied_enquiries = client.get("/api/submissions?page=real-estate")
            item_response = client.get("/api/admin/items")
            denied_items = client.get("/api/admin/items?page=real-estate")

        self.assertEqual(enquiry_response.status_code, 200)
        self.assertEqual(
            {item["id"] for item in enquiry_response.json()["submissions"]},
            {"finance-1", "architecture-1"},
        )
        self.assertEqual(denied_enquiries.status_code, 403)
        self.assertEqual(item_response.status_code, 200)
        self.assertEqual(
            {item["id"] for item in item_response.json()["items"]},
            {"finance-item", "architecture-item"},
        )
        self.assertEqual(denied_items.status_code, 403)

    def test_multi_department_client_directory_is_limited_to_assigned_enquiries(self):
        employee = self.create_staff("finance")
        employee.departments = ["finance", "architecture"]
        employee.save(update_fields=["departments"])
        client = Client()
        client.force_login(employee)
        profiles = [
            {"public_id": "FP-ASSIGNED", "email": "assigned@example.test", "phone": ""},
            {"public_id": "FP-OTHER", "email": "other@example.test", "phone": ""},
        ]
        with patch("portal.views.db.list_users", return_value=profiles), patch(
            "portal.views.db.get_submissions",
            side_effect=lambda page: (
                [{"id": "finance-1", "page": "finance", "user_public_id": "FP-ASSIGNED"}]
                if page == "finance" else []
            ),
        ):
            response = client.get("/api/admin/clients")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [entry["public_id"] for entry in response.json()["clients"]],
            ["FP-ASSIGNED"],
        )

    def test_enquiry_assignment_accepts_matching_staff_and_rejects_other_departments(self):
        client = Client()
        client.force_login(self.create_staff("finance"))
        matching = self.create_staff("finance", email="team.finance@finprop.test")
        submission = {"id": "finance-1", "page": "finance", "assigned_to": ""}
        with patch("portal.views.db.get_submission", return_value=submission), patch(
            "portal.views.db.update_submission", return_value=True
        ) as update:
            response = client.post(
                "/api/submissions/update",
                data='{"id":"finance-1","assigned_to":"team.finance@finprop.test"}',
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(update.call_args.args[1]["assigned_to"], matching.email)

        other_department = self.create_staff("real_estate", email="real.estate@finprop.test")
        with patch("portal.views.db.get_submission", return_value=submission), patch(
            "portal.views.db.update_submission"
        ) as update:
            rejected = client.post(
                "/api/submissions/update",
                data='{"id":"finance-1","assigned_to":"%s"}' % other_department.email,
                content_type="application/json",
            )
        self.assertEqual(rejected.status_code, 400)
        update.assert_not_called()

    def test_reports_aggregate_statuses_pages_and_monthly_totals(self):
        client = Client()
        client.force_login(self.create_staff("support"))
        records = [
            {"page": "finance", "status": "Completed", "created_at": "2025-03-05 10:00:00"},
            {"page": "real-estate", "status": "New", "created_at": "2025-03-20 10:00:00"},
        ]
        with patch("portal.views._submissions_for_role", return_value=records):
            response = client.get("/api/admin/reports")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total"], 2)
        self.assertEqual(response.json()["completed"], 1)
        self.assertEqual(response.json()["conversion_rate"], 50.0)
        self.assertEqual(response.json()["pages"], {"finance": 1, "real-estate": 1})
        self.assertEqual(response.json()["monthly"], [
            {"month": "2025-03", "enquiries": 2, "completed": 1},
        ])
