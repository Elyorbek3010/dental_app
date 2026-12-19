import { apiClient } from './client';
import type {
  AddVisitServicePayload,
  ClinicPatientSummary,
  CreateClinicPatientPayload,
  CreateVisitPayload,
  EligibleQueueTicket,
  PatientCardResponse,
  UpdateVisitPayload,
  VisitDetail,
  VisitListResponse,
  VisitServiceLine,
  VoidVisitServicePayload,
} from '../types/visits';

export interface VisitFilters {
  patient_id?: number;
  doctor_id?: number;
  specialization_id?: number;
  date_from?: string;
  date_to?: string;
  q?: string;
  limit?: number;
  offset?: number;
}

export async function listVisitsApi(filters: VisitFilters = {}): Promise<VisitListResponse> {
  const params = new URLSearchParams();
  if (filters.patient_id) params.set('patient_id', String(filters.patient_id));
  if (filters.doctor_id) params.set('doctor_id', String(filters.doctor_id));
  if (filters.specialization_id) params.set('specialization_id', String(filters.specialization_id));
  if (filters.date_from) params.set('date_from', filters.date_from);
  if (filters.date_to) params.set('date_to', filters.date_to);
  if (filters.q && filters.q.trim()) params.set('q', filters.q.trim());
  if (filters.limit) params.set('limit', String(filters.limit));
  if (filters.offset) params.set('offset', String(filters.offset));
  const qs = params.toString();
  return apiClient<VisitListResponse>(`/api/visits${qs ? `?${qs}` : ''}`);
}

export async function getVisitDetailApi(visitId: number): Promise<VisitDetail> {
  return apiClient<VisitDetail>(`/api/visits/${visitId}`);
}

export async function createVisitApi(payload: CreateVisitPayload): Promise<VisitDetail> {
  return apiClient<VisitDetail>('/api/visits', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateVisitApi(
  visitId: number,
  payload: UpdateVisitPayload
): Promise<VisitDetail> {
  return apiClient<VisitDetail>(`/api/visits/${visitId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export async function addVisitServiceApi(
  visitId: number,
  payload: AddVisitServicePayload
): Promise<VisitServiceLine> {
  return apiClient<VisitServiceLine>(`/api/visits/${visitId}/services`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function voidVisitServiceApi(
  visitId: number,
  lineId: number,
  payload: VoidVisitServicePayload
): Promise<VisitServiceLine> {
  return apiClient<VisitServiceLine>(`/api/visits/${visitId}/services/${lineId}/void`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export async function listEligibleQueueTicketsApi(): Promise<EligibleQueueTicket[]> {
  return apiClient<EligibleQueueTicket[]>('/api/visits/eligible-tickets');
}

export async function listClinicPatientsApi(q?: string): Promise<ClinicPatientSummary[]> {
  const params = new URLSearchParams();
  if (q && q.trim()) params.set('q', q.trim());
  const qs = params.toString();
  return apiClient<ClinicPatientSummary[]>(`/api/patients${qs ? `?${qs}` : ''}`);
}

export async function createClinicPatientApi(
  payload: CreateClinicPatientPayload
): Promise<ClinicPatientSummary> {
  return apiClient<ClinicPatientSummary>('/api/patients', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function getPatientCardApi(patientId: number): Promise<PatientCardResponse> {
  return apiClient<PatientCardResponse>(`/api/patients/${patientId}/card`);
}
