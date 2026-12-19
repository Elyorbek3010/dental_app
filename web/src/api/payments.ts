import { apiClient } from './client';
import type {
  CorrectPaymentPayload,
  PatientFinancialSummary,
  PaymentItem,
  RecordPaymentPayload,
  RefundPaymentPayload,
  VisitFinancialSummary,
  VoidPaymentPayload,
} from '../types/payments';

export async function getVisitFinancialSummaryApi(
  visitId: number
): Promise<VisitFinancialSummary> {
  return apiClient<VisitFinancialSummary>(`/api/visits/${visitId}/financial-summary`);
}

export async function recordVisitPaymentApi(
  visitId: number,
  payload: RecordPaymentPayload
): Promise<PaymentItem> {
  return apiClient<PaymentItem>(`/api/visits/${visitId}/payments`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function voidPaymentApi(
  paymentId: number,
  payload: VoidPaymentPayload
): Promise<PaymentItem> {
  return apiClient<PaymentItem>(`/api/payments/${paymentId}/void`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function refundPaymentApi(
  paymentId: number,
  payload: RefundPaymentPayload
): Promise<PaymentItem> {
  return apiClient<PaymentItem>(`/api/payments/${paymentId}/refund`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function correctPaymentApi(
  paymentId: number,
  payload: CorrectPaymentPayload
): Promise<{
  original_payment: PaymentItem;
  replacement_payment: PaymentItem;
}> {
  return apiClient(`/api/payments/${paymentId}/correct`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function getPatientFinancialSummaryApi(
  patientId: number
): Promise<PatientFinancialSummary> {
  return apiClient<PatientFinancialSummary>(`/api/patients/${patientId}/financial-summary`);
}
