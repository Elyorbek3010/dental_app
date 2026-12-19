from decimal import Decimal
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.security import create_access_token
from app.main import app
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.queue_ticket import QueueTicket, TicketStatus
from app.models.specialization import Specialization
from app.models.user import User, UserRole
from app.models.visit import Visit
from tests.test_db import TestSessionLocal, clean_test_database


class QueueVisitIntegrationTest(unittest.TestCase):
    def setUp(self) -> None:
        clean_test_database()
        self.client = TestClient(app)

        with TestSessionLocal() as db:
            self.clinic1 = Clinic(
                name="Clinic One",
                timezone="Asia/Tashkent",
                smart_call_timeout_seconds=120,
            )
            self.clinic2 = Clinic(
                name="Clinic Two",
                timezone="Asia/Tashkent",
                smart_call_timeout_seconds=120,
            )
            db.add_all([self.clinic1, self.clinic2])
            db.flush()

            self.spec1 = Specialization(
                clinic_id=self.clinic1.id,
                name_uz="Ortodontiya",
                name_ru="Ортодонтия",
                name_en="Orthodontics",
            )
            db.add(self.spec1)
            db.flush()

            self.doc1 = Doctor(
                clinic_id=self.clinic1.id,
                specialization_id=self.spec1.id,
                full_name="Dr. Ortho One",
                room_number="101",
                is_active=True,
            )
            db.add(self.doc1)
            db.flush()

            self.rec1 = User(
                clinic_id=self.clinic1.id,
                full_name="Reception One",
                phone="+998905000001",
                hashed_password="x",
                role=UserRole.RECEPTIONIST,
                is_active=True,
            )
            self.p1 = User(
                clinic_id=None,
                full_name="Mobile Patient One",
                phone="+998905000011",
                hashed_password="x",
                role=UserRole.PATIENT,
                is_active=True,
            )
            self.p2 = User(
                clinic_id=None,
                full_name="Mobile Patient Two",
                phone="+998905000012",
                hashed_password="x",
                role=UserRole.PATIENT,
                is_active=True,
            )
            self.p_clinic2 = User(
                clinic_id=self.clinic2.id,
                full_name="Clinic Two Patient",
                phone="+998905000013",
                hashed_password="x",
                role=UserRole.PATIENT,
                is_active=True,
            )
            db.add_all([self.rec1, self.p1, self.p2, self.p_clinic2])
            db.commit()

            self.clinic1_id = self.clinic1.id
            self.doc1_id = self.doc1.id
            self.spec1_id = self.spec1.id
            self.p1_id = self.p1.id
            self.p2_id = self.p2.id
            self.p_clinic2_id = self.p_clinic2.id

            self.rec1_h = {"Authorization": f"Bearer {create_access_token(self.rec1.id)}"}
            self.p1_h = {"Authorization": f"Bearer {create_access_token(self.p1.id)}"}
            self.p2_h = {"Authorization": f"Bearer {create_access_token(self.p2.id)}"}

    def tearDown(self) -> None:
        clean_test_database()

    def _open_queue(self, automatic: bool = False) -> int:
        q = self.client.post(
            "/api/queues/open",
            json={"doctor_id": self.doc1_id},
            headers=self.rec1_h,
        )
        self.assertEqual(q.status_code, 201)
        qid = q.json()["id"]
        if automatic:
            self.assertEqual(
                self.client.patch(
                    f"/api/queues/{qid}/smart-call-mode",
                    json={"mode": "AUTOMATIC"},
                    headers=self.rec1_h,
                ).status_code,
                200,
            )
        return qid

    def test_complete_registered_patient_creates_single_visit_updates_card_and_is_idempotent(self) -> None:
        qid = self._open_queue(automatic=True)

        t1 = self.client.post(f"/api/queues/{qid}/join", headers=self.p1_h).json()
        t2 = self.client.post(f"/api/queues/{qid}/join", headers=self.p2_h).json()
        self.assertEqual(
            self.client.patch(
                f"/api/queues/{qid}/tickets/{t1['id']}/check-in", headers=self.rec1_h
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/queues/{qid}/tickets/{t2['id']}/check-in", headers=self.rec1_h
            ).status_code,
            200,
        )

        # Call & Serve Patient 1
        self.assertEqual(
            self.client.post(f"/api/queues/{qid}/call-next", headers=self.rec1_h).status_code,
            200,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/queues/{qid}/tickets/{t1['id']}/serve", headers=self.rec1_h
            ).status_code,
            200,
        )

        # Complete Patient 1 -> auto-creates 1 Visit AND auto-calls Patient 2 via Smart Call
        with patch("app.api.queues.schedule_completed_notification") as mock_completed, patch(
            "app.api.queues.schedule_called_notification"
        ) as mock_called:
            comp = self.client.patch(
                f"/api/queues/{qid}/tickets/{t1['id']}/complete",
                headers=self.rec1_h,
            )
            self.assertEqual(comp.status_code, 200, comp.text)
            comp_data = comp.json()
            self.assertEqual(comp_data["status"], "COMPLETED")
            self.assertIsNotNone(comp_data["created_visit_id"])
            self.assertIsNotNone(comp_data["auto_called_ticket"])
            self.assertEqual(comp_data["auto_called_ticket"]["id"], t2["id"])
            mock_completed.assert_called_once()
            mock_called.assert_called_once()

        visit_id = comp_data["created_visit_id"]

        # Visit has zero services, zero payments, zero phantom debt
        visit_detail = self.client.get(f"/api/visits/{visit_id}", headers=self.rec1_h).json()
        self.assertEqual(visit_detail["patient_id"], self.p1_id)
        self.assertEqual(visit_detail["doctor_id"], self.doc1_id)
        self.assertEqual(visit_detail["specialization_id"], self.spec1_id)
        self.assertEqual(visit_detail["queue_ticket_id"], t1["id"])
        self.assertEqual(visit_detail["services"], [])
        self.assertEqual(Decimal(str(visit_detail["services_total"])), Decimal("0.00"))
        self.assertEqual(visit_detail["financial_balances"], [])

        # Patient Card Last Visit updated
        card = self.client.get(f"/api/patients/{self.p1_id}/card", headers=self.rec1_h).json()
        self.assertEqual(card["total_visits"], 1)
        self.assertEqual(card["patient"]["visit_count"], 1)
        self.assertEqual(card["patient"]["last_visit_date"], visit_detail["visit_date"])
        self.assertEqual(card["financial_balances"], [])

        # Repeated completion request is rejected cleanly (409) and never duplicates Visit
        rep = self.client.patch(
            f"/api/queues/{qid}/tickets/{t1['id']}/complete",
            headers=self.rec1_h,
        )
        self.assertEqual(rep.status_code, 409)
        with TestSessionLocal() as db:
            visits = list(
                db.scalars(select(Visit).where(Visit.queue_ticket_id == t1["id"])).all()
            )
            self.assertEqual(len(visits), 1)

    def test_preexisting_visit_for_ticket_is_reused_without_duplicate(self) -> None:
        qid = self._open_queue(automatic=False)
        t1 = self.client.post(f"/api/queues/{qid}/join", headers=self.p1_h).json()
        self.client.patch(f"/api/queues/{qid}/tickets/{t1['id']}/check-in", headers=self.rec1_h)

        # Reception manually creates Visit for the ticket before completing it
        manual_visit = self.client.post(
            "/api/visits",
            json={
                "patient_id": self.p1_id,
                "doctor_id": self.doc1_id,
                "queue_ticket_id": t1["id"],
                "diagnosis": "Pre-created orthodontic follow-up",
            },
            headers=self.rec1_h,
        ).json()

        self.client.post(f"/api/queues/{qid}/call-next", headers=self.rec1_h)
        self.client.patch(f"/api/queues/{qid}/tickets/{t1['id']}/serve", headers=self.rec1_h)
        comp = self.client.patch(
            f"/api/queues/{qid}/tickets/{t1['id']}/complete",
            headers=self.rec1_h,
        )
        self.assertEqual(comp.status_code, 200, comp.text)
        self.assertEqual(comp.json()["created_visit_id"], manual_visit["id"])

        with TestSessionLocal() as db:
            visits = list(
                db.scalars(select(Visit).where(Visit.queue_ticket_id == t1["id"])).all()
            )
            self.assertEqual(len(visits), 1)

    def test_walkin_cancelled_skipped_and_cross_clinic_rollback(self) -> None:
        qid = self._open_queue(automatic=False)

        # 1. Walk-in ticket (patient_id=None) -> safely skipped, no Visit, no patient created
        walkin = self.client.post(
            f"/api/queues/{qid}/walk-in",
            json={"patient_name": "WalkIn Guest", "patient_phone": "+998905000099"},
            headers=self.rec1_h,
        ).json()
        self.client.post(f"/api/queues/{qid}/call-next", headers=self.rec1_h)
        self.client.patch(f"/api/queues/{qid}/tickets/{walkin['id']}/serve", headers=self.rec1_h)
        comp_walkin = self.client.patch(
            f"/api/queues/{qid}/tickets/{walkin['id']}/complete",
            headers=self.rec1_h,
        )
        self.assertEqual(comp_walkin.status_code, 200)
        self.assertIsNone(comp_walkin.json()["created_visit_id"])

        # 2. Cancelled & Skipped registered tickets do NOT create Visits
        t_cancel = self.client.post(f"/api/queues/{qid}/join", headers=self.p1_h).json()
        self.assertEqual(
            self.client.patch(
                f"/api/queues/{qid}/tickets/{t_cancel['id']}/cancel",
                headers=self.rec1_h,
            ).status_code,
            200,
        )

        t_skip = self.client.post(f"/api/queues/{qid}/join", headers=self.p2_h).json()
        self.client.patch(f"/api/queues/{qid}/tickets/{t_skip['id']}/check-in", headers=self.rec1_h)
        self.client.post(f"/api/queues/{qid}/call-next", headers=self.rec1_h)
        self.assertEqual(
            self.client.patch(
                f"/api/queues/{qid}/tickets/{t_skip['id']}/skip",
                headers=self.rec1_h,
            ).status_code,
            200,
        )

        with TestSessionLocal() as db:
            self.assertEqual(list(db.scalars(select(Visit)).all()), [])

        # 3. Cross-clinic patient on ticket rolls back completion atomically (ticket stays SERVING)
        with TestSessionLocal() as db:
            bad_ticket = QueueTicket(
                queue_id=qid,
                patient_id=self.p_clinic2_id,
                ticket_number=99,
                queue_position=99,
                patient_name="Clinic Two Patient",
                status=TicketStatus.SERVING,
                source="ONLINE",
            )
            db.add(bad_ticket)
            db.commit()
            db.refresh(bad_ticket)
            bad_tid = bad_ticket.id

        bad_comp = self.client.patch(
            f"/api/queues/{qid}/tickets/{bad_tid}/complete",
            headers=self.rec1_h,
        )
        self.assertEqual(bad_comp.status_code, 404)
        with TestSessionLocal() as db:
            reloaded = db.scalar(select(QueueTicket).where(QueueTicket.id == bad_tid))
            self.assertEqual(reloaded.status, TicketStatus.SERVING)
            self.assertIsNone(reloaded.completed_at)
            self.assertIsNone(
                db.scalar(select(Visit).where(Visit.queue_ticket_id == bad_tid))
            )
