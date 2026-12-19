import React, { useCallback, useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { Calendar, Phone, Plus, Search, UserRound } from 'lucide-react';
import { createClinicPatientApi, listClinicPatientsApi } from '../api/visits';
import { useI18n } from '../i18n/useI18n';
import type { ClinicPatientSummary } from '../types/visits';
import { AlertBanner } from '../components/common/AlertBanner';
import { AppButton } from '../components/common/AppButton';
import { EmptyState } from '../components/common/EmptyState';
import { LoadingSkeleton } from '../components/common/LoadingSkeleton';
import { PageHeader } from '../components/common/PageHeader';

export const PatientsPage: React.FC = () => {
  const { t } = useI18n();
  const location = useLocation();
  const navigate = useNavigate();

  const basePath = location.pathname.startsWith('/admin') ? '/admin' : '/reception';

  const [patients, setPatients] = useState<ClinicPatientSummary[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // Create patient modal
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [fullName, setFullName] = useState('');
  const [phone, setPhone] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const reloadPatients = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await listClinicPatientsApi(searchQuery.trim() || undefined);
      setPatients(data);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : t.errorGeneric);
    } finally {
      setIsLoading(false);
    }
  }, [searchQuery, t.errorGeneric]);

  useEffect(() => {
    let isCancelled = false;
    listClinicPatientsApi(searchQuery.trim() || undefined)
      .then((data) => {
        if (!isCancelled) {
          setPatients(data);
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
  }, [searchQuery, t.errorGeneric]);

  const handleCreatePatient = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!fullName.trim() || !phone.trim()) {
      setFormError(t.errorGeneric);
      return;
    }
    setIsSaving(true);
    setFormError(null);
    try {
      const created = await createClinicPatientApi({
        full_name: fullName.trim(),
        phone: phone.trim(),
      });
      setIsCreateOpen(false);
      setFullName('');
      setPhone('');
      setSuccessMessage(t.patientCreatedSuccess);
      await reloadPatients();
      navigate(`${basePath}/patients/${created.id}`);
    } catch (err: unknown) {
      setFormError(err instanceof Error ? err.message : t.errorGeneric);
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.patientsTitle}
        subtitle={t.patientsSubtitle}
        icon={<UserRound className="h-5 w-5" />}
        actions={
          <AppButton
            variant="primary"
            size="sm"
            onClick={() => {
              setFormError(null);
              setIsCreateOpen(true);
            }}
            icon={<Plus className="h-4 w-4" />}
          >
            {t.patientAddButton}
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

      <div className="rounded-2xl border border-[#DCE9EE] bg-white p-4 shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A]">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B] dark:text-[#A5B4C7]" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder={t.patientSearchPlaceholder}
            className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] py-2 pl-9 pr-3 text-sm text-[#14283F] placeholder-[#64748B] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9] dark:placeholder-[#A5B4C7]"
          />
        </div>
      </div>

      <div className="overflow-hidden rounded-2xl border border-[#DCE9EE] bg-white shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A]">
        {isLoading ? (
          <div className="p-6">
            <LoadingSkeleton rows={5} />
          </div>
        ) : patients.length === 0 ? (
          <div className="p-8">
            <EmptyState
              title={t.patientEmptyTitle}
              description={t.patientEmptySubtitle}
              icon={<UserRound className="h-8 w-8" />}
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#DCE9EE] bg-[#F5FAFB] text-xs font-bold uppercase tracking-wider text-[#64748B] dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#A5B4C7]">
                <tr>
                  <th className="px-4 py-3">{t.visitSelectPatientLabel}</th>
                  <th className="px-4 py-3">{t.phoneLabel}</th>
                  <th className="px-4 py-3 text-right">{t.patientVisitsCountCol}</th>
                  <th className="px-4 py-3">{t.patientLastVisitCol}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#DCE9EE] dark:divide-[#253F5B]">
                {patients.map((p) => (
                  <tr
                    key={p.id}
                    onClick={() => navigate(`${basePath}/patients/${p.id}`)}
                    className="cursor-pointer transition-colors hover:bg-[#F5FAFB]/80 dark:hover:bg-[#1A3047]/40"
                  >
                    <td className="px-4 py-3.5 font-semibold text-[#14283F] dark:text-[#F1F5F9]">
                      {p.full_name}
                    </td>
                    <td className="px-4 py-3.5 text-[#64748B] dark:text-[#A5B4C7]">
                      <span className="inline-flex items-center gap-1.5 font-mono text-xs">
                        <Phone className="h-3.5 w-3.5" />
                        {p.phone}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 text-right font-mono font-bold text-[#0F766E] dark:text-[#2DD4BF]">
                      {p.visit_count}
                    </td>
                    <td className="px-4 py-3.5 text-xs text-[#64748B] dark:text-[#A5B4C7]">
                      {p.last_visit_date ? (
                        <span className="inline-flex items-center gap-1.5">
                          <Calendar className="h-3.5 w-3.5 text-[#0D9488]" />
                          {p.last_visit_date}
                        </span>
                      ) : (
                        '—'
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Create Patient Modal */}
      {isCreateOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl border border-[#DCE9EE] bg-white p-6 shadow-xl dark:border-[#253F5B] dark:bg-[#12243A]">
            <h2 className="text-lg font-bold text-[#14283F] dark:text-[#F1F5F9]">
              {t.patientCreateTitle}
            </h2>
            {formError && (
              <div className="mt-3">
                <AlertBanner type="error" message={formError} onClose={() => setFormError(null)} />
              </div>
            )}
            <form onSubmit={handleCreatePatient} className="mt-4 space-y-4">
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                  {t.patientName} *
                </label>
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                  maxLength={255}
                  className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                  {t.phoneLabel} *
                </label>
                <input
                  type="tel"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="+998901234567"
                  required
                  maxLength={30}
                  className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 font-mono text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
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
