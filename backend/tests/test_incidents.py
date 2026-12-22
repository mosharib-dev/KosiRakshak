import io

from PIL import Image

from app.core.constants import INCIDENT_CATEGORIES


def jpeg_with_gps_bytes() -> bytes:
    """A real JPEG carrying a Make tag (stand-in for phone EXIF that may include GPS)."""
    img = Image.new("RGB", (64, 48), (20, 120, 200))
    exif = Image.Exif()
    exif[0x010F] = "PhoneMakeXYZ"  # Make
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


def png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), (200, 40, 40)).save(buf, format="PNG")
    return buf.getvalue()


def photo(content: bytes, name="x.png", mime="image/png"):
    return ("photos", (name, content, mime))


def verify(client, headers, incident_id, **body):
    return client.post(f"/api/incidents/{incident_id}/verify", json=body, headers=headers)


# ---------- submission ----------
def test_anonymous_report_is_pending_with_reference_and_ai_suggestion(report):
    r = report()
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "pending" and body["reference"].startswith("INC-")
    assert body["ai_suggestion"]["category"] in INCIDENT_CATEGORIES
    assert "contact" not in r.text


def test_bad_category_coordinates_and_future_date_are_rejected(report):
    assert report(category="earthquake").status_code == 422
    assert report(latitude="10.0", longitude="50.0").status_code == 422  # not in Bihar
    assert report(latitude="26.1", longitude=None).status_code == 422  # only one coordinate
    assert report(incident_date="2999-01-01").status_code == 422
    assert report(description="short").status_code == 422


def test_block_must_exist(report):
    import uuid
    assert report(block_id=str(uuid.uuid4())).status_code == 422


def test_spoofed_image_is_rejected(report):
    r = report(files=[photo(b"<html>not an image</html>", "evil.png", "image/png")])
    assert r.status_code == 422


def test_too_many_photos_rejected(report):
    files = [photo(png_bytes(), f"p{i}.png") for i in range(4)]
    assert report(files=files).status_code == 422


def test_photo_metadata_is_stripped_and_photo_is_private(client, report, make_user):
    original = jpeg_with_gps_bytes()
    assert b"PhoneMakeXYZ" in original  # the test image really carries metadata
    created = report(files=[photo(original, "IMG_0001.jpg", "image/jpeg")]).json()
    coord = make_user("coordinator")
    detail = client.get(f"/api/incidents/{created['id']}", headers=coord["headers"]).json()
    assert len(detail["photos"]) == 1
    url = detail["photos"][0]["url"]

    served = client.get(url, headers=coord["headers"])
    assert served.status_code == 200 and served.headers["content-type"] == "image/jpeg"
    assert b"PhoneMakeXYZ" not in served.content
    assert len(Image.open(io.BytesIO(served.content)).getexif()) == 0
    assert "IMG_0001" not in served.headers.get("content-disposition", "")

    # Photos are never public, and an anonymous caller gets 401 rather than the file.
    assert client.get(url).status_code == 401
    other = make_user("public", "someone@t.org")
    assert client.get(url, headers=other["headers"]).status_code == 404


def test_reporter_can_see_own_pending_report_but_other_public_users_cannot(client, report, make_user):
    reporter = make_user("volunteer", "vol1@t.org")
    created = report(headers=reporter["headers"]).json()
    assert client.get(f"/api/incidents/{created['id']}", headers=reporter["headers"]).status_code == 200
    stranger = make_user("public", "stranger@t.org")
    assert client.get(f"/api/incidents/{created['id']}", headers=stranger["headers"]).status_code == 404


# ---------- visibility ----------
def test_pending_reports_are_hidden_from_public_until_verified(client, report, make_user):
    created = report().json()
    assert client.get("/api/incidents").json()["total"] == 0
    assert client.get(f"/api/incidents/{created['id']}").status_code == 404
    admin = make_user("admin")
    assert verify(client, admin["headers"], created["id"], decision="verified", severity="medium").status_code == 200
    public = client.get("/api/incidents").json()
    assert public["total"] == 1 and public["scope"] == "verified_public"


def test_contact_details_never_reach_public_callers(client, report, make_user):
    created = report(contact_info="9876543210").json()
    admin = make_user("admin")
    verify(client, admin["headers"], created["id"], decision="verified", severity="low")
    assert "9876543210" not in client.get("/api/incidents").text
    assert "9876543210" not in client.get(f"/api/incidents/{created['id']}").text
    assert "9876543210" not in client.get("/api/dashboard/recent-incidents").text
    # Staff can see it for follow-up.
    assert client.get(f"/api/incidents/{created['id']}", headers=admin["headers"]).json()["contact_info"] == "9876543210"


def test_track_by_reference_shows_status_without_private_fields(client, report):
    created = report(contact_info="9876543210").json()
    r = client.get(f"/api/incidents/track/{created['reference'].lower()}")
    assert r.status_code == 200 and r.json()["status"] == "pending"
    assert "9876543210" not in r.text and "description" not in r.json()
    assert client.get("/api/incidents/track/INC-NOTREAL").status_code == 404


