import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Building2,
  Download,
  FileSpreadsheet,
  Info,
  RotateCcw,
  Search,
  TrendingUp,
  Users,
  Wallet,
} from 'lucide-react';
import { listAdminSpecializationsApi } from '../../api/admin';
import {
  downloadReportCsvApi,
  getDebtorsReportApi,
  getDepartmentFinancialsReportApi,
  getFinancialSummaryReportApi,
  getPaymentMethodsReportApi,
  getTopServicesReportApi,
} from '../../api/reports';
import { useI18n } from '../../i18n/useI18n';
import type { AdminSpecialization } from '../../types/admin';
import type {
  ClinicFinancialSummaryReport,
  DebtorsReport,
  DepartmentFinancialsReport,
  PaymentMethodsReport,
  TopServicesReport,
  TopServicesSortBy,
} from '../../types/reports';
import { formatMoney } from '../../utils/formatMoney';
import { AlertBanner } from '../../components/common/AlertBanner';
import { AppButton } from '../../components/common/AppButton';
import { EmptyState } from '../../components/common/EmptyState';
import { LoadingSkeleton } from '../../components/common/LoadingSkeleton';
import { PageHeader } from '../../components/common/PageHeader';

type ReportTab = 'OVERVIEW' | 'DEPARTMENTS' | 'TOP_SERVICES' | 'DEBTORS';
const DEBTORS_PAGE_SIZE = 20;

