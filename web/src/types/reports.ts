export interface ReportPeriodMeta {
  clinic_id: number;
  clinic_timezone: string;
  date_from: string | null;
  date_to: string | null;
  billing_basis: string;
  collection_basis: string;
  debt_basis: string;
}

export interface FinancialCurrencyKPI {
  currency: string;
  period_billed: string | number;
  period_gross_collected: string | number;
  period_voided_amount: string | number;
  period_refunded_amount: string | number;
  period_net_collected: string | number;
  current_outstanding_debt: string | number;
  visits_with_activity: number;
  fully_paid_visits: number;
  partially_paid_visits: number;
  unpaid_visits: number;
  payment_count: number;
  average_payment: string | number;
  refund_count: number;
  void_count: number;
  correction_count: number;
}

export interface ClinicFinancialSummaryReport {
  meta: ReportPeriodMeta;
  currencies: FinancialCurrencyKPI[];
}

export interface PaymentMethodBreakdownItem {
  currency: string;
  payment_method: 'CASH' | 'CARD' | 'TRANSFER';
  gross_collected: string | number;
  voided_amount: string | number;
  refunded_amount: string | number;
  net_collected: string | number;
  payment_count: number;
  average_payment: string | number;
  refund_count: number;
  void_count: number;
  correction_count: number;
}

export interface PaymentMethodsReport {
  meta: ReportPeriodMeta;
  items: PaymentMethodBreakdownItem[];
}

export interface DepartmentCurrencyMetrics {
  currency: string;
  period_billed: string | number;
  period_gross_collected: string | number;
  period_voided_amount: string | number;
  period_refunded_amount: string | number;
  period_net_collected: string | number;
  current_outstanding_debt: string | number;
  payment_methods: PaymentMethodBreakdownItem[];
}

export interface DepartmentFinancialItem {
  specialization_id: number;
  department_name: string;
  visit_count: number;
  patient_count: number;
  active_service_count: number;
  currencies: DepartmentCurrencyMetrics[];
}

export interface DepartmentFinancialsReport {
  meta: ReportPeriodMeta;
  departments: DepartmentFinancialItem[];
}

export type TopServicesSortBy = 'billed' | 'quantity' | 'visits';

export interface TopServiceItem {
  specialization_id: number;
  department_name: string;
  service_name: string;
  currency: string;
  total_quantity: number;
  total_billed: string | number;
  visit_count: number;
}

export interface TopServicesReport {
  meta: ReportPeriodMeta;
  sort_by: TopServicesSortBy;
  items: TopServiceItem[];
}

export interface DebtorItem {
  patient_id: number;
  patient_name: string;
  patient_phone: string | null;
  currency: string;
  billed: string | number;
  net_paid: string | number;
  outstanding_debt: string | number;
  unpaid_visit_count: number;
  departments: string[];
  last_visit_date: string | null;
  last_payment_at: string | null;
}

export interface DebtorsReport {
  meta: ReportPeriodMeta;
  items: DebtorItem[];
  total: number;
  limit: number;
  offset: number;
}
