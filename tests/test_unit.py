from unittest.mock import MagicMock
import pytest
from werkzeug.security import generate_password_hash
from app.patterns import EventManager, NotificationFactory, NotificationObserver, PaymentAdapter
from app.services import AuthService, EventService, RegistrationService


# --- Module 1: Auth ---
def test_auth_rejects_invalid_role():
    with pytest.raises(ValueError):
        AuthService(MagicMock()).register_user("u1", "pw", "admin")


def test_auth_login_success_and_fail():
    db = MagicMock()
    db.execute.return_value.fetchone.return_value = {
        "id": 1, "username": "anonnoy", "password": generate_password_hash("1234"), "role": "student"
    }
    svc = AuthService(db)
    assert svc.authenticate("anonnoy", "1234")["role"] == "student"
    assert svc.authenticate("anonnoy", "wrong") is None


# --- Module 2: Event Management ---
def test_event_cancel_notifies_observers():
    db, mgr = MagicMock(), MagicMock()
    db.execute.return_value.fetchone.return_value = {"title": "Flask Workshop"}
    db.execute.return_value.fetchall.return_value = [{"username": "s1"}, {"username": "s2"}]
    EventService(db, mgr).cancel_event(1)
    mgr.notify.assert_called_once_with("Flask Workshop", "Event has been canceled.", ["s1", "s2"])


# --- Module 3: Registration & Capacity ---
def test_duplicate_registration_blocked():
    db = MagicMock()
    db.execute.return_value.fetchone.side_effect = [
        {"id": 1, "title": "Tech Talk", "seat_limit": 2, "fee": 0, "status": "ACTIVE"},
        {"id": 99},
    ]
    with pytest.raises(ValueError, match="Already registered"):
        RegistrationService(db, MagicMock(), MagicMock()).register_student(1, 10, "s1")


def test_capacity_limit_enforced():
    db = MagicMock()
    db.execute.return_value.fetchone.side_effect = [
        {"id": 1, "title": "Tech Talk", "seat_limit": 1, "fee": 0, "status": "ACTIVE"},
        None,
        {"cnt": 1},
    ]
    with pytest.raises(ValueError, match="Event is full"):
        RegistrationService(db, MagicMock(), MagicMock()).register_student(1, 10, "s1")


def test_paid_registration_failure_and_success():
    db, pay, mgr = MagicMock(), MagicMock(), MagicMock()
    event_row = {"id": 1, "title": "Paid Lab", "seat_limit": 5, "fee": 200, "status": "ACTIVE"}

    db.execute.return_value.fetchone.side_effect = [event_row, None, {"cnt": 0}]
    pay.pay.return_value = {"success": False, "tx_id": None}
    with pytest.raises(RuntimeError, match="Payment failed"):
        RegistrationService(db, pay, mgr).register_student(1, 10, "s1")

    db.execute.return_value.fetchone.side_effect = [event_row, None, {"cnt": 0}]
    pay.pay.return_value = {"success": True, "tx_id": "TX-101"}
    status = RegistrationService(db, pay, mgr).register_student(1, 10, "s1")
    assert status == "PAID (TX-101)"
    mgr.notify.assert_called_once()


def test_cancel_registration_success_and_missing():
    db, mgr = MagicMock(), MagicMock()
    db.execute.return_value.fetchone.return_value = {"title": "Tech Talk", "status": "ACTIVE"}

    db.execute.return_value.rowcount = 1
    RegistrationService(db, MagicMock(), mgr).cancel_registration(1, 10, "s1")
    mgr.notify.assert_called_once_with("Tech Talk", "Registration canceled by student.", ["s1"])

    db.execute.return_value.rowcount = 0
    with pytest.raises(ValueError, match="not registered"):
        RegistrationService(db, MagicMock(), mgr).cancel_registration(1, 10, "s1")


# --- Module 4: Payment Adapter ---
def test_payment_adapter_wraps_external_gateway():
    gw = MagicMock()
    gw.submit_tx.return_value = (True, "TX-RUET-1-500")
    res = PaymentAdapter(gw).pay(1, 500)
    assert res == {"success": True, "tx_id": "TX-RUET-1-500"}
    gw.submit_tx.assert_called_once_with("RUET-1", 500)


# --- Module 5: Notification Factory & Observer ---
def test_factory_and_observer_delivery():
    mgr = EventManager()
    obs = NotificationObserver("sms")
    mgr.attach(obs)
    mgr.notify("Hackathon", "Venue moved to Room 302", ["anonnoy"])
    assert obs.sent_logs == ["[SMS] To anonnoy: Hackathon - Venue moved to Room 302"]

    obs.set_channel("email")
    assert obs.channel == "email"

    with pytest.raises(ValueError):
        obs.set_channel("fax")
    with pytest.raises(ValueError):
        NotificationFactory.create("fax")