from datetime import datetime, timezone
from decimal import Decimal
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import update

from app.core.security import create_access_token
from app.main import app
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.payment import Payment
from app.models.service import Service
from app.models.specialization import Specialization
from app.models.user import User, UserRole
from app.models.visit import VisitService
from tests.test_db import TestSessionLocal, clean_test_database


class FinancialAndDepartmentReportsTest(unittest.TestCase):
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

            self.spec1_therapy = Specialization(
                clinic_id=self.clinic1.id,
                name_uz="Terapiya",
                name_ru="Терапия",
                name_en="Therapy",
            )
            self.spec1_ortho = Specialization(
                clinic_id=self.clinic1.id,
                name_uz="Ortodontiya",
                name_ru="Ортодонтия",
                name_en="Orthodontics",
            )
            self.spec2_surgery = Specialization(
                clinic_id=self.clinic2.id,
                name_uz="Jarrohlik",
                name_ru="Хирургия",
                name_en="Surgery",
            )
            db.add_all([self.spec1_therapy, self.spec1_ortho, self.spec2_surgery])
            db.flush()

            self.doc1_therapy = Doctor(
                clinic_id=self.clinic1.id,
                specialization_id=self.spec1_therapy.id,
                full_name="Dr. Therapy",
                room_number="101",
                is_active=True,
            )
            self.doc1_ortho = Doctor(
                clinic_id=self.clinic1.id,
                specialization_id=self.spec1_ortho.id,
                full_name="Dr. Ortho",
                room_number="102",
                is_active=True,
            )
            self.doc2_surgery = Doctor(
                clinic_id=self.clinic2.id,
                specialization_id=self.spec2_surgery.id,
                full_name="Dr. Surgery",
                room_number="201",
                is_active=True,
            )
            db.add_all([self.doc1_therapy, self.doc1_ortho, self.doc2_surgery])
            db.flush()

            self.svc_uzs = Service(
                clinic_id=self.clinic1.id,
                specialization_id=self.spec1_therapy.id,
                name="Cleaning",
                price=Decimal("100000.00"),
                currency="UZS",
                is_active=True,
            )
            self.svc_usd = Service(
                clinic_id=self.clinic1.id,
                specialization_id=self.spec1_ortho.id,
                name="Braces USD",
                price=Decimal("200.00"),
                currency="USD",
                is_active=True,
            )
            self.svc_eur = Service(
                clinic_id=self.clinic1.id,
                specialization_id=self.spec1_therapy.id,
                name="Whitening EUR",
                price=Decimal("100.00"),
                currency="EUR",
                is_active=True,
            )
            db.add_all([self.svc_uzs, self.svc_usd, self.svc_eur])
            db.flush()

            self.admin1 = User(
                clinic_id=self.clinic1.id,
                full_name="Admin One",
                phone="+998904000001",
                hashed_password="x",
                role=UserRole.ADMIN,
                is_active=True,
            )
            self.admin2 = User(
                clinic_id=self.clinic2.id,
                full_name="Admin Two",
                phone="+998904000002",
                hashed_password="x",
                role=UserRole.ADMIN,
                is_active=True,
            )
            self.rec1 = User(
                clinic_id=self.clinic1.id,
                full_name="Reception One",
                phone="+998904000003",
                hashed_password="x",
                role=UserRole.RECEPTIONIST,
                is_active=True,
            )
            self.p1 = User(
                clinic_id=self.clinic1.id,
                full_name="Paid Patient",
                phone="+998904000011",
                hashed_password="x",
                role=UserRole.PATIENT,
                is_active=True,
            )
            self.p2 = User(
                clinic_id=self.clinic1.id,
                full_name="=CMD|Debtor Patient",
                phone="+998904000012",
                hashed_password="x",
                role=UserRole.PATIENT,
                is_active=True,
            )
            db.add_all([self.admin1, self.admin2, self.rec1, self.p1, self.p2])
            db.commit()

            self.spec1_therapy_id = self.spec1_therapy.id
            self.spec1_ortho_id = self.spec1_ortho.id
            self.spec2_surgery_id = self.spec2_surgery.id
            self.doc1_therapy_id = self.doc1_therapy.id
            self.doc1_ortho_id = self.doc1_ortho.id
            self.svc_uzs_id = self.svc_uzs.id
            self.svc_usd_id = self.svc_usd.id
            self.svc_eur_id = self.svc_eur.id
            self.p1_id = self.p1.id
            self.p2_id = self.p2.id

            self.admin1_h = {"Authorization": f"Bearer {create_access_token(self.admin1.id)}"}
            self.admin2_h = {"Authorization": f"Bearer {create_access_token(self.admin2.id)}"}
            self.rec1_h = {"Authorization": f"Bearer {create_access_token(self.rec1.id)}"}
            self.p1_h = {"Authorization": f"Bearer {create_access_token(self.p1.id)}"}

    def tearDown(self) -> None:
        clean_test_database()

    def test_clinic_summary_multi_currency_adjustments_and_no_double_counting(self) -> None:
        # Visit 1 (Therapy): 2x Cleaning UZS (200,000) + 1x Cleaning UZS voided (100,000) + 1x EUR (100)
        v1 = self.client.post(
            "/api/visits",
            json={
                "patient_id": self.p1_id,
                "doctor_id": self.doc1_therapy_id,
                "services": [
                    {"service_id": self.svc_uzs_id, "quantity": 2},
                    {"service_id": self.svc_uzs_id, "quantity": 1},
                    {"service_id": self.svc_eur_id, "quantity": 1},
                ],
            },
            headers=self.rec1_h,
        ).json()
        # Void the 100k UZS line -> active UZS billed = 200,000, EUR billed = 100
        self.assertEqual(
            self.client.patch(
                f"/api/visits/{v1['id']}/services/{v1['services'][1]['id']}/void",
                json={"reason": "Duplicate line"},
                headers=self.admin1_h,
            ).status_code,
            200,
        )

        # Pay 150k UZS CASH, then correct it to 200k UZS CARD (must NOT double-count!)
        p_uzs = self.client.post(
            f"/api/visits/{v1['id']}/payments",
            json={"amount": "150000.00", "currency": "UZS", "payment_method": "CASH"},
            headers=self.rec1_h,
        ).json()
        self.assertEqual(
            self.client.post(
                f"/api/payments/{p_uzs['id']}/correct",
                json={"amount": "200000.00", "payment_method": "CARD", "reason": "Full card payment"},
                headers=self.admin1_h,
            ).status_code,
            200,
        )
        # Pay 100 EUR TRANSFER, then partial refund 40 EUR -> net EUR paid = 60, debt = 40
        p_eur = self.client.post(
            f"/api/visits/{v1['id']}/payments",
            json={"amount": "100.00", "currency": "EUR", "payment_method": "TRANSFER"},
            headers=self.rec1_h,
        ).json()
        self.assertEqual(
            self.client.post(
                f"/api/payments/{p_eur['id']}/refund",
                json={"amount": "40.00", "reason": "Partial discount refund"},
                headers=self.admin1_h,
            ).status_code,
            200,
        )

        # Visit 2 (Ortho): 1x Braces USD (200) -> unpaid (voided payment)
        v2 = self.client.post(
            "/api/visits",
            json={
                "patient_id": self.p2_id,
                "doctor_id": self.doc1_ortho_id,
                "services": [{"service_id": self.svc_usd_id, "quantity": 1}],
            },
            headers=self.rec1_h,
        ).json()
        p_usd = self.client.post(
            f"/api/visits/{v2['id']}/payments",
            json={"amount": "100.00", "currency": "USD", "payment_method": "CASH"},
            headers=self.rec1_h,
        ).json()
        self.assertEqual(
            self.client.post(
                f"/api/payments/{p_usd['id']}/void",
                json={"reason": "Voided test payment"},
                headers=self.admin1_h,
            ).status_code,
            200,
        )

        # Clinic Financial Summary: UZS, USD, EUR strictly separated
        summary = self.client.get("/api/reports/financial-summary", headers=self.admin1_h).json()
        by_curr = {c["currency"]: c for c in summary["currencies"]}
        self.assertEqual(set(by_curr.keys()), {"UZS", "USD", "EUR"})

        self.assertEqual(Decimal(str(by_curr["UZS"]["period_billed"])), Decimal("200000.00"))
        self.assertEqual(Decimal(str(by_curr["UZS"]["period_net_collected"])), Decimal("200000.00"))
        self.assertEqual(Decimal(str(by_curr["UZS"]["current_outstanding_debt"])), Decimal("0.00"))
        self.assertEqual(by_curr["UZS"]["fully_paid_visits"], 1)
        self.assertEqual(by_curr["UZS"]["correction_count"], 1)

        self.assertEqual(Decimal(str(by_curr["EUR"]["period_billed"])), Decimal("100.00"))
        self.assertEqual(Decimal(str(by_curr["EUR"]["period_net_collected"])), Decimal("60.00"))
        self.assertEqual(Decimal(str(by_curr["EUR"]["current_outstanding_debt"])), Decimal("40.00"))
        self.assertEqual(by_curr["EUR"]["partially_paid_visits"], 1)
        self.assertEqual(by_curr["EUR"]["refund_count"], 1)

        self.assertEqual(Decimal(str(by_curr["USD"]["period_billed"])), Decimal("200.00"))
        self.assertEqual(Decimal(str(by_curr["USD"]["period_net_collected"])), Decimal("0.00"))
        self.assertEqual(Decimal(str(by_curr["USD"]["current_outstanding_debt"])), Decimal("200.00"))
        self.assertEqual(by_curr["USD"]["unpaid_visits"], 1)
        self.assertEqual(by_curr["USD"]["void_count"], 1)

        # Department Financials: exact attribution, no join multiplication
        dept_rep = self.client.get(
            "/api/reports/department-financials", headers=self.admin1_h
        ).json()
        depts = {d["specialization_id"]: d for d in dept_rep["departments"]}
        therapy = depts[self.spec1_therapy_id]
        self.assertEqual(therapy["visit_count"], 1)
        self.assertEqual(therapy["active_service_count"], 3)  # qty 2 UZS + qty 1 EUR
        t_currs = {c["currency"]: c for c in therapy["currencies"]}
        self.assertEqual(Decimal(str(t_currs["UZS"]["period_billed"])), Decimal("200000.00"))
        self.assertEqual(Decimal(str(t_currs["UZS"]["period_net_collected"])), Decimal("200000.00"))

        # Payment Methods: CASH in UZS was corrected -> net 0; CARD in UZS -> net 200,000
        pm_rep = self.client.get(
            "/api/reports/payment-methods?currency=UZS", headers=self.admin1_h
        ).json()
        pm_map = {item["payment_method"]: item for item in pm_rep["items"]}
        self.assertEqual(Decimal(str(pm_map["CASH"]["net_collected"])), Decimal("0.00"))
        self.assertEqual(Decimal(str(pm_map["CARD"]["net_collected"])), Decimal("200000.00"))

    def test_top_services_historical_snapshots_and_debtors_report(self) -> None:
        v1 = self.client.post(
            "/api/visits",
            json={
                "patient_id": self.p2_id,
                "doctor_id": self.doc1_therapy_id,
                "services": [
                    {"service_id": self.svc_uzs_id, "quantity": 2},
                    {"service_id": self.svc_uzs_id, "quantity": 1},
                ],
            },
            headers=self.rec1_h,
        ).json()
        # Rename & reprice catalog service -> Top Services MUST retain historical name & total
        self.assertEqual(
            self.client.patch(
                f"/api/admin/services/{self.svc_uzs_id}",
                json={"name": "Renamed Catalog Cleaning", "price": "999999.00"},
                headers=self.admin1_h,
            ).status_code,
            200,
        )

        top = self.client.get(
            "/api/reports/top-services?sort_by=quantity", headers=self.admin1_h
        ).json()
        self.assertEqual(len(top["items"]), 1)
        self.assertEqual(top["items"][0]["service_name"], "Cleaning")
        self.assertEqual(top["items"][0]["total_quantity"], 3)
        self.assertEqual(top["items"][0]["visit_count"], 1)  # DISTINCT visit count
        self.assertEqual(Decimal(str(top["items"][0]["total_billed"])), Decimal("300000.00"))

        # Debtors report includes p2 (unpaid 300k), excludes p1 (0 debt)
        debtors = self.client.get("/api/reports/debtors", headers=self.admin1_h).json()
        self.assertEqual(debtors["total"], 1)
        self.assertEqual(debtors["items"][0]["patient_id"], self.p2_id)
        self.assertEqual(
            Decimal(str(debtors["items"][0]["outstanding_debt"])), Decimal("300000.00")
        )

        # CSV Export neutralizes formula injection (=CMD|Debtor Patient -> '=CMD|Debtor Patient)
        csv_res = self.client.get("/api/reports/export/debtors", headers=self.admin1_h)
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn("text/csv", csv_res.headers["content-type"])
        self.assertEqual(csv_res.headers.get("cache-control"), "no-store")
        body_text = csv_res.content.decode("utf-8-sig")
        self.assertIn("'=CMD|Debtor Patient", body_text)
        self.assertNotIn(",=CMD|Debtor Patient", body_text)

    def test_timezone_date_boundaries_rbac_and_clinic_isolation(self) -> None:
        # Create visit & payment, then pin timestamps to 2026-12-19 20:30 UTC
        # In Asia/Tashkent (UTC+5), that is 2026-12-20 01:30 local time!
        v = self.client.post(
            "/api/visits",
            json={
                "patient_id": self.p1_id,
                "doctor_id": self.doc1_therapy_id,
                "visit_date": "2026-12-20",
                "services": [{"service_id": self.svc_uzs_id, "quantity": 1}],
            },
            headers=self.rec1_h,
        ).json()
        p = self.client.post(
            f"/api/visits/{v['id']}/payments",
            json={"amount": "60000.00", "currency": "UZS", "payment_method": "CASH"},
            headers=self.rec1_h,
        ).json()

        boundary_utc = datetime(2026, 12, 19, 20, 30, 0, tzinfo=timezone.utc)
        with TestSessionLocal() as db:
            db.execute(
                update(VisitService)
                .where(VisitService.visit_id == v["id"])
                .values(created_at=boundary_utc)
            )
            db.execute(
                update(Payment)
                .where(Payment.id == p["id"])
                .values(received_at=boundary_utc)
            )
            db.commit()

        # On local date 2026-12-19: period billed & collected = 0, but current_outstanding_debt = 40,000!
        dec19 = self.client.get(
            "/api/reports/financial-summary?date_from=2026-12-19&date_to=2026-12-19",
            headers=self.admin1_h,
        ).json()
        uzs_19 = next(c for c in dec19["currencies"] if c["currency"] == "UZS")
        self.assertEqual(Decimal(str(uzs_19["period_billed"])), Decimal("0.00"))
        self.assertEqual(Decimal(str(uzs_19["period_net_collected"])), Decimal("0.00"))
        self.assertEqual(Decimal(str(uzs_19["current_outstanding_debt"])), Decimal("40000.00"))

        # On local date 2026-12-20: period billed = 100,000, net collected = 60,000!
        dec20 = self.client.get(
            "/api/reports/financial-summary?date_from=2026-12-20&date_to=2026-12-20",
            headers=self.admin1_h,
        ).json()
        uzs_20 = next(c for c in dec20["currencies"] if c["currency"] == "UZS")
        self.assertEqual(Decimal(str(uzs_20["period_billed"])), Decimal("100000.00"))
        self.assertEqual(Decimal(str(uzs_20["period_net_collected"])), Decimal("60000.00"))

        # Invalid date range rejected (400)
        self.assertEqual(
            self.client.get(
                "/api/reports/financial-summary?date_from=2026-12-21&date_to=2026-12-20",
                headers=self.admin1_h,
            ).status_code,
            400,
        )

        # RBAC: RECEPTIONIST and PATIENT forbidden (403) on all report & export endpoints
        for endpoint in (
            "/api/reports/financial-summary",
            "/api/reports/department-financials",
            "/api/reports/payment-methods",
            "/api/reports/top-services",
            "/api/reports/debtors",
            "/api/reports/export/financial-summary",
        ):
            self.assertEqual(self.client.get(endpoint, headers=self.rec1_h).status_code, 403)
            self.assertEqual(self.client.get(endpoint, headers=self.p1_h).status_code, 403)

        # Cross-clinic isolation: Clinic 2 Admin sees empty summary and gets 404 on Clinic 1 dept
        c2_sum = self.client.get("/api/reports/financial-summary", headers=self.admin2_h).json()
        self.assertEqual(c2_sum["currencies"], [])
        self.assertEqual(
            self.client.get(
                f"/api/reports/financial-summary?specialization_id={self.spec1_therapy_id}",
                headers=self.admin2_h,
            ).status_code,
            404,
        )
