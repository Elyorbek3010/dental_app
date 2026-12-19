export type PaymentMethod = 'CASH' | 'CARD' | 'TRANSFER';

export type PaymentStatus =
  | 'ACTIVE'
  | 'PARTIALLY_REFUNDED'
  | 'REFUNDED'
  | 'VOIDED'
  | 'CORRECTED';

export type BalanceStatus = 'NO_CHARGES' | 'UNPAID' | 'PARTIAL' | 'PAID';

export interface PaymentEventItem {
  id: number;
  clinic_id: number;
  visit_id: number;
  payment_id: number;
  event_type: 'VOID' | 'REFUND' | 'CORRECTION';
  amount: string | number;
  currency: string;
  reason: string;
  acted_by_user_id: number;
  acted_by_name: string | null;
  replacement_payment_id: number | null;
  created_at: string;
}

export interface PaymentItem {
  id: number;
  clinic_id: number;
  visit_id: number;
  amount: string | number;
  currency: string;
  payment_method: PaymentMethod;
  reference_number: string | null;
  notes: string | null;
  received_by_user_id: number;
  received_by_name: string | null;
  received_at: string;
  created_at: string;
  status: PaymentStatus;
  refunded_amount: string | number;
  net_amount: string | number;
  refundable_amount: string | number;
  events: PaymentEventItem[];
}

export interface CurrencyBalance {
  currency: string;
  billed: string | number;
  gross_paid: string | number;
  voided_amount: string | number;
  refunded_amount: string | number;
  net_paid: string | number;
  outstanding_debt: string | number;
  payment_status: BalanceStatus;
}

export interface VisitFinancialSummary {
  visit_id: number;
  clinic_id: number;
  balances: CurrencyBalance[];
  payments: PaymentItem[];
}

export interface PatientFinancialSummary {
  patient_id: number;
  clinic_id: number;
  balances: CurrencyBalance[];
}

export interface RecordPaymentPayload {
  amount: string;
  currency: string;
  payment_method: PaymentMethod;
  reference_number?: string | null;
  notes?: string | null;
  idempotency_key?: string | null;
}

export interface VoidPaymentPayload {
  reason: string;
}

export interface RefundPaymentPayload {
  amount: string;
  reason: string;
}

export interface CorrectPaymentPayload {
  amount: string;
  payment_method: PaymentMethod;
  currency?: string;
  reference_number?: string | null;
  notes?: string | null;
  reason: string;
}
