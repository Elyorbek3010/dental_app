import React, { useCallback, useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Calendar,
  ClipboardList,
  Plus,
  Search,
  Ticket,
  UserRound,
} from 'lucide-react';
import { fetchDoctors } from '../api/reception';
import {
  createVisitApi,
  listClinicPatientsApi,
  listEligibleQueueTicketsApi,
  listVisitsApi,
} from '../api/visits';
import { useAuth } from '../context/useAuth';
import { useI18n } from '../i18n/useI18n';
import type { Doctor } from '../types/reception';
import type {
  ClinicPatientSummary,
  EligibleQueueTicket,
  VisitDetail,
} from '../types/visits';
import { formatMoney } from '../utils/formatMoney';
import { AlertBanner } from '../components/common/AlertBanner';
import { AppButton } from '../components/common/AppButton';
import { EmptyState } from '../components/common/EmptyState';
import { LoadingSkeleton } from '../components/common/LoadingSkeleton';
import { PageHeader } from '../components/common/PageHeader';

const PAGE_SIZE = 20;

export const VisitsPage: React.FC = () => {
  const { user } = useAuth();
  const { t, language } = useI18n();
  const location = useLocation();
  const navigate = useNavigate();

  const basePath = location.pathname.startsWith('/admin') ? '/admin' : '/reception';
  const clinicId = user?.clinic_id ?? null;

  const [visits, setVisits] = useState<VisitDetail[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [patients, setPatients] = useState<ClinicPatientSummary[]>([]);
  const [eligibleTickets, setEligibleTickets] = useState<EligibleQueueTicket[]>([]);

  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // Filters
  const [searchQuery, setSearchQuery] = useState('');
  const [filterDoctorId, setFilterDoctorId] = useState<string>('ALL');

  // Create Modal
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [visitMode, setVisitMode] = useState<'DIRECT' | 'QUEUE'>('DIRECT');
  const [selectedTicketId, setSelectedTicketId] = useState<string>('');
  const [selectedPatientId, setSelectedPatientId] = useState<string>('');
  const [selectedDoctorId, setSelectedDoctorId] = useState<string>('');
  const [visitDate, setVisitDate] = useState<string>('');
  const [diagnosis, setDiagnosis] = useState<string>('');
  const [notes, setNotes] = useState<string>('');
  const [isSaving, setIsSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const reloadVisits = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await listVisitsApi({
        doctor_id: filterDoctorId !== 'ALL' ? Number(filterDoctorId) : undefined,
        q: searchQuery.trim() || undefined,
        limit: PAGE_SIZE,
        offset,
      });
      setVisits(res.items);
      setTotal(res.total);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : t.errorGeneric);
    } finally {
      setIsLoading(false);
    }
  }, [filterDoctorId, searchQuery, offset, t.errorGeneric]);

  useEffect(() => {
    let isCancelled = false;
    Promise.all([
      listVisitsApi({
        doctor_id: filterDoctorId !== 'ALL' ? Number(filterDoctorId) : undefined,
        q: searchQuery.trim() || undefined,
        limit: PAGE_SIZE,
        offset,
      }),
      clinicId ? fetchDoctors(clinicId) : Promise.resolve([]),
    ])
      .then(([visitsRes, docsRes]) => {
        if (!isCancelled) {
          setVisits(visitsRes.items);
          setTotal(visitsRes.total);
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
  }, [clinicId, filterDoctorId, searchQuery, offset, language, t.errorGeneric]);

  const handleOpenCreate = async () => {
    setFormError(null);
    setVisitMode('DIRECT');
    setSelectedTicketId('');
    setSelectedPatientId('');
    setSelectedDoctorId(doctors[0] ? String(doctors[0].id) : '');
    setVisitDate('');
    setDiagnosis('');
    setNotes('');
    setIsCreateOpen(true);

    try {
      const [pts, tix] = await Promise.all([
        listClinicPatientsApi(),
        listEligibleQueueTicketsApi(),
      ]);
      setPatients(pts);
      setEligibleTickets(tix);
      if (pts.length > 0) {
        setSelectedPatientId(String(pts[0].id));
      }
    } catch (err: unknown) {
      setFormError(err instanceof Error ? err.message : t.errorGeneric);
    }
  };

  const handleSelectTicket = (ticketIdStr: string) => {
    setSelectedTicketId(ticketIdStr);
    const ticket = eligibleTickets.find((item) => String(item.ticket_id) === ticketIdStr);
    if (ticket) {
      setSelectedPatientId(String(ticket.patient_id));
      setSelectedDoctorId(String(ticket.doctor_id));
      setVisitDate(ticket.queue_date);
    }
  };

  const handleCreateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (visitMode === 'QUEUE' && !selectedTicketId) {
      setFormError(t.visitTicketRequiredError);
      return;
    }
    if (!selectedPatientId) {
      setFormError(t.visitPatientRequiredError);
      return;
    }
    if (!selectedDoctorId) {
      setFormError(t.visitDoctorRequiredError);
      return;
    }

    setIsSaving(true);
    setFormError(null);
    try {
      const created = await createVisitApi({
        patient_id: Number(selectedPatientId),
        doctor_id: Number(selectedDoctorId),
        queue_ticket_id: visitMode === 'QUEUE' ? Number(selectedTicketId) : null,
        visit_date: visitDate || null,
        diagnosis: diagnosis.trim() || null,
        notes: notes.trim() || null,
      });
      setIsCreateOpen(false);
      setSuccessMessage(t.visitCreatedSuccess);
      await reloadVisits();
      navigate(`${basePath}/visits/${created.id}`);
    } catch (err: unknown) {
      setFormError(err instanceof Error ? err.message : t.errorGeneric);
    } finally {
      setIsSaving(false);
    }
  };

  const canPrev = offset > 0;
  const canNext = offset + PAGE_SIZE < total;

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.visitsTitle}
        subtitle={t.visitsSubtitle}
        icon={<ClipboardList className="h-5 w-5" />}
        actions={
          <AppButton
            variant="primary"
            size="sm"
            onClick={handleOpenCreate}
            icon={<Plus className="h-4 w-4" />}
          >
            {t.visitCreateButton}
          </AppButton>
        }
      />

      {error && <AlertBanner type="error" message={error} onClose={() => setError(null)} />}
      {successMessage && (
        <AlertBanner
          type="success"
          message={successMessage}
          onClose={() => setSuccessMessage(null)}
        />
      )}

      {/* Filters */}
      <div className="rounded-2xl border border-[#DCE9EE] bg-white p-4 shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A]">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-12">
          <div className="relative md:col-span-7">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B] dark:text-[#A5B4C7]" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => {
                setOffset(0);
                setSearchQuery(e.target.value);
              }}
              placeholder={t.visitSearchPlaceholder}
              className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] py-2 pl-9 pr-3 text-sm text-[#14283F] placeholder-[#64748B] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9] dark:placeholder-[#A5B4C7]"
            />
          </div>
          <div className="md:col-span-5">
            <select
              value={filterDoctorId}
              onChange={(e) => {
                setOffset(0);
                setFilterDoctorId(e.target.value);
              }}
              aria-label={t.visitSelectDoctorLabel}
              className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
            >
              <option value="ALL">{t.allDoctors}</option>
              {doctors.map((doc) => (
                <option key={doc.id} value={String(doc.id)}>
                  {doc.full_name}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* Visits Table */}
      <div className="overflow-hidden rounded-2xl border border-[#DCE9EE] bg-white shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A]">
        {isLoading ? (
          <div className="p-6">
            <LoadingSkeleton rows={5} />
          </div>
        ) : visits.length === 0 ? (
          <div className="p-8">
            <EmptyState
              title={t.visitEmptyTitle}
              description={t.visitEmptySubtitle}
              icon={<ClipboardList className="h-8 w-8" />}
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#DCE9EE] bg-[#F5FAFB] text-xs font-bold uppercase tracking-wider text-[#64748B] dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#A5B4C7]">
                <tr>
                  <th className="px-4 py-3">{t.visitDateLabel}</th>
                  <th className="px-4 py-3">{t.visitSelectPatientLabel}</th>
                  <th className="px-4 py-3">{t.visitSelectDoctorLabel}</th>
                  <th className="px-4 py-3">{t.visitPerformedServicesTitle}</th>
                  <th className="px-4 py-3 text-right">{t.visitSubtotalLabel}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#DCE9EE] dark:divide-[#253F5B]">
                {visits.map((v) => (
                  <tr
                    key={v.id}
                    onClick={() => navigate(`${basePath}/visits/${v.id}`)}
                    className="cursor-pointer transition-colors hover:bg-[#F5FAFB]/80 dark:hover:bg-[#1A3047]/40"
                  >
                    <td className="px-4 py-3.5 whitespace-nowrap">
                      <div className="flex items-center gap-1.5 font-semibold text-[#14283F] dark:text-[#F1F5F9]">
                        <Calendar className="h-3.5 w-3.5 text-[#0D9488]" />
                        {v.visit_date}
                      </div>
                      <div className="mt-1">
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
                    </td>
                    <td className="px-4 py-3.5">
                      <Link
                        to={`${basePath}/patients/${v.patient_id}`}
                        onClick={(e) => e.stopPropagation()}
                        className="inline-flex items-center gap-1.5 font-semibold text-[#0F766E] hover:underline dark:text-[#2DD4BF]"
                      >
                        <UserRound className="h-3.5 w-3.5" />
                        {v.patient_name}
                      </Link>
                      {v.patient_phone && (
                        <div className="text-xs text-[#64748B] dark:text-[#A5B4C7]">
                          {v.patient_phone}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="font-medium text-[#14283F] dark:text-[#F1F5F9]">
                        {v.doctor_name}
                      </div>
                      {v.specialization_name && (
                        <div className="text-xs text-[#64748B] dark:text-[#A5B4C7]">
                          {v.specialization_name}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                        {v.services_count}
                      </div>
                      {v.diagnosis && (
                        <div className="mt-0.5 text-xs text-[#64748B] dark:text-[#A5B4C7] line-clamp-1">
                          {v.diagnosis}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3.5 text-right font-mono font-bold tabular-nums text-[#14283F] dark:text-[#F1F5F9]">
                      {formatMoney(v.services_total, v.currency)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {total > PAGE_SIZE && (
          <div className="flex items-center justify-between border-t border-[#DCE9EE] px-4 py-3 dark:border-[#253F5B]">
            <span className="text-xs text-[#64748B] dark:text-[#A5B4C7]">
              {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} / {total}
            </span>
            <div className="flex gap-2">
              <AppButton
                variant="secondary"
                size="xs"
                disabled={!canPrev}
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              >
                {t.visitPaginationPrev}
              </AppButton>
              <AppButton
                variant="secondary"
                size="xs"
                disabled={!canNext}
                onClick={() => setOffset(offset + PAGE_SIZE)}
              >
                {t.visitPaginationNext}
              </AppButton>
            </div>
          </div>
        )}
      </div>

      {/* Create Visit Modal */}
      {isCreateOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-lg rounded-2xl border border-[#DCE9EE] bg-white p-6 shadow-xl dark:border-[#253F5B] dark:bg-[#12243A]">
            <h2 className="text-lg font-bold text-[#14283F] dark:text-[#F1F5F9]">
              {t.visitCreateTitle}
            </h2>

            {/* Mode Switch */}
            <div className="mt-4 grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => {
                  setVisitMode('DIRECT');
                  setSelectedTicketId('');
                }}
                className={`rounded-xl px-3 py-2 text-xs font-semibold transition-colors cursor-pointer ${
                  visitMode === 'DIRECT'
                    ? 'bg-[#0D9488] text-white dark:bg-[#14B8A6] dark:text-[#07131D]'
                    : 'bg-[#F5FAFB] text-[#64748B] dark:bg-[#0B1728] dark:text-[#A5B4C7]'
                }`}
              >
                {t.visitModeDirect}
              </button>
              <button
                type="button"
                onClick={() => setVisitMode('QUEUE')}
                className={`rounded-xl px-3 py-2 text-xs font-semibold transition-colors cursor-pointer ${
                  visitMode === 'QUEUE'
                    ? 'bg-[#0D9488] text-white dark:bg-[#14B8A6] dark:text-[#07131D]'
                    : 'bg-[#F5FAFB] text-[#64748B] dark:bg-[#0B1728] dark:text-[#A5B4C7]'
                }`}
              >
                {t.visitModeQueueLinked}
              </button>
            </div>

            {formError && (
              <div className="mt-3">
                <AlertBanner type="error" message={formError} onClose={() => setFormError(null)} />
              </div>
            )}

            <form onSubmit={handleCreateSubmit} className="mt-4 space-y-4">
              {visitMode === 'QUEUE' ? (
                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                    {t.visitSelectTicketLabel} *
                  </label>
                  {eligibleTickets.length === 0 ? (
                    <p className="rounded-xl border border-dashed border-[#DCE9EE] p-3 text-xs text-[#64748B] dark:border-[#253F5B] dark:text-[#A5B4C7]">
                      {t.visitNoEligibleTickets}
                    </p>
                  ) : (
                    <select
                      value={selectedTicketId}
                      onChange={(e) => handleSelectTicket(e.target.value)}
                      required
                      className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                    >
                      <option value="">{t.visitTicketRequiredError}</option>
                      {eligibleTickets.map((item) => (
                        <option key={item.ticket_id} value={String(item.ticket_id)}>
                          #{item.ticket_number} — {item.patient_name} ({item.doctor_name},{' '}
                          {item.queue_date})
                        </option>
                      ))}
                    </select>
                  )}
                </div>
              ) : (
                <>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                      {t.visitSelectPatientLabel} *
                    </label>
                    <select
                      value={selectedPatientId}
                      onChange={(e) => setSelectedPatientId(e.target.value)}
                      required
                      className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                    >
                      <option value="">{t.visitPatientRequiredError}</option>
                      {patients.map((p) => (
                        <option key={p.id} value={String(p.id)}>
                          {p.full_name} ({p.phone})
                        </option>
                      ))}
                    </select>
                  </div>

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
                </>
              )}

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
                  className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] placeholder-[#64748B] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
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
                  className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] placeholder-[#64748B] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                />
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <AppButton
                  variant="secondary"
                  size="sm"
                  onClick={() => setIsCreateOpen(false)}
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