export const AdminFinancialReportsPage: React.FC = () => {
  const { t, language } = useI18n();

  const [activeTab, setActiveTab] = useState<ReportTab>('OVERVIEW');
  const [specializations, setSpecializations] = useState<AdminSpecialization[]>([]);

  // Filters
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [selectedSpecId, setSelectedSpecId] = useState('ALL');
  const [selectedCurrency, setSelectedCurrency] = useState('ALL');
  const [topSortBy, setTopSortBy] = useState<TopServicesSortBy>('billed');
  const [debtorSearch, setDebtorSearch] = useState('');
  const [debtorOffset, setDebtorOffset] = useState(0);

  // Report data
  const [summary, setSummary] = useState<ClinicFinancialSummaryReport | null>(null);
  const [paymentMethods, setPaymentMethods] = useState<PaymentMethodsReport | null>(null);
  const [departments, setDepartments] = useState<DepartmentFinancialsReport | null>(null);
  const [topServices, setTopServices] = useState<TopServicesReport | null>(null);
  const [debtors, setDebtors] = useState<DebtorsReport | null>(null);

  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isExporting, setIsExporting] = useState(false);

  const dateRangeInvalid = Boolean(dateFrom && dateTo && dateFrom > dateTo);

  useEffect(() => {
    let isCancelled = false;
    listAdminSpecializationsApi()
      .then((specs) => {
        if (!isCancelled) setSpecializations(specs);
      })
      .catch(() => {
        // Non-blocking
      });
    return () => {
      isCancelled = true;
    };
  }, [language]);

  useEffect(() => {
    if (dateRangeInvalid) return;
    let isCancelled = false;

    const baseFilters = {
      date_from: dateFrom || undefined,
      date_to: dateTo || undefined,
      specialization_id: selectedSpecId !== 'ALL' ? Number(selectedSpecId) : undefined,
      currency: selectedCurrency !== 'ALL' ? selectedCurrency : undefined,
    };

    Promise.all([
      getFinancialSummaryReportApi(baseFilters),
      getPaymentMethodsReportApi(baseFilters),
      getDepartmentFinancialsReportApi(baseFilters),
      getTopServicesReportApi({ ...baseFilters, sort_by: topSortBy, limit: 25 }),
      getDebtorsReportApi({
        ...baseFilters,
        q: debtorSearch.trim() || undefined,
        limit: DEBTORS_PAGE_SIZE,
        offset: debtorOffset,
      }),
    ])
      .then(([sumRes, pmRes, deptRes, topRes, debRes]) => {
        if (!isCancelled) {
          setSummary(sumRes);
          setPaymentMethods(pmRes);
          setDepartments(deptRes);
          setTopServices(topRes);
          setDebtors(debRes);
          setError(null);
          setIsLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (!isCancelled) {
          setError(err instanceof Error ? err.message : t.errorGeneric);
          setIsLoading(false);
        }
      });

    return () => {
      isCancelled = true;
    };
  }, [
    dateFrom,
    dateTo,
    dateRangeInvalid,
    selectedSpecId,
    selectedCurrency,
    topSortBy,
    debtorSearch,
    debtorOffset,
    language,
    t.errorGeneric,
  ]);

  const handleResetFilters = () => {
    setDateFrom('');
    setDateTo('');
    setSelectedSpecId('ALL');
    setSelectedCurrency('ALL');
    setDebtorSearch('');
    setDebtorOffset(0);
  };

  const handleExportCsv = async () => {
    if (dateRangeInvalid) return;
    setIsExporting(true);
    setError(null);
    try {
      const filters = {
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        specialization_id: selectedSpecId !== 'ALL' ? Number(selectedSpecId) : undefined,
        currency: selectedCurrency !== 'ALL' ? selectedCurrency : undefined,
      };
      if (activeTab === 'DEPARTMENTS') {
        await downloadReportCsvApi('department-financials', filters);
      } else if (activeTab === 'TOP_SERVICES') {
        await downloadReportCsvApi('top-services', { ...filters, sort_by: topSortBy });
      } else if (activeTab === 'DEBTORS') {
        await downloadReportCsvApi('debtors', {
          ...filters,
          q: debtorSearch.trim() || undefined,
        });
      } else {
        await downloadReportCsvApi('financial-summary', filters);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : t.errorGeneric);
    } finally {
      setIsExporting(false);
    }
  };

  const getLocalizedSpecName = (spec: AdminSpecialization): string => {
    if (language === 'ru' && spec.name_ru) return spec.name_ru;
    if (language === 'en' && spec.name_en) return spec.name_en;
    return spec.name_uz || spec.name_ru || spec.name_en || '';
  };

  const getMethodLabel = (m: string): string => {
    if (m === 'CARD') return t.paymentMethodCard;
    if (m === 'TRANSFER') return t.paymentMethodTransfer;
    return t.paymentMethodCash;
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.reportsTitle}
        subtitle={t.reportsSubtitle}
        icon={<FileSpreadsheet className="h-5 w-5" />}
        actions={
          <AppButton
            variant="secondary"
            size="sm"
            onClick={handleExportCsv}
            loading={isExporting}
            disabled={dateRangeInvalid}
            icon={<Download className="h-4 w-4" />}
          >
            {t.reportsExportCsv}
          </AppButton>
        }
      />

      {/* Basis Notice */}
      <div className="flex items-start gap-2.5 rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3.5 py-2.5 text-xs text-[#475569] dark:border-[#253F5B] dark:bg-[#0F2034] dark:text-[#A5B4C7]">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#0D9488] dark:text-[#2DD4BF]" />
        <span>
          {t.reportsBasisNotice}
          {summary?.meta.clinic_timezone ? ` (${summary.meta.clinic_timezone})` : ''}
        </span>
      </div>

      {dateRangeInvalid && (
        <AlertBanner type="error" message={t.reportsDateRangeError} />
      )}
      {error && <AlertBanner type="error" message={error} onClose={() => setError(null)} />}

      {/* Filter Bar */}
      <div className="rounded-2xl border border-[#DCE9EE] bg-white p-4 shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A]">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-12">
          <div className="lg:col-span-2">
            <label className="mb-1 block text-xs font-semibold text-[#64748B] dark:text-[#A5B4C7]">
              {t.reportsDateFromLabel}
            </label>
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => {
                setDebtorOffset(0);
                setDateFrom(e.target.value);
              }}
              className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2 text-xs text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
            />
          </div>
          <div className="lg:col-span-2">
            <label className="mb-1 block text-xs font-semibold text-[#64748B] dark:text-[#A5B4C7]">
              {t.reportsDateToLabel}
            </label>
            <input
              type="date"
              value={dateTo}
              onChange={(e) => {
                setDebtorOffset(0);
                setDateTo(e.target.value);
              }}
              className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2 text-xs text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
            />
          </div>
          <div className="lg:col-span-3">
            <label className="mb-1 block text-xs font-semibold text-[#64748B] dark:text-[#A5B4C7]">
              {t.serviceDepartmentLabel}
            </label>
            <select
              value={selectedSpecId}
              onChange={(e) => {
                setDebtorOffset(0);
                setSelectedSpecId(e.target.value);
              }}
              className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2 text-xs text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
            >
              <option value="ALL">{t.allSpecializations}</option>
              {specializations.map((s) => (
                <option key={s.id} value={String(s.id)}>
                  {getLocalizedSpecName(s)}
                </option>
              ))}
            </select>
          </div>
          <div className="lg:col-span-3">
            <label className="mb-1 block text-xs font-semibold text-[#64748B] dark:text-[#A5B4C7]">
              {t.serviceCurrencyLabel}
            </label>
            <select
              value={selectedCurrency}
              onChange={(e) => {
                setDebtorOffset(0);
                setSelectedCurrency(e.target.value);
              }}
              className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2 text-xs text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
            >
              <option value="ALL">{t.reportsAllCurrencies}</option>
              <option value="UZS">UZS</option>
              <option value="USD">USD</option>
              <option value="EUR">EUR</option>
            </select>
          </div>
          <div className="flex items-end lg:col-span-2">
            <AppButton
              variant="ghost"
              size="sm"
              onClick={handleResetFilters}
              icon={<RotateCcw className="h-3.5 w-3.5" />}
              className="w-full"
            >
              {t.reportsResetFilters}
            </AppButton>
          </div>
        </div>
      </div>

      {/* Navigation Tabs */}
      <div className="flex flex-wrap gap-2">
        {(
          [
            { id: 'OVERVIEW', label: t.reportsTabOverview, icon: <Wallet className="h-4 w-4" /> },
            {
              id: 'DEPARTMENTS',
              label: t.reportsTabDepartments,
              icon: <Building2 className="h-4 w-4" />,
            },
            {
              id: 'TOP_SERVICES',
              label: t.reportsTabTopServices,
              icon: <TrendingUp className="h-4 w-4" />,
            },
            { id: 'DEBTORS', label: t.reportsTabDebtors, icon: <Users className="h-4 w-4" /> },
          ] as const
        ).map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setActiveTab(tab.id)}
            className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition-colors cursor-pointer ${
              activeTab === tab.id
                ? 'bg-[#0D9488] text-white dark:bg-[#14B8A6] dark:text-[#07131D]'
                : 'border border-[#DCE9EE] bg-white text-[#64748B] hover:bg-[#F5FAFB] dark:border-[#253F5B] dark:bg-[#12243A] dark:text-[#A5B4C7]'
            }`}
          >
            {tab.icon}
            {tab.label}
          </button>
        ))}
      </div>

      {isLoading ? (
        <div className="rounded-2xl border border-[#DCE9EE] bg-white p-6 dark:border-[#253F5B] dark:bg-[#12243A]">
          <LoadingSkeleton rows={6} />
        </div>
      ) : (
        <>
          {/* TAB 1: CLINIC OVERVIEW & PAYMENT METHODS */}
          {activeTab === 'OVERVIEW' && (
            <div className="space-y-6">
              {!summary || summary.currencies.length === 0 ? (
                <div className="rounded-2xl border border-[#DCE9EE] bg-white p-8 dark:border-[#253F5B] dark:bg-[#12243A]">
                  <EmptyState
                    title={t.patientNoFinancialRecords}
                    description={t.reportsSubtitle}
                    icon={<Wallet className="h-8 w-8" />}
                  />
                </div>
              ) : (
                <div className="space-y-4">
                  {summary.currencies.map((kpi) => {
                    const billedNum = Number(kpi.period_billed);
                    const paidNum = Number(kpi.period_net_collected);
                    const debtNum = Number(kpi.current_outstanding_debt);
                    const maxVal = Math.max(billedNum, paidNum, debtNum, 1);

                    return (
                      <div
                        key={kpi.currency}
                        className="rounded-2xl border border-[#DCE9EE] bg-white p-5 shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A] space-y-4"
                      >
                        <div className="flex items-center justify-between border-b border-[#DCE9EE] pb-3 dark:border-[#253F5B]">
                          <span className="inline-flex items-center rounded-lg bg-[#EDF6F8] px-3 py-1 text-xs font-bold text-[#0F766E] dark:bg-[#102E35] dark:text-[#2DD4BF]">
                            {kpi.currency}
                          </span>
                          <span className="text-xs text-[#64748B] dark:text-[#A5B4C7]">
                            {t.reportsVisitsBreakdown}: {kpi.visits_with_activity} ({t.paymentStatusPaid}:{' '}
                            {kpi.fully_paid_visits}, {t.paymentStatusPartial}: {kpi.partially_paid_visits},{' '}
                            {t.paymentStatusUnpaid}: {kpi.unpaid_visits})
                          </span>
                        </div>

                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                          <div className="rounded-xl bg-[#F5FAFB] p-3.5 dark:bg-[#0B1728]">
                            <div className="text-xs text-[#64748B] dark:text-[#A5B4C7]">
                              {t.reportsPeriodBilled}
                            </div>
                            <div className="mt-1 font-mono text-lg font-bold text-[#14283F] dark:text-[#F1F5F9]">
                              {formatMoney(kpi.period_billed, kpi.currency)}
                            </div>
                            <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                              <div
                                className="h-full rounded-full bg-[#0284C7]"
                                style={{ width: `${Math.min(100, (billedNum / maxVal) * 100)}%` }}
                              />
                            </div>
                          </div>

                          <div className="rounded-xl bg-[#F5FAFB] p-3.5 dark:bg-[#0B1728]">
                            <div className="text-xs text-[#64748B] dark:text-[#A5B4C7]">
                              {t.reportsPeriodCollected}
                            </div>
                            <div className="mt-1 font-mono text-lg font-bold text-emerald-700 dark:text-emerald-300">
                              {formatMoney(kpi.period_net_collected, kpi.currency)}
                            </div>
                            <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                              <div
                                className="h-full rounded-full bg-emerald-500"
                                style={{
                                  width: `${Math.max(0, Math.min(100, (paidNum / maxVal) * 100))}%`,
                                }}
                              />
                            </div>
                          </div>

                          <div className="rounded-xl bg-[#F5FAFB] p-3.5 dark:bg-[#0B1728]">
                            <div className="text-xs text-[#64748B] dark:text-[#A5B4C7]">
                              {t.reportsCurrentDebt}
                            </div>
                            <div className="mt-1 font-mono text-lg font-bold text-rose-600 dark:text-rose-400">
                              {formatMoney(kpi.current_outstanding_debt, kpi.currency)}
                            </div>
                            <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                              <div
                                className="h-full rounded-full bg-rose-500"
                                style={{ width: `${Math.min(100, (debtNum / maxVal) * 100)}%` }}
                              />
                            </div>
                          </div>
                        </div>

                        <div className="grid grid-cols-1 gap-2 border-t border-[#DCE9EE] pt-3 text-xs text-[#64748B] sm:grid-cols-3 dark:border-[#253F5B] dark:text-[#A5B4C7]">
                          <div>
                            {t.reportsPaymentCount}:{' '}
                            <strong className="font-mono text-[#14283F] dark:text-[#F1F5F9]">
                              {kpi.payment_count}
                            </strong>
                          </div>
                          <div>
                            {t.reportsAveragePayment}:{' '}
                            <strong className="font-mono text-[#14283F] dark:text-[#F1F5F9]">
                              {formatMoney(kpi.average_payment, kpi.currency)}
                            </strong>
                          </div>
                          <div>
                            {t.reportsRefundVoidCount}:{' '}
                            <strong className="font-mono text-[#14283F] dark:text-[#F1F5F9]">
                              {kpi.refund_count} / {kpi.void_count} / {kpi.correction_count}
                            </strong>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              {/* Payment Method Breakdown */}
              <div className="rounded-2xl border border-[#DCE9EE] bg-white p-5 shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A] space-y-3">
                <h3 className="text-sm font-bold text-[#14283F] dark:text-[#F1F5F9]">
                  {t.reportsPaymentMethodsTitle}
                </h3>
                {!paymentMethods || paymentMethods.items.length === 0 ? (
                  <p className="py-4 text-center text-xs text-[#64748B] dark:text-[#A5B4C7]">
                    {t.paymentNoPaymentsYet}
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-[#DCE9EE] bg-[#F5FAFB] uppercase text-[#64748B] dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#A5B4C7]">
                        <tr>
                          <th className="px-3 py-2.5">{t.serviceCurrencyLabel}</th>
                          <th className="px-3 py-2.5">{t.paymentMethodLabel}</th>
                          <th className="px-3 py-2.5 text-right">{t.reportsPaymentCount}</th>
                          <th className="px-3 py-2.5 text-right">{t.reportsGrossCollectedCol}</th>
                          <th className="px-3 py-2.5 text-right">{t.reportsAdjustmentsCol}</th>
                          <th className="px-3 py-2.5 text-right">{t.reportsNetCollectedCol}</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#DCE9EE] dark:divide-[#253F5B]">
                        {paymentMethods.items.map((item) => (
                          <tr key={`${item.currency}-${item.payment_method}`}>
                            <td className="px-3 py-2.5 font-bold">{item.currency}</td>
                            <td className="px-3 py-2.5 font-semibold">
                              {getMethodLabel(item.payment_method)}
                            </td>
                            <td className="px-3 py-2.5 text-right font-mono">
                              {item.payment_count}
                            </td>
                            <td className="px-3 py-2.5 text-right font-mono">
                              {formatMoney(item.gross_collected, item.currency)}
                            </td>
                            <td className="px-3 py-2.5 text-right font-mono text-rose-600 dark:text-rose-400">
                              {formatMoney(
                                Number(item.refunded_amount) + Number(item.voided_amount),
                                item.currency
                              )}
                            </td>
                            <td className="px-3 py-2.5 text-right font-mono font-bold text-emerald-700 dark:text-emerald-300">
                              {formatMoney(item.net_collected, item.currency)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TAB 2: DEPARTMENT FINANCIALS */}
          {activeTab === 'DEPARTMENTS' && (
            <div className="space-y-4">
              {!departments || departments.departments.length === 0 ? (
                <div className="rounded-2xl border border-[#DCE9EE] bg-white p-8 dark:border-[#253F5B] dark:bg-[#12243A]">
                  <EmptyState
                    title={t.reportsDepartmentEmpty}
                    description={t.reportsSubtitle}
                    icon={<Building2 className="h-8 w-8" />}
                  />
                </div>
              ) : (
                departments.departments.map((dept) => (
                  <div
                    key={dept.specialization_id}
                    className="rounded-2xl border border-[#DCE9EE] bg-white p-5 shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A] space-y-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#DCE9EE] pb-3 dark:border-[#253F5B]">
                      <h3 className="text-sm font-bold text-[#14283F] dark:text-[#F1F5F9]">
                        {dept.department_name}
                      </h3>
                      <div className="flex gap-4 text-xs text-[#64748B] dark:text-[#A5B4C7]">
                        <span>
                          {t.navVisits}: <strong>{dept.visit_count}</strong>
                        </span>
                        <span>
                          {t.navPatients}: <strong>{dept.patient_count}</strong>
                        </span>
                        <span>
                          {t.visitPerformedServicesTitle}: <strong>{dept.active_service_count}</strong>
                        </span>
                      </div>
                    </div>

                    {dept.currencies.length === 0 ? (
                      <p className="text-xs text-[#64748B] dark:text-[#A5B4C7]">
                        {t.patientNoFinancialRecords}
                      </p>
                    ) : (
                      <div className="overflow-x-auto">
                        <table className="w-full text-left text-xs">
                          <thead className="bg-[#F5FAFB] uppercase text-[#64748B] dark:bg-[#0B1728] dark:text-[#A5B4C7]">
                            <tr>
                              <th className="px-3 py-2">{t.serviceCurrencyLabel}</th>
                              <th className="px-3 py-2 text-right">{t.reportsPeriodBilled}</th>
                              <th className="px-3 py-2 text-right">{t.reportsPeriodCollected}</th>
                              <th className="px-3 py-2 text-right">{t.reportsCurrentDebt}</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[#DCE9EE] dark:divide-[#253F5B]">
                            {dept.currencies.map((c) => (
                              <tr key={c.currency}>
                                <td className="px-3 py-2.5 font-bold">{c.currency}</td>
                                <td className="px-3 py-2.5 text-right font-mono">
                                  {formatMoney(c.period_billed, c.currency)}
                                </td>
                                <td className="px-3 py-2.5 text-right font-mono font-semibold text-emerald-700 dark:text-emerald-300">
                                  {formatMoney(c.period_net_collected, c.currency)}
                                </td>
                                <td className="px-3 py-2.5 text-right font-mono font-bold text-rose-600 dark:text-rose-400">
                                  {formatMoney(c.current_outstanding_debt, c.currency)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          )}

          {/* TAB 3: TOP SERVICES */}
          {activeTab === 'TOP_SERVICES' && (
            <div className="rounded-2xl border border-[#DCE9EE] bg-white p-5 shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A] space-y-4">
              <div className="flex flex-wrap items-center gap-2">
                {(
                  [
                    { id: 'billed', label: t.reportsTopServicesSortBilled },
                    { id: 'quantity', label: t.reportsTopServicesSortQuantity },
                    { id: 'visits', label: t.reportsTopServicesSortVisits },
                  ] as const
                ).map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setTopSortBy(opt.id)}
                    className={`rounded-xl px-3 py-1.5 text-xs font-semibold cursor-pointer ${
                      topSortBy === opt.id
                        ? 'bg-[#0D9488] text-white dark:bg-[#14B8A6] dark:text-[#07131D]'
                        : 'bg-[#F5FAFB] text-[#64748B] dark:bg-[#0B1728] dark:text-[#A5B4C7]'
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>

              {!topServices || topServices.items.length === 0 ? (
                <EmptyState
                  title={t.reportsTopServicesEmpty}
                  description={t.reportsSubtitle}
                  icon={<TrendingUp className="h-8 w-8" />}
                />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-[#DCE9EE] bg-[#F5FAFB] uppercase text-[#64748B] dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#A5B4C7]">
                      <tr>
                        <th className="px-3 py-2.5">{t.serviceNameLabel}</th>
                        <th className="px-3 py-2.5">{t.serviceDepartmentLabel}</th>
                        <th className="px-3 py-2.5 text-right">{t.visitQuantityCol}</th>
                        <th className="px-3 py-2.5 text-right">{t.navVisits}</th>
                        <th className="px-3 py-2.5 text-right">{t.reportsPeriodBilled}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#DCE9EE] dark:divide-[#253F5B]">
                      {topServices.items.map((item, idx) => (
                        <tr key={`${item.specialization_id}-${item.service_name}-${item.currency}-${idx}`}>
                          <td className="px-3 py-2.5 font-semibold text-[#14283F] dark:text-[#F1F5F9]">
                            {item.service_name}
                          </td>
                          <td className="px-3 py-2.5">{item.department_name}</td>
                          <td className="px-3 py-2.5 text-right font-mono">{item.total_quantity}</td>
                          <td className="px-3 py-2.5 text-right font-mono">{item.visit_count}</td>
                          <td className="px-3 py-2.5 text-right font-mono font-bold">
                            {formatMoney(item.total_billed, item.currency)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* TAB 4: OUTSTANDING DEBTORS */}
          {activeTab === 'DEBTORS' && (
            <div className="rounded-2xl border border-[#DCE9EE] bg-white p-5 shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A] space-y-4">
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B] dark:text-[#A5B4C7]" />
                <input
                  type="text"
                  value={debtorSearch}
                  onChange={(e) => {
                    setDebtorOffset(0);
                    setDebtorSearch(e.target.value);
                  }}
                  placeholder={t.reportsDebtorsSearchPlaceholder}
                  className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] py-2 pl-9 pr-3 text-xs text-[#14283F] placeholder-[#64748B] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                />
              </div>

              {!debtors || debtors.items.length === 0 ? (
                <EmptyState
                  title={t.reportsDebtorsEmpty}
                  description={t.reportsSubtitle}
                  icon={<Users className="h-8 w-8" />}
                />
              ) : (
                <>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-[#DCE9EE] bg-[#F5FAFB] uppercase text-[#64748B] dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#A5B4C7]">
                        <tr>
                          <th className="px-3 py-2.5">{t.visitSelectPatientLabel}</th>
                          <th className="px-3 py-2.5">{t.serviceDepartmentLabel}</th>
                          <th className="px-3 py-2.5 text-right">{t.reportsUnpaidVisitsCol}</th>
                          <th className="px-3 py-2.5 text-right">{t.paymentBilledLabel}</th>
                          <th className="px-3 py-2.5 text-right">{t.paymentPaidLabel}</th>
                          <th className="px-3 py-2.5 text-right">{t.paymentDebtLabel}</th>
                          <th className="px-3 py-2.5">{t.reportsLastPaymentCol}</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#DCE9EE] dark:divide-[#253F5B]">
                        {debtors.items.map((d) => (
                          <tr key={`${d.patient_id}-${d.currency}`}>
                            <td className="px-3 py-2.5">
                              <Link
                                to={`/admin/patients/${d.patient_id}`}
                                className="font-semibold text-[#0F766E] hover:underline dark:text-[#2DD4BF]"
                              >
                                {d.patient_name}
                              </Link>
                              <div className="text-[11px] text-[#64748B] dark:text-[#A5B4C7]">
                                #{d.patient_id}
                                {d.patient_phone ? ` · ${d.patient_phone}` : ''}
                              </div>
                            </td>
                            <td className="px-3 py-2.5">{d.departments.join(', ')}</td>
                            <td className="px-3 py-2.5 text-right font-mono">
                              {d.unpaid_visit_count}
                            </td>
                            <td className="px-3 py-2.5 text-right font-mono">
                              {formatMoney(d.billed, d.currency)}
                            </td>
                            <td className="px-3 py-2.5 text-right font-mono text-emerald-700 dark:text-emerald-300">
                              {formatMoney(d.net_paid, d.currency)}
                            </td>
                            <td className="px-3 py-2.5 text-right font-mono font-bold text-rose-600 dark:text-rose-400">
                              {formatMoney(d.outstanding_debt, d.currency)}
                            </td>
                            <td className="px-3 py-2.5 text-[#64748B] dark:text-[#A5B4C7]">
                              {d.last_payment_at
                                ? new Date(d.last_payment_at).toLocaleDateString()
                                : '—'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  {debtors.total > DEBTORS_PAGE_SIZE && (
                    <div className="flex items-center justify-between border-t border-[#DCE9EE] pt-3 dark:border-[#253F5B]">
                      <span className="text-xs text-[#64748B] dark:text-[#A5B4C7]">
                        {debtorOffset + 1}–{Math.min(debtorOffset + DEBTORS_PAGE_SIZE, debtors.total)} /{' '}
                        {debtors.total}
                      </span>
                      <div className="flex gap-2">
                        <AppButton
                          variant="secondary"
                          size="xs"
                          disabled={debtorOffset === 0}
                          onClick={() =>
                            setDebtorOffset(Math.max(0, debtorOffset - DEBTORS_PAGE_SIZE))
                          }
                        >
                          {t.visitPaginationPrev}
                        </AppButton>
                        <AppButton
                          variant="secondary"
                          size="xs"
                          disabled={debtorOffset + DEBTORS_PAGE_SIZE >= debtors.total}
                          onClick={() => setDebtorOffset(debtorOffset + DEBTORS_PAGE_SIZE)}
                        >
                          {t.visitPaginationNext}
                        </AppButton>
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
};
