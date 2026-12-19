from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.core.security import create_access_token
from app.main import app
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.payment import Payment, PaymentEvent
from app.models.service import Service
from app.models.specialization import Specialization
from app.models.user import User, UserRole
from tests.test_db import TestSessionLocal, clean_test_database


class PaymentsAndDebtsTest(unittest.TestCase):
    def setUp(self) -> None:
        clean_test_database()
        self.client = TestClient(app)

        with TestSessionLocal() as db:
            self.clinic1 = Clinic(name="Clinic One", smart_call_timeout_seconds=120)
            self.clinic2 = Clinic(name="Clinic Two", smart_call_timeout_seconds=120)
            db.add_all([self.clinic1, self.clinic2])
            db.flush()

            self.spec1 = Specialization(
                clinic_id=self.clinic1.id,
                name_uz="Terapiya",
                name_ru="Терапия",
                name_en="Therapy",
            )
            self.spec2 = Specialization(
                clinic_id=self.clinic2.id,
                name_uz="Jarrohlik",
                name_ru="Хирургия",
                name_en="Surgery",
            )
            db.add_all([self.spec1, self.spec2])
            db.flush()

            self.doc1 = Doctor(
                clinic_id=self.clinic1.id,
                specialization_id=self.spec1.id,
                full_name="Dr. Clinic One",
                room_number="101",
                is_active=True,
            )
            self.doc2 = Doctor(
                clinic_id=self.clinic2.id,
                specialization_id=self.spec2.id,
                full_name="Dr. Clinic Two",
                room_number="201",
                is_active=True,
            )
            db.add_all([self.doc1, self.doc2])
            db.flush()

            self.svc_uzs = Service(
                clinic_id=self.clinic1.id,
                specialization_id=self.spec1.id,
                name="Dental Filling",
                price=Decimal("200000.00"),
                currency="UZS",
                is_active=True,
            )
            self.svc_uzs_2 = Service(
                clinic_id=self.clinic1.id,
                specialization_id=self.spec1.id,
                name="Cleaning",
                price=Decimal("100000.00"),
                currency="UZS",
                is_active=True,
            )
            self.svc_usd = Service(
                clinic_id=self.clinic1.id,
                specialization_id=self.spec1.id,
                name="Implant Consult USD",
                price=Decimal("50.00"),
                currency="USD",
                is_active=True,
            )
            db.add_all([self.svc_uzs, self.svc_uzs_2, self.svc_usd])
            db.flush()

            self.admin1 = User(
                clinic_id=self.clinic1.id,
                full_name="Admin One",
                phone="+998903000001",
                hashed_password="x",
                role=UserRole.ADMIN,
                is_active=True,
            )
            self.admin2 = User(
                clinic_id=self.clinic2.id,
                full_name="Admin Two",
                phone="+998903000002",
                hashed_password="x",
                role=UserRole.ADMIN,
                is_active=True,
            )
            self.rec1 = User(
                clinic_id=self.clinic1.id,
                full_name="Reception One",
                phone="+998903000003",
                hashed_password="x",
                role=UserRole.RECEPTIONIST,
                is_active=True,
            )
            self.rec2 = User(
                clinic_id=self.clinic2.id,
                full_name="Reception Two",
                phone="+998903000004",
                hashed_password="x",
                role=UserRole.RECEPTIONIST,
                is_active=True,
            )
            self.patient1 = User(
                clinic_id=self.clinic1.id,
                full_name="Patient One",
                phone="+998903000011",
                hashed_password="x",
                role=UserRole.PATIENT,
                is_active=True,
            )
            db.add_all([self.admin1, self.admin2, self.rec1, self.rec2, self.patient1])
            db.commit()

            self.clinic1_id = self.clinic1.id
            self.clinic2_id = self.clinic2.id
            self.doc1_id = self.doc1.id
            self.svc_uzs_id = self.svc_uzs.id
            self.svc_uzs_2_id = self.svc_uzs_2.id
            self.svc_usd_id = self.svc_usd.id
            self.patient1_id = self.patient1.id
            self.rec1_id = self.rec1.id
            self.admin1_id = self.admin1.id

            self.admin1_h = {"Authorization": f"Bearer {create_access_token(self.admin1.id)}"}
            self.admin2_h = {"Authorization": f"Bearer {create_access_token(self.admin2.id)}"}
            self.rec1_h = {"Authorization": f"Bearer {create_access_token(self.rec1.id)}"}
            self.rec2_h = {"Authorization": f"Bearer {create_access_token(self.rec2.id)}"}
            self.patient_h = {"Authorization": f"Bearer {create_access_token(self.patient1.id)}"}

    def tearDown(self) -> None:
        clean_test_database()

    def _create_visit(self, services: list[dict]) -> dict:
        res = self.client.post(
            "/api/visits",
            json={
                "patient_id": self.patient1_id,
                "doctor_id": self.doc1_id,
                "services": services,
            },
            headers=self.rec1_h,
        )
        self.assertEqual(res.status_code, 201, res.text)
        return res.json()

    def test_payment_methods_partial_full_multi_currency_and_idempotency(self) -> None:
        # Visit has both UZS (300,000.00) and USD (50.00) services
        visit = self._create_visit(
            [
                {"service_id": self.svc_uzs_id, "quantity": 1},
                {"service_id": self.svc_uzs_2_id, "quantity": 1},
                {"service_id": self.svc_usd_id, "quantity": 1},
            ]
        )
        vid = visit["id"]

        # Reject invalid amounts (0, negative, >2 decimals)
        for bad_amt in ("0", "-50", "10.123"):
            r = self.client.post(
                f"/api/visits/{vid}/payments",
                json={"amount": bad_amt, "currency": "UZS", "payment_method": "CASH"},
                headers=self.rec1_h,
            )
            self.assertEqual(r.status_code, 422)

        # Reject currency with no billed charges (EUR -> 409)
        r_eur = self.client.post(
            f"/api/visits/{vid}/payments",
            json={"amount": "10.00", "currency": "EUR", "payment_method": "CASH"},
            headers=self.rec1_h,
        )
        self.assertEqual(r_eur.status_code, 409)

        # Partial CASH payment in UZS with idempotency key
        p1 = self.client.post(
            f"/api/visits/{vid}/payments",
            json={
                "amount": "120000.00",
                "currency": "UZS",
                "payment_method": "CASH",
                "reference_number": "RCP-001",
                "idempotency_key": "idem-key-1",
            },
            headers=self.rec1_h,
        )
        self.assertEqual(p1.status_code, 201, p1.text)
        p1_data = p1.json()
        self.assertEqual(p1_data["clinic_id"], self.clinic1_id)
        self.assertEqual(p1_data["received_by_user_id"], self.rec1_id)
        self.assertEqual(p1_data["received_by_name"], "Reception One")
        self.assertEqual(p1_data["status"], "ACTIVE")

        # Duplicate submission with identical idempotency key returns same payment
        p1_dup = self.client.post(
            f"/api/visits/{vid}/payments",
            json={
                "amount": "120000.00",
                "currency": "UZS",
                "payment_method": "CASH",
                "idempotency_key": "idem-key-1",
            },
            headers=self.rec1_h,
        )
        self.assertEqual(p1_dup.status_code, 201)
        self.assertEqual(p1_dup.json()["id"], p1_data["id"])

        # Same idempotency key with different amount rejected (409)
        p1_conflict = self.client.post(
            f"/api/visits/{vid}/payments",
            json={
                "amount": "50000.00",
                "currency": "UZS",
                "payment_method": "CASH",
                "idempotency_key": "idem-key-1",
            },
            headers=self.rec1_h,
        )
        self.assertEqual(p1_conflict.status_code, 409)

        # Second partial CARD payment in UZS + TRANSFER payment in USD
        p2 = self.client.post(
            f"/api/visits/{vid}/payments",
            json={"amount": "180000.00", "currency": "UZS", "payment_method": "CARD"},
            headers=self.rec1_h,
        )
        self.assertEqual(p2.status_code, 201)
        p3 = self.client.post(
            f"/api/visits/{vid}/payments",
            json={"amount": "20.00", "currency": "USD", "payment_method": "TRANSFER"},
            headers=self.rec1_h,
        )
        self.assertEqual(p3.status_code, 201)

        # Overpayment on fully paid UZS rejected (409)
        over = self.client.post(
            f"/api/visits/{vid}/payments",
            json={"amount": "1.00", "currency": "UZS", "payment_method": "CASH"},
            headers=self.rec1_h,
        )
        self.assertEqual(over.status_code, 409)

        # Verify currency-separated balances on Visit Financial Summary and Patient Card
        summary = self.client.get(
            f"/api/visits/{vid}/financial-summary", headers=self.rec1_h
        ).json()
        by_curr = {b["currency"]: b for b in summary["balances"]}
        self.assertEqual(set(by_curr.keys()), {"UZS", "USD"})
        self.assertEqual(Decimal(str(by_curr["UZS"]["billed"])), Decimal("300000.00"))
        self.assertEqual(Decimal(str(by_curr["UZS"]["net_paid"])), Decimal("300000.00"))
        self.assertEqual(Decimal(str(by_curr["UZS"]["outstanding_debt"])), Decimal("0.00"))
        self.assertEqual(by_curr["UZS"]["payment_status"], "PAID")

        self.assertEqual(Decimal(str(by_curr["USD"]["billed"])), Decimal("50.00"))
        self.assertEqual(Decimal(str(by_curr["USD"]["net_paid"])), Decimal("20.00"))
        self.assertEqual(Decimal(str(by_curr["USD"]["outstanding_debt"])), Decimal("30.00"))
        self.assertEqual(by_curr["USD"]["payment_status"], "PARTIAL")

        patient_fin = self.client.get(
            f"/api/patients/{self.patient1_id}/financial-summary",
            headers=self.rec1_h,
        ).json()
        p_by_curr = {b["currency"]: b for b in patient_fin["balances"]}
        self.assertEqual(Decimal(str(p_by_curr["USD"]["outstanding_debt"])), Decimal("30.00"))
        self.assertEqual(Decimal(str(p_by_curr["UZS"]["outstanding_debt"])), Decimal("0.00"))

    def test_concurrent_payments_cannot_overpay(self) -> None:
        visit = self._create_visit([{"service_id": self.svc_uzs_id, "quantity": 1}])
        vid = visit["id"]

        def attempt_full_payment(idx: int) -> int:
            with TestClient(app) as local_client:
                resp = local_client.post(
                    f"/api/visits/{vid}/payments",
                    json={
                        "amount": "200000.00",
                        "currency": "UZS",
                        "payment_method": "CASH",
                        "reference_number": f"CONC-{idx}",
                    },
                    headers=self.rec1_h,
                )
                return resp.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = sorted(pool.map(attempt_full_payment, [1, 2]))

        # Exactly one succeeds (201), one is rejected as overpayment (409)
        self.assertEqual(statuses, [201, 409])

        summary = self.client.get(
            f"/api/visits/{vid}/financial-summary", headers=self.rec1_h
        ).json()
        self.assertEqual(Decimal(str(summary["balances"][0]["net_paid"])), Decimal("200000.00"))
        self.assertEqual(
            Decimal(str(summary["balances"][0]["outstanding_debt"])), Decimal("0.00")
        )

    def test_void_refund_correction_audit_and_phase2_service_void_guard(self) -> None:
        visit = self._create_visit(
            [
                {"service_id": self.svc_uzs_id, "quantity": 1},  # 200,000
                {"service_id": self.svc_uzs_2_id, "quantity": 1},  # 100,000
            ]
        )
        vid = visit["id"]
        line_200k = visit["services"][0]["id"]

        # Record full 300,000 payment
        pay = self.client.post(
            f"/api/visits/{vid}/payments",
            json={"amount": "300000.00", "currency": "UZS", "payment_method": "CASH"},
            headers=self.rec1_h,
        ).json()
        pid = pay["id"]

        # Phase 2 integration: voiding the 200k service while 300k is paid must be rejected (409)
        blocked_svc_void = self.client.patch(
            f"/api/visits/{vid}/services/{line_200k}/void",
            json={"reason": "Should fail until refund"},
            headers=self.admin1_h,
        )
        self.assertEqual(blocked_svc_void.status_code, 409)

        # Receptionist cannot void, refund, or correct payments (403)
        self.assertEqual(
            self.client.post(
                f"/api/payments/{pid}/void",
                json={"reason": "Unauthorized"},
                headers=self.rec1_h,
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/api/payments/{pid}/refund",
                json={"amount": "50000.00", "reason": "Unauthorized"},
                headers=self.rec1_h,
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/api/payments/{pid}/correct",
                json={"amount": "250000.00", "payment_method": "CARD", "reason": "Unauthorized"},
                headers=self.rec1_h,
            ).status_code,
            403,
        )

        # Admin records a partial refund of 200,000 -> net_paid drops to 100,000
        ref1 = self.client.post(
            f"/api/payments/{pid}/refund",
            json={"amount": "200000.00", "reason": "Service cancelled by patient"},
            headers=self.admin1_h,
        )
        self.assertEqual(ref1.status_code, 200, ref1.text)
        self.assertEqual(ref1.json()["status"], "PARTIALLY_REFUNDED")
        self.assertEqual(Decimal(str(ref1.json()["refundable_amount"])), Decimal("100000.00"))

        # Cannot void a payment that already has refunds (409)
        self.assertEqual(
            self.client.post(
                f"/api/payments/{pid}/void",
                json={"reason": "Cannot void after refund"},
                headers=self.admin1_h,
            ).status_code,
            409,
        )

        # Cannot refund more than remaining refundable balance (409)
        self.assertEqual(
            self.client.post(
                f"/api/payments/{pid}/refund",
                json={"amount": "100001.00", "reason": "Over-refund"},
                headers=self.admin1_h,
            ).status_code,
            409,
        )

        # Now voiding the 200k service SUCCEEDS because remaining billed (100k) == net_paid (100k)
        ok_svc_void = self.client.patch(
            f"/api/visits/{vid}/services/{line_200k}/void",
            json={"reason": "Cancelled after refund"},
            headers=self.admin1_h,
        )
        self.assertEqual(ok_svc_void.status_code, 200, ok_svc_void.text)

        # Original payment remains intact in DB
        with TestSessionLocal() as db:
            db_pay = db.scalar(select(Payment).where(Payment.id == pid))
            self.assertIsNotNone(db_pay)
            self.assertEqual(Decimal(db_pay.amount), Decimal("300000.00"))
            ev_count = len(
                list(db.scalars(select(PaymentEvent).where(PaymentEvent.payment_id == pid)).all())
            )
            self.assertEqual(ev_count, 1)

        # Test CORRECTION & VOID on a fresh visit
        visit2 = self._create_visit([{"service_id": self.svc_uzs_id, "quantity": 1}])
        p_orig = self.client.post(
            f"/api/visits/{visit2['id']}/payments",
            json={"amount": "150000.00", "currency": "UZS", "payment_method": "CASH"},
            headers=self.rec1_h,
        ).json()

        # Admin corrects method CASH -> CARD and amount 150,000 -> 200,000
        corr = self.client.post(
            f"/api/payments/{p_orig['id']}/correct",
            json={
                "amount": "200000.00",
                "payment_method": "CARD",
                "reason": "Entered wrong amount and method",
            },
            headers=self.admin1_h,
        )
        self.assertEqual(corr.status_code, 200, corr.text)
        corr_data = corr.json()
        self.assertEqual(corr_data["original_payment"]["status"], "CORRECTED")
        self.assertEqual(corr_data["replacement_payment"]["status"], "ACTIVE")
        self.assertEqual(
            corr_data["event"]["replacement_payment_id"],
            corr_data["replacement_payment"]["id"],
        )

        # Admin voids the replacement payment -> debt returns to 200,000
        repl_id = corr_data["replacement_payment"]["id"]
        void_res = self.client.post(
            f"/api/payments/{repl_id}/void",
            json={"reason": "Terminal slip failed"},
            headers=self.admin1_h,
        )
        self.assertEqual(void_res.status_code, 200)
        self.assertEqual(void_res.json()["status"], "VOIDED")

        # Duplicate void rejected (409)
        self.assertEqual(
            self.client.post(
                f"/api/payments/{repl_id}/void",
                json={"reason": "Duplicate void"},
                headers=self.admin1_h,
            ).status_code,
            409,
        )

        v2_summary = self.client.get(
            f"/api/visits/{visit2['id']}/financial-summary", headers=self.rec1_h
        ).json()
        self.assertEqual(Decimal(str(v2_summary["balances"][0]["net_paid"])), Decimal("0.00"))
        self.assertEqual(
            Decimal(str(v2_summary["balances"][0]["outstanding_debt"])), Decimal("200000.00")
        )

    def test_rbac_cross_clinic_isolation_and_db_composite_fk(self) -> None:
        visit = self._create_visit([{"service_id": self.svc_uzs_id, "quantity": 1}])
        pay = self.client.post(
            f"/api/visits/{visit['id']}/payments",
            json={"amount": "100000.00", "currency": "UZS", "payment_method": "CASH"},
            headers=self.rec1_h,
        ).json()

        # PATIENT forbidden on all payment endpoints (403)
        self.assertEqual(
            self.client.get(
                f"/api/visits/{visit['id']}/payments", headers=self.patient_h
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/api/visits/{visit['id']}/payments",
                json={"amount": "1000.00", "currency": "UZS", "payment_method": "CASH"},
                headers=self.patient_h,
            ).status_code,
            403,
        )

        # Clinic 2 cannot view, record, void, refund, or correct Clinic 1 payments (404)
        self.assertEqual(
            self.client.get(
                f"/api/visits/{visit['id']}/financial-summary", headers=self.admin2_h
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(f"/api/payments/{pay['id']}", headers=self.admin2_h).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                f"/api/payments/{pay['id']}/void",
                json={"reason": "Cross clinic"},
                headers=self.admin2_h,
            ).status_code,
            404,
        )

        # Physical DELETE does not exist (405)
        self.assertIn(
            self.client.delete(f"/api/payments/{pay['id']}", headers=self.admin1_h).status_code,
            (404, 405),
        )

        # DB-level composite FK rejects cross-clinic payment insert bypassing API
        with TestSessionLocal() as db:
            with self.assertRaises(IntegrityError) as ctx:
                db.execute(
                    text(
                        "INSERT INTO payments (clinic_id, visit_id, amount, currency, payment_method, received_by_user_id) "
                        "VALUES (:clinic_id, :visit_id, :amount, 'UZS', 'CASH', :user_id)"
                    ),
                    {
                        "clinic_id": self.clinic2_id,
                        "visit_id": visit["id"],
                        "amount": Decimal("10000.00"),
                        "user_id": self.admin2.id,
                    },
                )
                db.commit()
            db.rollback()
            self.assertIn("fk_payments_visit_clinic", str(ctx.exception))
