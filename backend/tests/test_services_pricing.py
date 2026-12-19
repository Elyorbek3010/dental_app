from decimal import Decimal
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.core.security import create_access_token
from app.main import app
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.service import Service
from app.models.specialization import Specialization
from app.models.user import User, UserRole
from tests.test_db import TestSessionLocal, clean_test_database


class ServicesAndPricingTest(unittest.TestCase):
    def setUp(self) -> None:
        clean_test_database()
        self.client = TestClient(app)

        with TestSessionLocal() as db:
            self.clinic1 = Clinic(name="Clinic One", smart_call_timeout_seconds=120)
            self.clinic2 = Clinic(name="Clinic Two", smart_call_timeout_seconds=120)
            db.add_all([self.clinic1, self.clinic2])
            db.flush()

            self.spec1a = Specialization(
                clinic_id=self.clinic1.id,
                name_uz="Terapiya",
                name_ru="Терапия",
                name_en="Therapy",
            )
            self.spec1b = Specialization(
                clinic_id=self.clinic1.id,
                name_uz="Ortodontiya",
                name_ru="Ортодонтия",
                name_en="Orthodontics",
            )
            self.spec2 = Specialization(
                clinic_id=self.clinic2.id,
                name_uz="Jarrohlik",
                name_ru="Хирургия",
                name_en="Surgery",
            )
            db.add_all([self.spec1a, self.spec1b, self.spec2])
            db.flush()

            self.doc1 = Doctor(
                clinic_id=self.clinic1.id,
                specialization_id=self.spec1a.id,
                full_name="Dr. V1 Preserved",
                room_number="101",
                is_active=True,
            )
            db.add(self.doc1)
            db.flush()

            self.admin1 = User(
                clinic_id=self.clinic1.id,
                full_name="Admin One",
                phone="+998901010001",
                hashed_password="x",
                role=UserRole.ADMIN,
                is_active=True,
            )
            self.admin2 = User(
                clinic_id=self.clinic2.id,
                full_name="Admin Two",
                phone="+998901010002",
                hashed_password="x",
                role=UserRole.ADMIN,
                is_active=True,
            )
            self.rec1 = User(
                clinic_id=self.clinic1.id,
                full_name="Reception One",
                phone="+998901010003",
                hashed_password="x",
                role=UserRole.RECEPTIONIST,
                is_active=True,
            )
            self.rec2 = User(
                clinic_id=self.clinic2.id,
                full_name="Reception Two",
                phone="+998901010004",
                hashed_password="x",
                role=UserRole.RECEPTIONIST,
                is_active=True,
            )
            self.patient = User(
                clinic_id=None,
                full_name="Patient One",
                phone="+998901010005",
                hashed_password="x",
                role=UserRole.PATIENT,
                is_active=True,
            )
            db.add_all([self.admin1, self.admin2, self.rec1, self.rec2, self.patient])
            db.commit()

            self.clinic1_id = self.clinic1.id
            self.clinic2_id = self.clinic2.id
            self.spec1a_id = self.spec1a.id
            self.spec1b_id = self.spec1b.id
            self.spec2_id = self.spec2.id
            self.doc1_id = self.doc1.id

            self.admin1_h = {"Authorization": f"Bearer {create_access_token(self.admin1.id)}"}
            self.admin2_h = {"Authorization": f"Bearer {create_access_token(self.admin2.id)}"}
            self.rec1_h = {"Authorization": f"Bearer {create_access_token(self.rec1.id)}"}
            self.rec2_h = {"Authorization": f"Bearer {create_access_token(self.rec2.id)}"}
            self.patient_h = {"Authorization": f"Bearer {create_access_token(self.patient.id)}"}

    def tearDown(self) -> None:
        clean_test_database()

    def test_admin_crud_decimal_price_and_soft_activation(self) -> None:
        # Create service with exact Decimal price & default UZS currency
        create_res = self.client.post(
            "/api/admin/services",
            json={
                "specialization_id": self.spec1a_id,
                "name": "  Tish plombalash  ",
                "description": "Kompozit plomba",
                "price": "150000.50",
            },
            headers=self.admin1_h,
        )
        self.assertEqual(create_res.status_code, 201)
        svc = create_res.json()
        self.assertEqual(svc["clinic_id"], self.clinic1_id)
        self.assertEqual(svc["specialization_id"], self.spec1a_id)
        self.assertEqual(svc["name"], "Tish plombalash")
        self.assertEqual(svc["description"], "Kompozit plomba")
        self.assertEqual(Decimal(str(svc["price"])), Decimal("150000.50"))
        self.assertEqual(svc["currency"], "UZS")
        self.assertTrue(svc["is_active"])
        self.assertEqual(svc["specialization_name"], "Terapiya")

        # Duplicate name in same clinic + specialization rejected (case-insensitive)
        dup_res = self.client.post(
            "/api/admin/services",
            json={
                "specialization_id": self.spec1a_id,
                "name": "tish plombalash",
                "price": "160000",
            },
            headers=self.admin1_h,
        )
        self.assertEqual(dup_res.status_code, 409)

        # Same name in DIFFERENT department of same clinic is allowed
        other_dept_res = self.client.post(
            "/api/admin/services",
            json={
                "specialization_id": self.spec1b_id,
                "name": "Tish plombalash",
                "price": "200000",
            },
            headers=self.admin1_h,
        )
        self.assertEqual(other_dept_res.status_code, 201)

        # View service detail in Russian localization
        detail_res = self.client.get(
            f"/api/admin/services/{svc['id']}",
            headers={**self.admin1_h, "Accept-Language": "ru"},
        )
        self.assertEqual(detail_res.status_code, 200)
        self.assertEqual(detail_res.json()["specialization_name"], "Терапия")

        # Update name, description, and price
        upd_res = self.client.patch(
            f"/api/admin/services/{svc['id']}",
            json={
                "name": "Tish plombalash (Premium)",
                "description": None,
                "price": "180000.00",
            },
            headers=self.admin1_h,
        )
        self.assertEqual(upd_res.status_code, 200)
        self.assertEqual(upd_res.json()["name"], "Tish plombalash (Premium)")
        self.assertIsNone(upd_res.json()["description"])
        self.assertEqual(Decimal(str(upd_res.json()["price"])), Decimal("180000.00"))

        # Soft deactivate -> record still exists in DB for historical references
        deact_res = self.client.patch(
            f"/api/admin/services/{svc['id']}/deactivate",
            headers=self.admin1_h,
        )
        self.assertEqual(deact_res.status_code, 200)
        self.assertFalse(deact_res.json()["is_active"])

        with TestSessionLocal() as db:
            db_svc = db.scalar(select(Service).where(Service.id == svc["id"]))
            self.assertIsNotNone(db_svc)
            self.assertFalse(db_svc.is_active)
            self.assertEqual(db_svc.price, Decimal("180000.00"))

        # Physical DELETE endpoint does not exist (405)
        del_res = self.client.delete(
            f"/api/admin/services/{svc['id']}",
            headers=self.admin1_h,
        )
        self.assertEqual(del_res.status_code, 405)

        # Reactivate
        act_res = self.client.patch(
            f"/api/admin/services/{svc['id']}/activate",
            headers=self.admin1_h,
        )
        self.assertEqual(act_res.status_code, 200)
        self.assertTrue(act_res.json()["is_active"])

    def test_receptionist_read_only_active_services_and_filtering(self) -> None:
        s1 = self.client.post(
            "/api/admin/services",
            json={"specialization_id": self.spec1a_id, "name": "Cleaning", "price": "120000"},
            headers=self.admin1_h,
        ).json()
        s2 = self.client.post(
            "/api/admin/services",
            json={"specialization_id": self.spec1b_id, "name": "Braces Adjust", "price": "350000"},
            headers=self.admin1_h,
        ).json()
        s_inactive = self.client.post(
            "/api/admin/services",
            json={"specialization_id": self.spec1a_id, "name": "Old Whitening", "price": "90000", "is_active": False},
            headers=self.admin1_h,
        ).json()

        # Receptionist sees ONLY active services in their clinic
        list_res = self.client.get("/api/services", headers=self.rec1_h)
        self.assertEqual(list_res.status_code, 200)
        ids = {row["id"] for row in list_res.json()}
        self.assertEqual(ids, {s1["id"], s2["id"]})
        self.assertNotIn(s_inactive["id"], ids)

        # Filter by specialization
        dept_res = self.client.get(
            f"/api/services?specialization_id={self.spec1b_id}",
            headers=self.rec1_h,
        )
        self.assertEqual(dept_res.status_code, 200)
        self.assertEqual([r["id"] for r in dept_res.json()], [s2["id"]])

        # Search by name
        search_res = self.client.get("/api/services?q=clean", headers=self.rec1_h)
        self.assertEqual(search_res.status_code, 200)
        self.assertEqual([r["id"] for r in search_res.json()], [s1["id"]])

        # Detail allowed for active service, 404 for deactivated service
        self.assertEqual(
            self.client.get(f"/api/services/{s1['id']}", headers=self.rec1_h).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(f"/api/services/{s_inactive['id']}", headers=self.rec1_h).status_code,
            404,
        )

        # Receptionist CANNOT manage services via admin routes (403)
        self.assertEqual(
            self.client.post(
                "/api/admin/services",
                json={"specialization_id": self.spec1a_id, "name": "Illegal", "price": "1000"},
                headers=self.rec1_h,
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/admin/services/{s1['id']}/deactivate",
                headers=self.rec1_h,
            ).status_code,
            403,
        )

    def test_patient_blocked_and_cross_clinic_isolation_enforced(self) -> None:
        s1 = self.client.post(
            "/api/admin/services",
            json={"specialization_id": self.spec1a_id, "name": "Clinic1 Service", "price": "100000"},
            headers=self.admin1_h,
        ).json()
        s2 = self.client.post(
            "/api/admin/services",
            json={"specialization_id": self.spec2_id, "name": "Clinic2 Service", "price": "250000"},
            headers=self.admin2_h,
        ).json()

        # Patient cannot access admin or staff service endpoints
        self.assertEqual(self.client.get("/api/admin/services", headers=self.patient_h).status_code, 403)
        self.assertEqual(self.client.get("/api/services", headers=self.patient_h).status_code, 403)

        # Cross-clinic specialization reference rejected on create & update
        self.assertEqual(
            self.client.post(
                "/api/admin/services",
                json={"specialization_id": self.spec2_id, "name": "Cross Spec", "price": "50000"},
                headers=self.admin1_h,
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/admin/services/{s1['id']}",
                json={"specialization_id": self.spec2_id},
                headers=self.admin1_h,
            ).status_code,
            404,
        )

        # Clinic 2 admin cannot read, edit, activate, or deactivate Clinic 1's service
        self.assertEqual(self.client.get(f"/api/admin/services/{s1['id']}", headers=self.admin2_h).status_code, 404)
        self.assertEqual(
            self.client.patch(
                f"/api/admin/services/{s1['id']}",
                json={"price": "1"},
                headers=self.admin2_h,
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.patch(f"/api/admin/services/{s1['id']}/deactivate", headers=self.admin2_h).status_code,
            404,
        )

        # Clinic 1 receptionist cannot see Clinic 2's services or filter by Clinic 2's specialization
        rec1_list = self.client.get("/api/services", headers=self.rec1_h).json()
        self.assertEqual([r["id"] for r in rec1_list], [s1["id"]])
        self.assertEqual(self.client.get(f"/api/services/{s2['id']}", headers=self.rec1_h).status_code, 404)
        self.assertEqual(
            self.client.get(f"/api/services?specialization_id={self.spec2_id}", headers=self.rec1_h).status_code,
            404,
        )

    def test_invalid_prices_names_and_currencies_rejected_and_v1_queue_preserved(self) -> None:
        invalid_payloads = [
            {"specialization_id": self.spec1a_id, "name": "   ", "price": "10000"},
            {"specialization_id": self.spec1a_id, "name": "Negative", "price": "-1"},
            {"specialization_id": self.spec1a_id, "name": "TooManyDecimals", "price": "10.123"},
            {"specialization_id": self.spec1a_id, "name": "BadCurrency", "price": "10000", "currency": "BTC"},
        ]
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                res = self.client.post("/api/admin/services", json=payload, headers=self.admin1_h)
                self.assertEqual(res.status_code, 422)

        # Zero price is allowed (e.g. free initial consultation)
        free_res = self.client.post(
            "/api/admin/services",
            json={"specialization_id": self.spec1a_id, "name": "Bepul konsultatsiya", "price": "0"},
            headers=self.admin1_h,
        )
        self.assertEqual(free_res.status_code, 201)
        self.assertEqual(Decimal(str(free_res.json()["price"])), Decimal("0.00"))

        # Existing v1 queue flow continues working unchanged
        q = self.client.post("/api/queues/open", json={"doctor_id": self.doc1_id}, headers=self.rec1_h)
        self.assertEqual(q.status_code, 201)
        t = self.client.post(f"/api/queues/{q.json()['id']}/join", headers=self.patient_h)
        self.assertEqual(t.status_code, 201)

    def test_db_level_composite_fk_blocks_cross_clinic_specialization_insert(self) -> None:
        # 1. Direct SQL bypassing API: Clinic 1 + Clinic 2's specialization must be rejected by PostgreSQL
        with TestSessionLocal() as db:
            with self.assertRaises(IntegrityError) as ctx:
                db.execute(
                    text(
                        "INSERT INTO services (clinic_id, specialization_id, name, price, currency, is_active) "
                        "VALUES (:clinic_id, :spec_id, :name, :price, 'UZS', true)"
                    ),
                    {
                        "clinic_id": self.clinic1_id,
                        "spec_id": self.spec2_id,
                        "name": "Cross Clinic Raw SQL Service",
                        "price": Decimal("100000.00"),
                    },
                )
                db.commit()
            db.rollback()
            self.assertIn("fk_services_specialization_clinic", str(ctx.exception))

        # 2. Direct SQLAlchemy ORM insert bypassing API must also be rejected by PostgreSQL
        with TestSessionLocal() as db:
            bad_service = Service(
                clinic_id=self.clinic1_id,
                specialization_id=self.spec2_id,
                name="Cross Clinic ORM Service",
                price=Decimal("100000.00"),
                currency="UZS",
                is_active=True,
            )
            db.add(bad_service)
            with self.assertRaises(IntegrityError) as ctx:
                db.commit()
            db.rollback()
            self.assertIn("fk_services_specialization_clinic", str(ctx.exception))

        # 3. Valid same-clinic direct insert succeeds
        with TestSessionLocal() as db:
            valid_service = Service(
                clinic_id=self.clinic1_id,
                specialization_id=self.spec1a_id,
                name="Valid Same Clinic Direct Service",
                price=Decimal("125000.00"),
                currency="UZS",
                is_active=True,
            )
            db.add(valid_service)
            db.commit()
            db.refresh(valid_service)
            self.assertIsNotNone(valid_service.id)
            self.assertEqual(valid_service.clinic_id, self.clinic1_id)
            self.assertEqual(valid_service.specialization_id, self.spec1a_id)
