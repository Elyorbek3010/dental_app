import React, { useCallback, useEffect, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  Calendar,
  ClipboardList,
  Info,
  Plus,
  Save,
  Stethoscope,
  Ticket,
  Trash2,
  UserRound,
} from 'lucide-react';
import { fetchActiveServices } from '../api/reception';
import {
  addVisitServiceApi,
  getVisitDetailApi,
  removeVisitServiceApi,
  updateVisitApi,
} from '../api/visits';
import { useI18n } from '../i18n/useI18n';
import type { ClinicService } from '../types/admin';
import type { VisitDetail, VisitServiceLine } from '../types/visits';
import { formatMoney, isValidFdiTooth } from '../utils/formatMoney';
import { AlertBanner } from '../components/common/AlertBanner';
import { AppButton } from '../components/common/AppButton';
import { ConfirmModal } from '../components/common/ConfirmModal';
import { LoadingSkeleton } from '../components/common/LoadingSkeleton';
import { PageHeader } from '../components/common/PageHeader';

export const VisitDetailPage: React.FC = () => {
  const { visitId } = useParams<{ visitId: string }>();
  const location = useLocation();
  const { t, language } = useI18n();

  const basePath = location.pathname.startsWith('/admin') ? '/admin' : '/reception';
  const numericVisitId = Number(visitId);

  const [visit, setVisit] = useState<VisitDetail | null>(null);
  const [departmentServices, setDepartmentServices] = useState<ClinicService[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // Editable metadata
  const [editDate, setEditDate] = useState('');
  const [editDiagnosis, setEditDiagnosis] = useState('');
  const [editNotes, setEditNotes] = useState('');
  const [isSavingMeta, setIsSavingMeta] = useState(false);

  // Add performed service form
  const [selectedServiceId, setSelectedServiceId] = useState('');
  const [quantity, setQuantity] = useState('1');
  const [toothNumber, setToothNumber] = useState('');
  const [serviceFormError, setServiceFormError] = useState<string | null>(null);
  const [isAddingService, setIsAddingService] = useState(false);

  // Remove confirmation
  const [removeTarget, setRemoveTarget] = useState<VisitServiceLine | null>(null);
  const [isRemoving, setIsRemoving] = useState(false);

  const loadVisit = useCallback(async () => {
    if (!Number.isFinite(numericVisitId) || numericVisitId <= 0) return;
    try {
      const data = await getVisitDetailApi(numericVisitId);
      setVisit(data);
      setEditDate(data.visit_date);
      setEditDiagnosis(data.diagnosis || '');
      setEditNotes(data.notes || '');
      const svcList = await fetchActiveServices({ specializationId: data.specialization_id });
      setDepartmentServices(svcList);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : t.errorGeneric);
    }
  }, [numericVisitId, t.errorGeneric]);

  useEffect(() => {
    if (!Number.isFinite(numericVisitId) || numericVisitId <= 0) return;
    let isCancelled = false;
    getVisitDetailApi(numericVisitId)
      .then(async (data) => {
        const svcList = await fetchActiveServices({ specializationId: data.specialization_id });
        if (!isCancelled) {
          setVisit(data);
          setEditDate(data.visit_date);
          setEditDiagnosis(data.diagnosis || '');
          setEditNotes(data.notes || '');
          setDepartmentServices(svcList);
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
  }, [numericVisitId, language, t.errorGeneric]);

  const handleSaveMeta = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!visit) return;
    setIsSavingMeta(true);
    setError(null);
    try {
      const updated = await updateVisitApi(visit.id, {
        visit_date: editDate || visit.visit_date,
        diagnosis: editDiagnosis.trim() || null,
        notes: editNotes.trim() || null,
      });
      setVisit(updated);
      setSuccessMessage(t.visitUpdatedSuccess);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : t.errorGeneric);
    } finally {
      setIsSavingMeta(false);
    }
  };

  const handleAddService = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!visit) return;
    if (!selectedServiceId) {
      setServiceFormError(t.visitServiceRequiredError);
      return;
    }
    const qty = Number(quantity);
    if (!Number.isInteger(qty) || qty < 1) {
      setServiceFormError(t.errorGeneric);
      return;
    }
    if (!isValidFdiTooth(toothNumber)) {
      setServiceFormError(t.visitToothInvalidError);
      return;
    }

    setIsAddingService(true);
    setServiceFormError(null);
    try {
      await addVisitServiceApi(visit.id, {
        service_id: Number(selectedServiceId),
        quantity: qty,
        tooth_number: toothNumber.trim() || null,
      });
      setSelectedServiceId('');
      setQuantity('1');
      setToothNumber('');
      setSuccessMessage(t.visitServiceAddedSuccess);
      await loadVisit();
    } catch (err: unknown) {
      setServiceFormError(err instanceof Error ? err.message : t.errorGeneric);
    } finally {
      setIsAddingService(false);
    }
  };

  const handleConfirmRemove = async () => {
    if (!visit || !removeTarget) return;
    setIsRemoving(true);
    try {
      await removeVisitServiceApi(visit.id, removeTarget.id);
      setRemoveTarget(null);
      setSuccessMessage(t.visitServiceRemovedSuccess);
      await loadVisit();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : t.errorGeneric);
      setRemoveTarget(null);
    } finally {
      setIsRemoving(false);
    }
  };

  if (isLoading) {
    return (
      <div className="rounded-2xl border border-[#DCE9EE] bg-white p-6 dark:border-[#253F5B] dark:bg-[#12243A]">
        <LoadingSkeleton rows={6} />
      </div>
    );
  }

  if (!visit) {
    return (
      <div className="space-y-4">
        <Link
          to={`${basePath}/visits`}
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#0F766E] hover:underline dark:text-[#2DD4BF]"
        >
          <ArrowLeft className="h-4 w-4" />
          {t.visitBackToList}
        </Link>
        {error && <AlertBanner type="error" message={error} onClose={() => setError(null)} />}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link
          to={`${basePath}/visits`}
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#64748B] hover:text-[#14283F] dark:text-[#A5B4C7] dark:hover:text-[#F1F5F9]"
        >
          <ArrowLeft className="h-4 w-4" />
          {t.visitBackToList}
        </Link>
        <Link
          to={`${basePath}/patients/${visit.patient_id}`}
          className="inline-flex items-center gap-1.5 rounded-xl bg-[#EDF6F8] px-3 py-1.5 text-xs font-semibold text-[#0F766E] hover:bg-[#DDF0F4] dark:bg-[#102E35] dark:text-[#2DD4BF]"
        >
          <UserRound className="h-3.5 w-3.5" />
          {t.visitOpenPatientCard}
        </Link>
      </div>

      <PageHeader
        title={`${t.visitDetailTitle} #${visit.id}`}
        subtitle={`${visit.patient_name} · ${visit.doctor_name}`}
        icon={<ClipboardList className="h-5 w-5" />}
      />

      {error && <AlertBanner type="error" message={error} onClose={() => setError(null)} />}
      {successMessage && (
        <AlertBanner
          type="success"
          message={successMessage}
          onClose={() => setSuccessMessage(null)}
        />
      )}

      {/* Summary Cards */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="rounded-2xl border border-[#DCE9EE] bg-white p-4 dark:border-[#253F5B] dark:bg-[#12243A]">
          <div className="text-xs font-semibold text-[#64748B] dark:text-[#A5B4C7]">
            {t.visitSelectPatientLabel}
          </div>
          <div className="mt-1 font-bold text-[#14283F] dark:text-[#F1F5F9]">
            {visit.patient_name}
          </div>
          {visit.patient_phone && (
            <div className="text-xs text-[#64748B] dark:text-[#A5B4C7]">{visit.patient_phone}</div>
          )}
        </div>

        <div className="rounded-2xl border border-[#DCE9EE] bg-white p-4 dark:border-[#253F5B] dark:bg-[#12243A]">
          <div className="text-xs font-semibold text-[#64748B] dark:text-[#A5B4C7]">
            {t.visitSelectDoctorLabel}
          </div>
          <div className="mt-1 flex items-center gap-1.5 font-bold text-[#14283F] dark:text-[#F1F5F9]">
            <Stethoscope className="h-4 w-4 text-[#0D9488]" />
            {visit.doctor_name}
          </div>
          <div className="text-xs text-[#0F766E] dark:text-[#2DD4BF]">
            {visit.specialization_name || `#${visit.specialization_id}`}
          </div>
        </div>

        <div className="rounded-2xl border border-[#DCE9EE] bg-white p-4 dark:border-[#253F5B] dark:bg-[#12243A]">
          <div className="text-xs font-semibold text-[#64748B] dark:text-[#A5B4C7]">
            {t.visitDateLabel}
          </div>
          <div className="mt-1 flex items-center gap-1.5 font-bold text-[#14283F] dark:text-[#F1F5F9]">
            <Calendar className="h-4 w-4 text-[#0D9488]" />
            {visit.visit_date}
          </div>
          <div className="mt-1">
            {visit.queue_ticket_id ? (
              <span className="inline-flex items-center gap-1 rounded-md bg-sky-50 px-2 py-0.5 text-[11px] font-semibold text-sky-700 dark:bg-sky-950/60 dark:text-sky-300">
                <Ticket className="h-3 w-3" />
                {t.visitQueueLinkedBadge} #{visit.ticket_number ?? visit.queue_ticket_id}
              </span>
            ) : (
              <span className="inline-flex items-center rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                {t.visitDirectBadge}
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Performed Services Section */}
      <div className="rounded-2xl border border-[#DCE9EE] bg-white p-5 shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A] space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-bold text-[#14283F] dark:text-[#F1F5F9]">
            {t.visitPerformedServicesTitle}
          </h2>
          <div className="text-sm font-bold text-[#0F766E] dark:text-[#2DD4BF] font-mono tabular-nums">
            {t.visitSubtotalLabel}: {formatMoney(visit.services_total, visit.currency)}
          </div>
        </div>

        <div className="flex items-center gap-2 rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2 text-xs text-[#475569] dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#A5B4C7]">
          <Info className="h-4 w-4 shrink-0 text-[#0D9488]" />
          <span>{t.visitSnapshotNotice}</span>
        </div>

        {visit.services.length === 0 ? (
          <p className="py-4 text-center text-sm text-[#64748B] dark:text-[#A5B4C7]">
            {t.visitNoServicesYet}
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#DCE9EE] bg-[#F5FAFB] text-xs font-bold uppercase tracking-wider text-[#64748B] dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#A5B4C7]">
                <tr>
                  <th className="px-3 py-2.5">{t.serviceNameLabel}</th>
                  <th className="px-3 py-2.5">{t.visitToothNumberLabel}</th>
                  <th className="px-3 py-2.5 text-right">{t.visitUnitPriceCol}</th>
                  <th className="px-3 py-2.5 text-right">{t.visitQuantityCol}</th>
                  <th className="px-3 py-2.5 text-right">{t.visitTotalCol}</th>
                  <th className="px-3 py-2.5 text-right">{t.actions}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#DCE9EE] dark:divide-[#253F5B]">
                {visit.services.map((line) => (
                  <tr key={line.id}>
                    <td className="px-3 py-3 font-semibold text-[#14283F] dark:text-[#F1F5F9]">
                      {line.service_name}
                    </td>
                    <td className="px-3 py-3 text-xs font-mono text-[#64748B] dark:text-[#A5B4C7]">
                      {line.tooth_number || '—'}
                    </td>
                    <td className="px-3 py-3 text-right font-mono tabular-nums text-[#14283F] dark:text-[#E2E8F0]">
                      {formatMoney(line.unit_price, line.currency)}
                    </td>
                    <td className="px-3 py-3 text-right font-mono tabular-nums text-[#14283F] dark:text-[#E2E8F0]">
                      {line.quantity}
                    </td>
                    <td className="px-3 py-3 text-right font-mono font-bold tabular-nums text-[#14283F] dark:text-[#F1F5F9]">
                      {formatMoney(line.total_price, line.currency)}
                    </td>
                    <td className="px-3 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => setRemoveTarget(line)}
                        aria-label={t.visitRemoveServiceTitle}
                        className="rounded-lg p-1.5 text-rose-600 hover:bg-rose-50 dark:text-rose-400 dark:hover:bg-rose-950/40 cursor-pointer"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Add Performed Service Form */}
        <form
          onSubmit={handleAddService}
          className="border-t border-[#DCE9EE] pt-4 dark:border-[#253F5B] space-y-3"
        >
          {serviceFormError && (
            <AlertBanner
              type="error"
              message={serviceFormError}
              onClose={() => setServiceFormError(null)}
            />
          )}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-12">
            <div className="sm:col-span-5">
              <label className="mb-1 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                {t.visitServiceSelectLabel} *
              </label>
              <select
                value={selectedServiceId}
                onChange={(e) => setSelectedServiceId(e.target.value)}
                required
                className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
              >
                <option value="">{t.visitServiceRequiredError}</option>
                {departmentServices.map((svc) => (
                  <option key={svc.id} value={String(svc.id)}>
                    {svc.name} — {formatMoney(svc.price, svc.currency)}
                  </option>
                ))}
              </select>
            </div>
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                {t.visitQuantityLabel} *
              </label>
              <input
                type="number"
                min={1}
                max={100}
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
                required
                className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2 font-mono text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
              />
            </div>
            <div className="sm:col-span-3">
              <label className="mb-1 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                {t.visitToothNumberLabel}
              </label>
              <input
                type="text"
                value={toothNumber}
                onChange={(e) => setToothNumber(e.target.value)}
                placeholder={t.visitToothNumberPlaceholder}
                maxLength={10}
                className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2 font-mono text-sm text-[#14283F] placeholder-[#64748B] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
              />
            </div>
            <div className="flex items-end sm:col-span-2">
              <AppButton
                type="submit"
                variant="primary"
                size="sm"
                loading={isAddingService}
                icon={<Plus className="h-4 w-4" />}
                className="w-full"
              >
                {t.visitAddServiceButton}
              </AppButton>
            </div>
          </div>
        </form>
      </div>

      {/* Diagnosis & Notes Edit Form */}
      <form
        onSubmit={handleSaveMeta}
        className="rounded-2xl border border-[#DCE9EE] bg-white p-5 shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A] space-y-4"
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
              {t.visitDateLabel}
            </label>
            <input
              type="date"
              value={editDate}
              onChange={(e) => setEditDate(e.target.value)}
              className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
            />
          </div>
          <div className="md:col-span-2">
            <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
              {t.visitDiagnosisLabel}
            </label>
            <input
              type="text"
              value={editDiagnosis}
              onChange={(e) => setEditDiagnosis(e.target.value)}
              placeholder={t.visitDiagnosisPlaceholder}
              maxLength={2000}
              className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] placeholder-[#64748B] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
            />
          </div>
        </div>

        <div>
          <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
            {t.visitNotesLabel}
          </label>
          <textarea
            value={editNotes}
            onChange={(e) => setEditNotes(e.target.value)}
            placeholder={t.visitNotesPlaceholder}
            rows={3}
            maxLength={4000}
            className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] placeholder-[#64748B] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
          />
        </div>

        <div className="flex justify-end">
          <AppButton
            type="submit"
            variant="primary"
            size="sm"
            loading={isSavingMeta}
            icon={<Save className="h-4 w-4" />}
          >
            {t.adminSave}
          </AppButton>
        </div>
      </form>

      <ConfirmModal
        isOpen={removeTarget !== null}
        title={t.visitRemoveServiceTitle}
        message={
          removeTarget ? `${removeTarget.service_name}: ${t.visitRemoveServiceMessage}` : ''
        }
        confirmLabel={t.confirm}
        cancelLabel={t.cancel}
        isDestructive={true}
        isLoading={isRemoving}
        onConfirm={handleConfirmRemove}
        onCancel={() => setRemoveTarget(null)}
      />
    </div>
  );
};
