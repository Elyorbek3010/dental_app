from datetime import date
from decimal import Decimal
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.security import create_access_token
from app.main import app
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.service import Service
from app.models.specialization import Specialization
from app.models.user import User, UserRole
from app.models.visit import Visit, VisitService
from tests.test_db import TestSessionLocal, clean_test_database


class VisitsAndPatientCardTest(unittest.TestCase):
    def setUp(self) -> None:
        clean_test_database()
        self.client = TestClient(app)

        with TestSessionLocal() as db:
            self.clinic1 = Clinic(name="Clinic One", smart_call_timeout_seconds=120)
            self.clinic2 = Clinic(name="Clinic Two", smart_call_timeout_seconds=120)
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
                full_name="Dr. Therapy One",
                room_number="101",
                is_active=True,
            )
            self.doc1_ortho = Doctor(
                clinic_id=self.clinic1.id,
                specialization_id=self.spec1_ortho.id,
                full_name="Dr. Ortho One",
                room_number="102",
                is_active=True,
            )
            self.doc2_surgery = Doctor(
                clinic_id=self.clinic2.id,
                specialization_id=self.spec2_surgery.id,
                full_name="Dr. Surgery Two",
                room_number="201",
                is_active=True,
            )
            db.add_all([self.doc1_therapy, self.doc1_ortho, self.doc2_surgery])
            db.flush()

            self.svc1_therapy = Service(
                clinic_id=self.clinic1.id,
                specialization_id=self.spec1_therapy.id,
                name="Dental Cleaning",
                price=Decimal("150000.50"),
                currency="UZS",
                is_active=True,
            )
            self.svc1_ortho = Service(
                clinic_id=self.clinic1.id,
                specialization_id=self.spec1_ortho.id,
                name="Braces Adjustment",
                price=Decimal("300000.00"),
                currency="UZS",
                is_active=True,
            )
            self.svc1_inactive = Service(
                clinic_id=self.clinic1.id,
                specialization_id=self.spec1_therapy.id,
                name="Legacy Filling",
                price=Decimal("90000.00"),
                currency="UZS",
                is_active=False,
            )
            self.svc2_surgery = Service(
                clinic_id=self.clinic2.id,
                specialization_id=self.spec2_surgery.id,
                name="Tooth Extraction",
                price=Decimal("250000.00"),
                currency="UZS",
                is_active=True,
            )
            db.add_all(
                [self.svc1_therapy, self.svc1_ortho, self.svc1_inactive, self.svc2_surgery]
            )
            db.flush()

            self.admin1 = User(
                clinic_id=self.clinic1.id,
                full_name="Admin One",
                phone="+998902000001",
                hashed_password="x",
                role=UserRole.ADMIN,
                is_active=True,
            )
            self.admin2 = User(
                clinic_id=self.clinic2.id,
                full_name="Admin Two",
                phone="+998902000002",
                hashed_password="x",
                role=UserRole.ADMIN,
                is_active=True,
            )
            self.rec1 = User(
                clinic_id=self.clinic1.id,
                full_name="Reception One",
                phone="+998902000003",
                hashed_password="x",
                role=UserRole.RECEPTIONIST,
                is_active=True,
            )
            self.rec2 = User(
                clinic_id=self.clinic2.id,
                full_name="Reception Two",
                phone="+998902000004",
                hashed_password="x",
                role=UserRole.RECEPTIONIST,
                is_active=True,
            )
            self.patient_c1 = User(
                clinic_id=self.clinic1.id,
                full_name="Clinic1 Patient",
                phone="+998902000011",
                hashed_password="x",
                role=UserRole.PATIENT,
                is_active=True,
            )
            self.patient_c2 = User(
                clinic_id=self.clinic2.id,
                full_name="Clinic2 Patient",
                phone="+998902000012",
                hashed_password="x",
                role=UserRole.PATIENT,
                is_active=True,
            )
            self.patient_mobile = User(
                clinic_id=None,
                full_name="Mobile Patient",
                phone="+998902000013",
                hashed_password="x",
                role=UserRole.PATIENT,
                is_active=True,
            )
            db.add_all(
                [
                    self.admin1,
                    self.admin2,
                    self.rec1,
                    self.rec2,
                    self.patient_c1,
                    self.patient_c2,
                    self.patient_mobile,
                ]
            )
            db.commit()

            self.clinic1_id = self.clinic1.id
            self.clinic2_id = self.clinic2.id
            self.spec1_therapy_id = self.spec1_therapy.id
            self.spec1_ortho_id = self.spec1_ortho.id
            self.spec2_surgery_id = self.spec2_surgery.id
            self.doc1_therapy_id = self.doc1_therapy.id
            self.doc1_ortho_id = self.doc1_ortho.id
            self.doc2_surgery_id = self.doc2_surgery.id
            self.svc1_therapy_id = self.svc1_therapy.id
            self.svc1_ortho_id = self.svc1_ortho.id
            self.svc1_inactive_id = self.svc1_inactive.id
            self.svc2_surgery_id = self.svc2_surgery.id
            self.patient_c1_id = self.patient_c1.id
            self.patient_c2_id = self.patient_c2.id
            self.patient_mobile_id = self.patient_mobile.id

            self.admin1_h = {"Authorization": f"Bearer {create_access_token(self.admin1.id)}"}
            self.admin2_h = {"Authorization": f"Bearer {create_access_token(self.admin2.id)}"}
            self.rec1_h = {"Authorization": f"Bearer {create_access_token(self.rec1.id)}"}
            self.rec2_h = {"Authorization": f"Bearer {create_access_token(self.rec2.id)}"}
            self.patient_h = {
                "Authorization": f"Bearer {create_access_token(self.patient_mobile.id)}"
            }

    def tearDown(self) -> None:
        clean_test_database()

    def test_direct_visit_snapshot_preservation_and_patient_card(self) -> None:
        # Reception creates a direct visit (no queue ticket) with an initial performed service
        res = self.client.post(
            "/api/visits",
            json={
                "patient_id": self.patient_c1_id,
                "doctor_id": self.doc1_therapy_id,
                "visit_date": "2026-12-19",
                "diagnosis": "Initial caries",
                "notes": "Cleaned upper right molar",
                "services": [
                    {
                        "service_id": self.svc1_therapy_id,
                        "quantity": 2,
                        "tooth_number": "16",
                    }
                ],
            },
            headers=self.rec1_h,
        )
        self.assertEqual(res.status_code, 201, res.text)
        visit = res.json()
        self.assertEqual(visit["clinic_id"], self.clinic1_id)
        self.assertEqual(visit["specialization_id"], self.spec1_therapy_id)
        self.assertIsNone(visit["queue_ticket_id"])
        self.assertEqual(visit["services_count"], 1)
        self.assertEqual(Decimal(str(visit["services_total"])), Decimal("300001.00"))
        line = visit["services"][0]
        self.assertEqual(line["service_name"], "Dental Cleaning")
        self.assertEqual(Decimal(str(line["unit_price"])), Decimal("150000.50"))
        self.assertEqual(line["quantity"], 2)
        self.assertEqual(Decimal(str(line["total_price"])), Decimal("300001.00"))
        self.assertEqual(line["tooth_number"], "16")

        # Admin renames, reprices, and deactivates the catalog service
        upd = self.client.patch(
            f"/api/admin/services/{self.svc1_therapy_id}",
            json={"name": "Premium Cleaning v2", "price": "220000.00"},
            headers=self.admin1_h,
        )
        self.assertEqual(upd.status_code, 200)
        deact = self.client.patch(
            f"/api/admin/services/{self.svc1_therapy_id}/deactivate",
            headers=self.admin1_h,
        )
        self.assertEqual(deact.status_code, 200)

        # Historical visit snapshot MUST remain unchanged
        detail = self.client.get(f"/api/visits/{visit['id']}", headers=self.rec1_h).json()
        hist_line = detail["services"][0]
        self.assertEqual(hist_line["service_name"], "Dental Cleaning")
        self.assertEqual(Decimal(str(hist_line["unit_price"])), Decimal("150000.50"))
        self.assertEqual(Decimal(str(hist_line["total_price"])), Decimal("300001.00"))

        # Deactivated service cannot be newly added to the visit
        add_deact = self.client.post(
            f"/api/visits/{visit['id']}/services",
            json={"service_id": self.svc1_therapy_id, "quantity": 1},
            headers=self.rec1_h,
        )
        self.assertEqual(add_deact.status_code, 400)

        # Update permitted visit fields
        patch_res = self.client.patch(
            f"/api/visits/{visit['id']}",
            json={"diagnosis": "Updated diagnosis", "notes": "Follow-up in 6 months"},
            headers=self.admin1_h,
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.json()["diagnosis"], "Updated diagnosis")

        # Patient Card returns chronological history with historical snapshot intact
        card_res = self.client.get(
            f"/api/patients/{self.patient_c1_id}/card",
            headers=self.rec1_h,
        )
        self.assertEqual(card_res.status_code, 200)
        card = card_res.json()
        self.assertEqual(card["total_visits"], 1)
        self.assertEqual(card["visits"][0]["id"], visit["id"])
        self.assertEqual(card["visits"][0]["services"][0]["service_name"], "Dental Cleaning")

    def test_queue_linked_visit_consistency_and_duplicate_protection(self) -> None:
        # Open v1 queue and have mobile patient join
        q_res = self.client.post(
            "/api/queues/open",
            json={"doctor_id": self.doc1_therapy_id},
            headers=self.rec1_h,
        )
        self.assertEqual(q_res.status_code, 201)
        queue_id = q_res.json()["id"]

        t_res = self.client.post(
            f"/api/queues/{queue_id}/join",
            headers=self.patient_h,
        )
        self.assertEqual(t_res.status_code, 201)
        ticket_id = t_res.json()["id"]

        # Ticket appears in eligible-tickets
        elig = self.client.get("/api/visits/eligible-tickets", headers=self.rec1_h).json()
        self.assertIn(ticket_id, [item["ticket_id"] for item in elig])

        # Wrong patient rejected (400)
        bad_patient = self.client.post(
            "/api/visits",
            json={
                "patient_id": self.patient_c1_id,
                "doctor_id": self.doc1_therapy_id,
                "queue_ticket_id": ticket_id,
            },
            headers=self.rec1_h,
        )
        self.assertEqual(bad_patient.status_code, 400)

        # Wrong doctor rejected (400)
        bad_doctor = self.client.post(
            "/api/visits",
            json={
                "patient_id": self.patient_mobile_id,
                "doctor_id": self.doc1_ortho_id,
                "queue_ticket_id": ticket_id,
            },
            headers=self.rec1_h,
        )
        self.assertEqual(bad_doctor.status_code, 400)

        # Valid queue-linked visit succeeds
        ok = self.client.post(
            "/api/visits",
            json={
                "patient_id": self.patient_mobile_id,
                "doctor_id": self.doc1_therapy_id,
                "queue_ticket_id": ticket_id,
            },
            headers=self.rec1_h,
        )
        self.assertEqual(ok.status_code, 201, ok.text)
        self.assertEqual(ok.json()["queue_ticket_id"], ticket_id)

        # Duplicate visit for same queue ticket rejected (409)
        dup = self.client.post(
            "/api/visits",
            json={
                "patient_id": self.patient_mobile_id,
                "doctor_id": self.doc1_therapy_id,
                "queue_ticket_id": ticket_id,
            },
            headers=self.rec1_h,
        )
        self.assertEqual(dup.status_code, 409)

        # Ticket no longer appears in eligible-tickets
        elig_after = self.client.get("/api/visits/eligible-tickets", headers=self.rec1_h).json()
        self.assertNotIn(ticket_id, [item["ticket_id"] for item in elig_after])

    def test_cross_clinic_and_cross_department_isolation_and_rbac(self) -> None:
        # Clinic 1 cannot create visit with Clinic 2's patient or doctor
        self.assertEqual(
            self.client.post(
                "/api/visits",
                json={"patient_id": self.patient_c2_id, "doctor_id": self.doc1_therapy_id},
                headers=self.rec1_h,
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                "/api/visits",
                json={"patient_id": self.patient_c1_id, "doctor_id": self.doc2_surgery_id},
                headers=self.rec1_h,
            ).status_code,
            404,
        )

        # Create valid visit in Clinic 1 (Therapy) and Clinic 2 (Surgery) for mobile patient
        v1 = self.client.post(
            "/api/visits",
            json={"patient_id": self.patient_mobile_id, "doctor_id": self.doc1_therapy_id},
            headers=self.rec1_h,
        ).json()
        v2 = self.client.post(
            "/api/visits",
            json={"patient_id": self.patient_mobile_id, "doctor_id": self.doc2_surgery_id},
            headers=self.rec2_h,
        ).json()

        # Cross-department service in same clinic rejected (400)
        self.assertEqual(
            self.client.post(
                f"/api/visits/{v1['id']}/services",
                json={"service_id": self.svc1_ortho_id, "quantity": 1},
                headers=self.rec1_h,
            ).status_code,
            400,
        )
        # Cross-clinic service rejected (404)
        self.assertEqual(
            self.client.post(
                f"/api/visits/{v1['id']}/services",
                json={"service_id": self.svc2_surgery_id, "quantity": 1},
                headers=self.rec1_h,
            ).status_code,
            404,
        )
        # Inactive service rejected (400)
        self.assertEqual(
            self.client.post(
                f"/api/visits/{v1['id']}/services",
                json={"service_id": self.svc1_inactive_id, "quantity": 1},
                headers=self.rec1_h,
            ).status_code,
            400,
        )

        # Clinic 2 cannot access Clinic 1's visit or Clinic 1's patient card
        self.assertEqual(
            self.client.get(f"/api/visits/{v1['id']}", headers=self.rec2_h).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(f"/api/patients/{self.patient_c1_id}/card", headers=self.rec2_h).status_code,
            404,
        )

        # Mobile patient's card in Clinic 1 ONLY shows Clinic 1 visits (never leaks Clinic 2's v2)
        c1_card = self.client.get(
            f"/api/patients/{self.patient_mobile_id}/card",
            headers=self.rec1_h,
        ).json()
        self.assertEqual([v["id"] for v in c1_card["visits"]], [v1["id"]])
        self.assertNotIn(v2["id"], [v["id"] for v in c1_card["visits"]])

        # PATIENT role blocked from all staff visit & patient endpoints (403)
        self.assertEqual(self.client.get("/api/visits", headers=self.patient_h).status_code, 403)
        self.assertEqual(self.client.get("/api/patients", headers=self.patient_h).status_code, 403)
        self.assertEqual(
            self.client.get(f"/api/patients/{self.patient_mobile_id}/card", headers=self.patient_h).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/api/visits",
                json={"patient_id": self.patient_mobile_id, "doctor_id": self.doc1_therapy_id},
                headers=self.patient_h,
            ).status_code,
            403,
        )

    def test_fdi_tooth_validation_and_service_line_removal(self) -> None:
        v = self.client.post(
            "/api/visits",
            json={"patient_id": self.patient_c1_id, "doctor_id": self.doc1_therapy_id},
            headers=self.rec1_h,
        ).json()

        # Valid permanent and deciduous FDI codes accepted
        for valid_tooth in ("11", "48", "51", "85"):
            res = self.client.post(
                f"/api/visits/{v['id']}/services",
                json={
                    "service_id": self.svc1_therapy_id,
                    "quantity": 1,
                    "tooth_number": valid_tooth,
                },
                headers=self.rec1_h,
            )
            self.assertEqual(res.status_code, 201, f"Expected valid tooth {valid_tooth}: {res.text}")
            line_id = res.json()["id"]
            del_res = self.client.delete(
                f"/api/visits/{v['id']}/services/{line_id}",
                headers=self.rec1_h,
            )
            self.assertEqual(del_res.status_code, 204)

        # Invalid FDI codes rejected (422)
        for bad_tooth in ("19", "29", "56", "99", "ABC", "0"):
            res = self.client.post(
                f"/api/visits/{v['id']}/services",
                json={
                    "service_id": self.svc1_therapy_id,
                    "quantity": 1,
                    "tooth_number": bad_tooth,
                },
                headers=self.rec1_h,
            )
            self.assertEqual(res.status_code, 422, f"Expected 422 for tooth {bad_tooth}")

    def test_db_level_composite_fks_block_cross_clinic_and_cross_dept_writes(self) -> None:
        # 1. Direct SQL insert into visits with mismatched doctor clinic must fail via fk_visits_doctor_clinic_spec
        with TestSessionLocal() as db:
            with self.assertRaises(IntegrityError) as ctx:
                db.execute(
                    text(
                        "INSERT INTO visits (clinic_id, patient_id, doctor_id, specialization_id, visit_date, created_by_user_id) "
                        "VALUES (:clinic_id, :patient_id, :doctor_id, :spec_id, :vdate, :creator)"
                    ),
                    {
                        "clinic_id": self.clinic1_id,
                        "patient_id": self.patient_c1_id,
                        "doctor_id": self.doc2_surgery_id,
                        "spec_id": self.spec1_therapy_id,
                        "vdate": date(2026, 12, 19),
                        "creator": self.rec1.id,
                    },
                )
                db.commit()
            db.rollback()
            self.assertIn("fk_visits_doctor_clinic_spec", str(ctx.exception))

        # 2. Valid visit created directly, then cross-department service insert must fail via fk_visit_services_service_clinic_spec
        with TestSessionLocal() as db:
            valid_visit = Visit(
                clinic_id=self.clinic1_id,
                patient_id=self.patient_c1_id,
                doctor_id=self.doc1_therapy_id,
                specialization_id=self.spec1_therapy_id,
                visit_date=date(2026, 12, 19),
                created_by_user_id=self.rec1.id,
            )
            db.add(valid_visit)
            db.commit()
            db.refresh(valid_visit)

            bad_line = VisitService(
                visit_id=valid_visit.id,
                clinic_id=self.clinic1_id,
                specialization_id=self.spec1_therapy_id,
                service_id=self.svc1_ortho_id,  # Different department!
                service_name="Braces Adjustment",
                unit_price=Decimal("300000.00"),
                currency="UZS",
                quantity=1,
                total_price=Decimal("300000.00"),
            )
            db.add(bad_line)
            with self.assertRaises(IntegrityError) as ctx:
                db.commit()
            db.rollback()
            self.assertIn("fk_visit_services_service_clinic_spec", str(ctx.exception))
