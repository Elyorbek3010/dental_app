import type { CurrencyBalance } from './payments';

export interface VisitServiceLine {
  id: number;
  visit_id: number;
  clinic_id: number;
  specialization_id: number;
  service_id: number;
  service_name: string;
  unit_price: string | number;
  currency: string;
  quantity: number;
  total_price: string | number;
  tooth_number: string | null;
  created_at: string;
  is_voided: boolean;
  voided_at: string | null;
  voided_by_user_id: number | null;
  voided_by_name: string | null;
  void_reason: string | null;
}

export interface VisitDetail {
  id: number;
  clinic_id: number;
  patient_id: number;
  patient_name: string;
  patient_phone: string | null;
  doctor_id: number;
  doctor_name: string;
  specialization_id: number;
  specialization_name: string | null;
  queue_ticket_id: number | null;
  ticket_number: number | null;
  visit_date: string;
  diagnosis: string | null;
  notes: string | null;
  created_by_user_id: number;
  created_at: string;
  updated_at: string;
  services: VisitServiceLine[];
  services_count: number;
  services_total: string | number;
  currency: string;
  financial_balances?: CurrencyBalance[];
}

export interface VisitListResponse {
  items: VisitDetail[];
  total: number;
  limit: number;
  offset: number;
}

export interface ClinicPatientSummary {
  id: number;
  full_name: string;
  phone: string;
  created_at: string;
  visit_count: number;
  last_visit_date: string | null;
}

export interface PatientCardResponse {
  patient: ClinicPatientSummary;
  total_visits: number;
  financial_balances?: CurrencyBalance[];
  visits: VisitDetail[];
}

export interface EligibleQueueTicket {
  ticket_id: number;
  ticket_number: number;
  status: string;
  queue_date: string;
  doctor_id: number;
  doctor_name: string;
  specialization_id: number;
  specialization_name: string | null;
  patient_id: number;
  patient_name: string;
  patient_phone: string | null;
}

export interface AddVisitServicePayload {
  service_id: number;
  quantity: number;
  tooth_number?: string | null;
}

export interface VoidVisitServicePayload {
  reason: string;
}

export interface CreateVisitPayload {
  patient_id: number;
  doctor_id: number;
  queue_ticket_id?: number | null;
  visit_date?: string | null;
  diagnosis?: string | null;
  notes?: string | null;
  services?: AddVisitServicePayload[];
}

export interface UpdateVisitPayload {
  visit_date?: string;
  diagnosis?: string | null;
  notes?: string | null;
}

export interface CreateClinicPatientPayload {
  full_name: string;
  phone: string;
}
