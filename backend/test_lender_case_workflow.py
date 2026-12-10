from datetime import datetime
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from core.session_store import create_session
from database.db import engine, get_db
from database.models import Application, User
from main import app


@pytest.fixture(autouse=True)
def _lender_sessions_are_allow_listed(monkeypatch):
    # These tests create lender sessions directly. Allow-listing itself is tested in test_otp_providers.py.
    monkeypatch.setattr("auth.staff.may_sign_in_as_lender", lambda *args, **kwargs: True)



@pytest.fixture
def postgres_demo():
    connection = engine.connect()
    outer = connection.begin()
    db = Session(bind=connection, join_transaction_mode="create_savepoint")
    phone = f"+1999{uuid.uuid4().int % 10**10:010d}"
    user = User(phone=phone, created_at=datetime.utcnow())
    db.add(user)
    db.flush()
    application = Application(user_id=user.user_id,
        application_date=datetime(2026, 10, 1), application_status="IN_PROGRESS")
    db.add(application)
    db.flush()
    db.commit()
    borrower = create_session(phone, user_id=user.user_id,
        application_id=application.application_id, role="borrower")
    lender = create_session("+919000000001", user_id=None,
        application_id=None, role="lender")
    other_lender = create_session("+919000000002", user_id=None,
        application_id=None, role="lender")

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        yield {"client": TestClient(app), "db": db, "user": user,
            "application": application, "borrower": borrower, "lender": lender,
            "other_lender": other_lender}
    finally:
        app.dependency_overrides.pop(get_db, None)
        db.close()
        outer.rollback()
        connection.close()


def test_lender_case_actions_are_persisted_and_return_in_case_history(postgres_demo):
    state = postgres_demo
    application_id = state["application"].application_id
    headers = {"session-id": state["lender"].session_id}
    client = state["client"]

    listed = client.get("/lender/applications", headers=headers)
    assert listed.status_code == 200, listed.text
    row = next(item for item in listed.json()["applications"]
               if item["application_id"] == application_id)
    assert row["review"]["review_status"] == "NEW"

    assigned = client.post(f"/lender/applications/{application_id}/case-updates",
        headers=headers, json={"action":"assign_to_me"})
    assert assigned.status_code == 200, assigned.text
    # PRISM-Deployment: lender identities are masked in responses; ownership is exposed as a flag.
    assert assigned.json()["review"]["assigned_to"] == "+91******0001"
    assert assigned.json()["review"]["assigned_to_me"] is True
    assert assigned.json()["review"]["review_status"] == "IN_REVIEW"

    noted = client.post(f"/lender/applications/{application_id}/case-updates",
        headers=headers, json={"action":"add_note", "note":"Verified uploaded evidence list."})
    assert noted.status_code == 200, noted.text

    requested = client.post(f"/lender/applications/{application_id}/case-updates",
        headers=headers, json={"action":"request_information",
            "requested_information":["Complete statement page 2"]})
    assert requested.status_code == 200, requested.text
    assert requested.json()["review"]["review_status"] == "AWAITING_DOCUMENTS"

    detail = client.get(f"/lender/applications/{application_id}", headers=headers)
    assert detail.status_code == 200, detail.text
    result = detail.json()
    assert result["review"]["requested_information"] == ["Complete statement page 2"]
    assert any(event["action"] == "lender_application_viewed" for event in result["review_history"])
    assert any(event["note"] == "Verified uploaded evidence list." for event in result["review_history"])


def test_lender_case_update_requires_lender_role(postgres_demo):
    state = postgres_demo
    response = state["client"].post(
        f"/lender/applications/{state['application'].application_id}/case-updates",
        headers={"session-id": state["borrower"].session_id},
        json={"action":"assign_to_me"})
    assert response.status_code == 403


def test_assigned_case_is_hidden_and_forbidden_for_another_lender(postgres_demo):
    state = postgres_demo
    application_id = state["application"].application_id
    client = state["client"]
    mine = {"session-id": state["lender"].session_id}
    other = {"session-id": state["other_lender"].session_id}
    before = client.get("/lender/applications", headers=other).json()["applications"]
    assert any(item["application_id"] == application_id for item in before)  # unassigned: visible to all lenders
    assert client.post(f"/lender/applications/{application_id}/case-updates", headers=mine,
                       json={"action": "assign_to_me"}).status_code == 200
    after = client.get("/lender/applications", headers=other).json()["applications"]
    assert not any(item["application_id"] == application_id for item in after)
    assert client.get(f"/lender/applications/{application_id}", headers=other).status_code == 403
    assert client.post(f"/lender/applications/{application_id}/case-updates", headers=other,
                       json={"action": "add_note", "note": "x"}).status_code == 403
    events = client.get("/lender/audit-events", headers=other).json()["events"]
    assert not any(event["application_id"] == application_id for event in events)


def test_borrower_phone_is_masked_for_lenders(postgres_demo):
    state = postgres_demo
    rows = state["client"].get("/lender/applications", headers={"session-id": state["lender"].session_id}).json()
    row = next(item for item in rows["applications"] if item["application_id"] == state["application"].application_id)
    assert row["borrower_phone"] != state["user"].phone
    assert row["borrower_phone"].endswith(state["user"].phone[-4:]) and "*" in row["borrower_phone"]
