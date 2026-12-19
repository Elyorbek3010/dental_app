import { API_BASE_URL, apiClient, getStoredAccessToken } from './client';
import type {
  ClinicFinancialSummaryReport,
  DebtorsReport,
  DepartmentFinancialsReport,
  PaymentMethodsReport,
  TopServicesReport,
  TopServicesSortBy,
} from '../types/reports';

export interface ReportFilterParams {
  date_from?: string;
  date_to?: string;
  specialization_id?: number;
  currency?: string;
}

function buildParams(filters: object): string {
  const params = new URLSearchParams();
  Object.entries(filters).forEach(([k, v]) => {
    if (v !== undefined && v !== null && String(v).trim() !== '') {
      params.set(k, String(v).trim());
    }
  });
  const qs = params.toString();
  return qs ? `?${qs}` : '';
}

export async function getFinancialSummaryReportApi(
  filters: ReportFilterParams = {}
): Promise<ClinicFinancialSummaryReport> {
  return apiClient<ClinicFinancialSummaryReport>(
    `/api/reports/financial-summary${buildParams(filters)}`
  );
}

export async function getPaymentMethodsReportApi(
  filters: ReportFilterParams = {}
): Promise<PaymentMethodsReport> {
  return apiClient<PaymentMethodsReport>(
    `/api/reports/payment-methods${buildParams(filters)}`
  );
}

export async function getDepartmentFinancialsReportApi(
  filters: ReportFilterParams = {}
): Promise<DepartmentFinancialsReport> {
  return apiClient<DepartmentFinancialsReport>(
    `/api/reports/department-financials${buildParams(filters)}`
  );
}

export async function getTopServicesReportApi(
  filters: ReportFilterParams & { sort_by?: TopServicesSortBy; limit?: number } = {}
): Promise<TopServicesReport> {
  return apiClient<TopServicesReport>(`/api/reports/top-services${buildParams(filters)}`);
}

export async function getDebtorsReportApi(
  filters: ReportFilterParams & { q?: string; limit?: number; offset?: number } = {}
): Promise<DebtorsReport> {
  return apiClient<DebtorsReport>(`/api/reports/debtors${buildParams(filters)}`);
}

export async function downloadReportCsvApi(
  reportType: 'financial-summary' | 'department-financials' | 'top-services' | 'debtors',
  filters: ReportFilterParams & { sort_by?: TopServicesSortBy; q?: string } = {}
): Promise<void> {
  const token = getStoredAccessToken();
  const lang = localStorage.getItem('dental_reception_lang') || 'uz';
  const url = `${API_BASE_URL}/api/reports/export/${reportType}${buildParams(filters)}`;
  const res = await fetch(url, {
    method: 'GET',
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      'Accept-Language': lang,
    },
  });
  if (!res.ok) {
    throw new Error(`CSV export failed (${res.status})`);
  }
  const blob = await res.blob();
  const objectUrl = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = objectUrl;
  a.download = `${reportType}.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(objectUrl);
}
