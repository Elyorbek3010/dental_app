import React, { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  Calendar,
  ClipboardList,
  Phone,
  Plus,
  Stethoscope,
  Ticket,
  UserRound,
  Wallet,
} from 'lucide-react';
import { fetchDoctors } from '../api/reception';
import { createVisitApi, getPatientCardApi } from '../api/visits';
import { useAuth } from '../context/useAuth';
import { useI18n } from '../i18n/useI18n';
import type { Doctor } from '../types/reception';
import type { PatientCardResponse } from '../types/visits';
import { formatMoney } from '../utils/formatMoney';
import { AlertBanner } from '../components/common/AlertBanner';
import { AppButton } from '../components/common/AppButton';
import { EmptyState } from '../components/common/EmptyState';
import { LoadingSkeleton } from '../components/common/LoadingSkeleton';
import { PageHeader } from '../components/common/PageHeader';

export const PatientCardPage: React.FC = () => {
  const { patientId } = useParams<{ patientId: string }>();
  const location = useLocation();
  const navigate = useNavigate();
  const { user } = useAuth();
  const { t, language } = useI18n();

  const basePath = location.pathname.startsWith('/admin') ? '/admin' : '/reception';
  const numericPatientId = Number(patientId);
  const clinicId = user?.clinic_id ?? null;

  const [card, setCard] = useState<PatientCardResponse | null>(null);
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Quick Direct Visit modal
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [selectedDoctorId, setSelectedDoctorId] = useState('');
  const [visitDate, setVisitDate] = useState('');
  const [diagnosis, setDiagnosis] = useState('');
  const [notes, setNotes] = useState('');
  const [formError, setFormError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    if (!Number.isFinite(numericPatientId) || numericPatientId <= 0) return;
    let isCancelled = false;
    Promise.all([
      getPatientCardApi(numericPatientId),
      clinicId ? fetchDoctors(clinicId) : Promise.resolve([]),
    ])
      .then(([cardRes, docsRes]) => {
        if (!isCancelled) {
          setCard(cardRes);
          setDoctors(docsRes);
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
  }, [numericPatientId, clinicId, language, t.errorGeneric]);

  const handleOpenNewVisit = () => {
    setFormError(null);
    setSelectedDoctorId(doctors[0] ? String(doctors[0].id) : '');
    setVisitDate('');
    setDiagnosis('');
    setNotes('');
    setIsModalOpen(true);
  };

  const handleCreateDirectVisit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedDoctorId) {
      setFormError(t.visitDoctorRequiredError);
      return;
    }
    setIsSaving(true);
    setFormError(null);
    try {
      const created = await createVisitApi({
        patient_id: numericPatientId,
        doctor_id: Number(selectedDoctorId),
        queue_ticket_id: null,
        visit_date: visitDate || null,
        diagnosis: diagnosis.trim() || null,
        notes: notes.trim() || null,
      });
      setIsModalOpen(false);
      navigate(`${basePath}/visits/${created.id}`);
    } catch (err: unknown) {
      setFormError(err instanceof Error ? err.message : t.errorGeneric);
    } finally {
      setIsSaving(false);
    }
  };

  if (isLoading) {
    return (
      <div className="rounded-2xl border border-[#DCE9EE] bg-white p-6 dark:border-[#253F5B] dark:bg-[#12243A]">
        <LoadingSkeleton rows={6} />
      </div>
    );
  }

  if (!card) {
    return (
      <div className="space-y-4">
        <Link
          to={`${basePath}/patients`}
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#0F766E] hover:underline dark:text-[#2DD4BF]"
        >
          <ArrowLeft className="h-4 w-4" />
          {t.patientsTitle}
        </Link>
        {error && <AlertBanner type="error" message={error} onClose={() => setError(null)} />}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <Link
        to={`${basePath}/patients`}
        className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#64748B] hover:text-[#14283F] dark:text-[#A5B4C7] dark:hover:text-[#F1F5F9]"
      >
        <ArrowLeft className="h-4 w-4" />
        {t.patientsTitle}
      </Link>

      <PageHeader
        title={card.patient.full_name}
        subtitle={t.patientCardSubtitle}
        icon={<UserRound className="h-5 w-5" />}
        actions={
          <AppButton
            variant="primary"
            size="sm"
            onClick={handleOpenNewVisit}
            icon={<Plus className="h-4 w-4" />}
          >
            {t.patientCardNewVisitButton}
          </AppButton>
        }
      />

      {error && <AlertBanner type="error" message={error} onClose={() => setError(null)} />}

      {/* Patient Profile Summary */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-[#DCE9EE] bg-white p-4 dark:border-[#253F5B] dark:bg-[#12243A]">
          <div className="text-xs font-semibold text-[#64748B] dark:text-[#A5B4C7]">
            {t.phoneLabel}
          </div>
          <div className="mt-1 flex items-center gap-1.5 font-mono text-sm font-bold text-[#14283F] dark:text-[#F1F5F9]">
            <Phone className="h-4 w-4 text-[#0D9488]" />
            {card.patient.phone}
          </div>
        </div>

        <div className="rounded-2xl border border-[#DCE9EE] bg-white p-4 dark:border-[#253F5B] dark:bg-[#12243A]">
          <div className="text-xs font-semibold text-[#64748B] dark:text-[#A5B4C7]">
            {t.patientCardTotalVisits}
          </div>
          <div className="mt-1 font-mono text-xl font-bold text-[#0F766E] dark:text-[#2DD4BF]">
            {card.total_visits}
          </div>
        </div>

        <div className="rounded-2xl border border-[#DCE9EE] bg-white p-4 dark:border-[#253F5B] dark:bg-[#12243A]">
          <div className="text-xs font-semibold text-[#64748B] dark:text-[#A5B4C7]">
            {t.patientLastVisitCol}
          </div>
          <div className="mt-1 flex items-center gap-1.5 text-sm font-bold text-[#14283F] dark:text-[#F1F5F9]">
            <Calendar className="h-4 w-4 text-[#0D9488]" />
            {card.patient.last_visit_date || '—'}
          </div>
        </div>
      </div>

      {/* Currency-Separated Financial Summary */}
      <div className="rounded-2xl border border-[#DCE9EE] bg-white p-5 shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A] space-y-3">
        <div className="flex items-center gap-2">
          <Wallet className="h-4.5 w-4.5 text-[#0D9488]" />
          <h2 className="text-base font-bold text-[#14283F] dark:text-[#F1F5F9]">
            {t.patientFinancialSummaryTitle}
          </h2>
        </div>

        {!card.financial_balances || card.financial_balances.length === 0 ? (
          <p className="text-xs text-[#64748B] dark:text-[#A5B4C7]">
            {t.patientNoFinancialRecords}
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {card.financial_balances.map((b) => (
              <div
                key={b.currency}
                className="rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] p-4 dark:border-[#253F5B] dark:bg-[#0B1728]"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-[#64748B] dark:text-[#A5B4C7]">
                    {b.currency}
                  </span>
                  <span
                    className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                      b.payment_status === 'PAID'
                        ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
                        : b.payment_status === 'PARTIAL'
                          ? 'bg-amber-100 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300'
                          : 'bg-rose-100 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300'
                    }`}
                  >
                    {b.payment_status === 'PAID'
                      ? t.paymentStatusPaid
                      : b.payment_status === 'PARTIAL'
                        ? t.paymentStatusPartial
                        : t.paymentStatusUnpaid}
                  </span>
                </div>
                <div className="mt-2.5 grid grid-cols-3 gap-2 text-xs">
                  <div>
                    <div className="text-[#64748B] dark:text-[#A5B4C7]">{t.paymentBilledLabel}</div>
                    <div className="mt-0.5 font-mono font-bold text-[#14283F] dark:text-[#F1F5F9]">
                      {formatMoney(b.billed, b.currency)}
                    </div>
                  </div>
                  <div>
                    <div className="text-[#64748B] dark:text-[#A5B4C7]">{t.paymentPaidLabel}</div>
                    <div className="mt-0.5 font-mono font-bold text-emerald-700 dark:text-emerald-300">
                      {formatMoney(b.net_paid, b.currency)}
                    </div>
                  </div>
                  <div>
                    <div className="text-[#64748B] dark:text-[#A5B4C7]">{t.paymentDebtLabel}</div>
                    <div
                      className={`mt-0.5 font-mono font-bold ${
                        Number(b.outstanding_debt) > 0
                          ? 'text-rose-600 dark:text-rose-400'
                          : 'text-[#14283F] dark:text-[#F1F5F9]'
                      }`}
                    >
                      {formatMoney(b.outstanding_debt, b.currency)}
                    </div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Chronological Visit History */}
      <div className="space-y-3">
        <h2 className="text-base font-bold text-[#14283F] dark:text-[#F1F5F9]">
          {t.patientCardHistoryTitle}
        </h2>

        {card.visits.length === 0 ? (
          <div className="rounded-2xl border border-[#DCE9EE] bg-white p-8 dark:border-[#253F5B] dark:bg-[#12243A]">
            <EmptyState
              title={t.patientCardNoVisits}
              description={t.visitEmptySubtitle}
              icon={<ClipboardList className="h-8 w-8" />}
            />
          </div>
        ) : (
          <div className="space-y-4">
            {card.visits.map((v) => (
              <div
                key={v.id}
                className="rounded-2xl border border-[#DCE9EE] bg-white p-5 shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A] space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#DCE9EE] pb-3 dark:border-[#253F5B]">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="inline-flex items-center gap-1.5 font-bold text-[#14283F] dark:text-[#F1F5F9]">
                      <Calendar className="h-4 w-4 text-[#0D9488]" />
                      {v.visit_date}
                    </span>
                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#0F766E] dark:text-[#2DD4BF]">
                      <Stethoscope className="h-3.5 w-3.5" />
                      {v.doctor_name}
                      {v.specialization_name ? ` (${v.specialization_name})` : ''}
                    </span>
                    {v.queue_ticket_id ? (
                      <span className="inline-flex items-center gap-1 rounded-md bg-sky-50 px-2 py-0.5 text-[11px] font-semibold text-sky-700 dark:bg-sky-950/60 dark:text-sky-300">
                        <Ticket className="h-3 w-3" />
                        #{v.ticket_number ?? v.queue_ticket_id}
                      </span>
                    ) : (
                      <span className="inline-flex items-center rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                        {t.visitDirectBadge}
                      </span>
                    )}
                  </div>

                  <div className="flex items-center gap-3">
                    <span className="font-mono text-sm font-bold text-[#14283F] dark:text-[#F1F5F9]">
                      {formatMoney(v.services_total, v.currency)}
                    </span>
                    <Link
                      to={`${basePath}/visits/${v.id}`}
                      className="rounded-xl bg-[#EDF6F8] px-3 py-1.5 text-xs font-semibold text-[#0F766E] hover:bg-[#DDF0F4] dark:bg-[#102E35] dark:text-[#2DD4BF]"
                    >
                      {t.visitDetailTitle}
                    </Link>
                  </div>
                </div>

                {(v.diagnosis || v.notes) && (
                  <div className="grid grid-cols-1 gap-2 text-xs sm:grid-cols-2">
                    {v.diagnosis && (
                      <div>
                        <span className="font-semibold text-[#64748B] dark:text-[#A5B4C7]">
                          {t.visitDiagnosisLabel}:{' '}
                        </span>
                        <span className="text-[#14283F] dark:text-[#F1F5F9]">{v.diagnosis}</span>
                      </div>
                    )}
                    {v.notes && (
                      <div>
                        <span className="font-semibold text-[#64748B] dark:text-[#A5B4C7]">
                          {t.visitNotesLabel}:{' '}
                        </span>
                        <span className="text-[#14283F] dark:text-[#F1F5F9]">{v.notes}</span>
                      </div>
                    )}
                  </div>
                )}

                {v.services.length > 0 && (
                  <div className="overflow-x-auto rounded-xl border border-[#DCE9EE] dark:border-[#253F5B]">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-[#F5FAFB] text-[#64748B] dark:bg-[#0B1728] dark:text-[#A5B4C7]">
                        <tr>
                          <th className="px-3 py-2">{t.serviceNameLabel}</th>
                          <th className="px-3 py-2">{t.visitToothNumberLabel}</th>
                          <th className="px-3 py-2 text-right">{t.visitUnitPriceCol}</th>
                          <th className="px-3 py-2 text-right">{t.visitQuantityCol}</th>
                          <th className="px-3 py-2 text-right">{t.visitTotalCol}</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#DCE9EE] dark:divide-[#253F5B]">
                        {v.services.map((line) => (
                          <tr
                            key={line.id}
                            className={line.is_voided ? 'bg-rose-50/40 dark:bg-rose-950/15' : undefined}
                          >
                            <td className="px-3 py-2">
                              <div className="flex flex-wrap items-center gap-1.5">
                                <span
                                  className={`font-medium ${
                                    line.is_voided
                                      ? 'line-through text-[#64748B] dark:text-[#94A3B8]'
                                      : 'text-[#14283F] dark:text-[#F1F5F9]'
                                  }`}
                                >
                                  {line.service_name}
                                </span>
                                {line.is_voided && (
                                  <span className="inline-flex items-center rounded-full bg-rose-100 px-1.5 py-0.5 text-[10px] font-semibold text-rose-700 dark:bg-rose-950/70 dark:text-rose-300">
                                    {t.visitServiceVoidedBadge}
                                  </span>
                                )}
                              </div>
                              {line.is_voided && (
                                <div className="mt-0.5 text-[11px] text-rose-700/90 dark:text-rose-300/90">
                                  {line.void_reason}
                                  {' · '}
                                  {t.visitVoidedByLabel}: {line.voided_by_name || `#${line.voided_by_user_id}`}
                                  {line.voided_at
                                    ? ` (${new Date(line.voided_at).toLocaleString()})`
                                    : ''}
                                </div>
                              )}
                            </td>
                            <td className="px-3 py-2 font-mono text-[#64748B] dark:text-[#A5B4C7]">
                              {line.tooth_number || '—'}
                            </td>
                            <td
                              className={`px-3 py-2 text-right font-mono tabular-nums ${
                                line.is_voided ? 'line-through text-[#64748B]' : ''
                              }`}
                            >
                              {formatMoney(line.unit_price, line.currency)}
                            </td>
                            <td className="px-3 py-2 text-right font-mono tabular-nums">
                              {line.quantity}
                            </td>
                            <td
                              className={`px-3 py-2 text-right font-mono font-semibold tabular-nums ${
                                line.is_voided ? 'line-through text-[#64748B]' : ''
                              }`}
                            >
                              {formatMoney(line.total_price, line.currency)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Quick Direct Visit Modal */}
      {isModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl border border-[#DCE9EE] bg-white p-6 shadow-xl dark:border-[#253F5B] dark:bg-[#12243A]">
            <h2 className="text-lg font-bold text-[#14283F] dark:text-[#F1F5F9]">
              {t.patientCardNewVisitButton}
            </h2>
            {formError && (
              <div className="mt-3">
                <AlertBanner type="error" message={formError} onClose={() => setFormError(null)} />
              </div>
            )}
            <form onSubmit={handleCreateDirectVisit} className="mt-4 space-y-4">
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                  {t.visitSelectDoctorLabel} *
                </label>
                <select
                  value={selectedDoctorId}
                  onChange={(e) => setSelectedDoctorId(e.target.value)}
                  required
                  className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                >
                  <option value="">{t.visitDoctorRequiredError}</option>
                  {doctors.map((d) => (
                    <option key={d.id} value={String(d.id)}>
                      {d.full_name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                  {t.visitDateLabel}
                </label>
                <input
                  type="date"
                  value={visitDate}
                  onChange={(e) => setVisitDate(e.target.value)}
                  className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                  {t.visitDiagnosisLabel}
                </label>
                <input
                  type="text"
                  value={diagnosis}
                  onChange={(e) => setDiagnosis(e.target.value)}
                  placeholder={t.visitDiagnosisPlaceholder}
                  maxLength={2000}
                  className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                  {t.visitNotesLabel}
                </label>
                <textarea
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder={t.visitNotesPlaceholder}
                  rows={2}
                  maxLength={4000}
                  className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <AppButton
                  variant="secondary"
                  size="sm"
                  onClick={() => setIsModalOpen(false)}
                  disabled={isSaving}
                >
                  {t.cancel}
                </AppButton>
                <AppButton type="submit" variant="primary" size="sm" loading={isSaving}>
                  {t.adminSave}
                </AppButton>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