def test_volunteer_cannot_verify_or_list_other_pending_reports(client, report, make_user):
    created = report().json()
    vol = make_user("volunteer")
    assert verify(client, vol["headers"], created["id"], decision="verified", severity="low").status_code == 403
    assert client.get("/api/incidents", headers=vol["headers"]).json()["total"] == 0


def test_public_cannot_verify(client, report):
    created = report().json()
    assert verify(client, {}, created["id"], decision="verified", severity="low").status_code == 401


# ---------- verification workflow ----------
def test_verify_requires_severity_and_reasons(client, report, make_user):
    created = report().json()
    admin = make_user("admin")
    assert verify(client, admin["headers"], created["id"], decision="verified").status_code == 422
    assert verify(client, admin["headers"], created["id"], decision="rejected").status_code == 422
    assert verify(client, admin["headers"], created["id"], decision="needs_info").status_code == 422


def test_invalid_status_transition_is_refused(client, report, make_user):
    created = report().json()
    admin = make_user("admin")
    r = client.patch(f"/api/incidents/{created['id']}/status", json={"status": "resolved", "notes": "done"},
                     headers=admin["headers"])
    assert r.status_code == 409  # pending cannot jump straight to resolved


def test_rejection_needs_a_reason_and_is_not_public(client, report, make_user):
    created = report().json()
    admin = make_user("admin")
    assert client.patch(f"/api/incidents/{created['id']}/status", json={"status": "rejected"},
                        headers=admin["headers"]).status_code == 422
    assert verify(client, admin["headers"], created["id"], decision="rejected", notes="Duplicate of another report"
                  ).status_code == 200
    assert client.get("/api/incidents").json()["total"] == 0


def test_needs_info_moves_to_under_review_then_can_be_verified(client, report, make_user):
    created = report().json()
    coord = make_user("coordinator")
    r = verify(client, coord["headers"], created["id"], decision="needs_info", notes="Which village is this?")
    assert r.json()["status"] == "under_review"
    r2 = verify(client, coord["headers"], created["id"], decision="verified", severity="high")
    assert r2.status_code == 200 and r2.json()["status"] == "verified" and r2.json()["severity"] == "high"


def test_internal_notes_are_staff_only(client, report, make_user):
    created = report().json()
    admin = make_user("admin")
    verify(client, admin["headers"], created["id"], decision="verified", severity="low")
    client.post(f"/api/incidents/{created['id']}/notes", json={"text": "Internal: check with block office"},
                headers=admin["headers"])
    public = client.get(f"/api/incidents/{created['id']}").json()
    assert "activity" not in public and "Internal" not in client.get(f"/api/incidents/{created['id']}").text
    staff = client.get(f"/api/incidents/{created['id']}", headers=admin["headers"]).json()
    assert any(a["decision"] == "note" for a in staff["activity"])


def test_resolution_needs_notes_and_fulfils_linked_relief(client, report, make_user):
    created = report(category="rescue_assistance_request").json()
    admin = make_user("admin")
    verify(client, admin["headers"], created["id"], decision="verified", severity="high")
    assert client.patch(f"/api/incidents/{created['id']}/status", json={"status": "resolved"},
                        headers=admin["headers"]).status_code == 422
    ok = client.patch(f"/api/incidents/{created['id']}/status",
                      json={"status": "resolved", "notes": "Family evacuated by boat"}, headers=admin["headers"])
    assert ok.status_code == 200 and ok.json()["status"] == "resolved"
    queue = client.get("/api/relief/priorities", headers=admin["headers"]).json()["queue"]
    assert queue == []  # linked request was fulfilled and left the open queue


def test_end_to_end_report_review_verify_dashboard(client, report, make_user):
    """Submit -> pending -> admin reviews -> admin verifies -> dashboard counts update."""
    before = client.get("/api/dashboard/summary").json()["metrics"]
    created = report(category="health_emergency", description="Elderly patient needs transport to the health centre.").json()
    assert created["status"] == "pending"

    admin = make_user("admin")
    pending = client.get("/api/incidents?status=pending", headers=admin["headers"]).json()
    assert pending["total"] == 1 and pending["items"][0]["reference"] == created["reference"]
    review = client.get(f"/api/incidents/{created['id']}", headers=admin["headers"]).json()
    assert review["ai_suggestion"]["category"] in INCIDENT_CATEGORIES
    assert review["contact_info"] is None

    assert verify(client, admin["headers"], created["id"], decision="verified", severity="high").status_code == 200

    after = client.get("/api/dashboard/summary").json()["metrics"]
    assert after["reported_incidents"] == before["reported_incidents"] + 1
    assert after["verified_incidents"] == before["verified_incidents"] + 1
    assert after["open_relief_requests"] == before["open_relief_requests"] + 1
    assert client.get("/api/incidents").json()["total"] == 1


def test_options_endpoint_lists_blocks_and_categories(client, block):
    r = client.get("/api/incidents/options")
    assert r.status_code == 200
    assert [b["name"] for b in r.json()["blocks"]] == ["Raghopur"]
    assert {c["value"] for c in r.json()["categories"]} == set(INCIDENT_CATEGORIES)
