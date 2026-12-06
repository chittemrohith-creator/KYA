from app.models import CitizenPost, User
from app import services


def test_login_otp_cannot_reset_attempt_limit(citizen_client):
    response = citizen_client.post("/api/login/citizen/verify", json={"otp": "999999"})
    assert response.status_code == 400
    # Ensure three wrong guesses even if the generated demo OTP happens to be 999999.
    for _ in range(2):
        response = citizen_client.post("/api/login/citizen/verify", json={"otp": "000001"})
    assert response.status_code == 400
    denied = citizen_client.post("/api/login/citizen", json={"phone": "+919888888888"})
    assert denied.status_code == 429
    assert "demo_otp" not in denied.get_json()


def test_pending_signup_can_request_replacement_otp(client, app):
    phone = "+919777777777"
    first = client.post("/api/signup/citizen/start", json={"phone": phone})
    assert first.status_code == 200
    retry = client.post("/api/signup/citizen/start", json={"phone": phone})
    assert retry.status_code == 200
    assert retry.get_json()["demo_otp"]
    with app.app_context():
        pending = User.query.filter_by(phone_hash=services.hash_phone(phone, services.current_app_secret())).one()
        assert pending.phone_verified is False
        assert pending.status == "pending_verification"
        assert pending.otp_hash is not None


def test_duplicate_report_requires_review_then_allows_link(citizen_client, app):
    with app.app_context():
        existing = CitizenPost.query.filter_by(category="drainage", status="published").first()
        assert existing is not None
        existing_id = existing.id
        before = CitizenPost.query.count()
    form = {"body": "Another drainage problem by MG Road", "category": "drainage",
            "address": "MG Road Metro Exit", "latitude": "12.9758", "longitude": "77.6050"}
    review = citizen_client.post("/dashboard/reports", data=form)
    assert review.status_code == 200
    assert b"Possible duplicate reports" in review.data
    with app.app_context():
        assert CitizenPost.query.count() == before
    form.update({"confirm_duplicate": "1", "link_duplicate": str(existing_id)})
    submitted = citizen_client.post("/dashboard/reports", data=form)
    assert submitted.status_code == 302
    with app.app_context():
        created = CitizenPost.query.filter_by(body=form["body"]).one()
        assert created.duplicate_suggested_post_id == existing_id
