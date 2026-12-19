import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  BriefcaseMedical,
  CheckCircle2,
  Edit2,
  Plus,
  Power,
  Search,
  XCircle,
} from 'lucide-react';
import {
  activateAdminServiceApi,
  createAdminServiceApi,
  deactivateAdminServiceApi,
  listAdminServicesApi,
  listAdminSpecializationsApi,
  updateAdminServiceApi,
} from '../../api/admin';
import type { AdminSpecialization, ClinicService } from '../../types/admin';
import { useI18n } from '../../i18n/useI18n';
import { AlertBanner } from '../../components/common/AlertBanner';
import { AppButton } from '../../components/common/AppButton';
import { ConfirmModal } from '../../components/common/ConfirmModal';
import { EmptyState } from '../../components/common/EmptyState';
import { LoadingSkeleton } from '../../components/common/LoadingSkeleton';
import { PageHeader } from '../../components/common/PageHeader';

const PRICE_REGEX = /^\d+(\.\d{1,2})?$/;

function formatPrice(price: string | number, currency: string): string {
  const num = typeof price === 'number' ? price : Number(price);
  if (!Number.isFinite(num)) {
    return `${price} ${currency}`;
  }
  const hasFraction = Math.abs(num - Math.trunc(num)) > 0.0001;
  const formatted = new Intl.NumberFormat('ru-RU', {
    minimumFractionDigits: hasFraction ? 2 : 0,
    maximumFractionDigits: 2,
  }).format(num);
  return `${formatted} ${currency}`;
}

export const AdminServicesPage: React.FC = () => {
  const { t, language } = useI18n();

  const [services, setServices] = useState<ClinicService[]>([]);
  const [specializations, setSpecializations] = useState<AdminSpecialization[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // Filters
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedSpecId, setSelectedSpecId] = useState<string>('ALL');
  const [filterStatus, setFilterStatus] = useState<'ALL' | 'ACTIVE' | 'INACTIVE'>('ALL');

  // Create/Edit modal
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingService, setEditingService] = useState<ClinicService | null>(null);
  const [formSpecId, setFormSpecId] = useState<string>('');
  const [formName, setFormName] = useState('');
  const [formDescription, setFormDescription] = useState('');
  const [formPrice, setFormPrice] = useState('');
  const [formCurrency, setFormCurrency] = useState('UZS');
  const [isSaving, setIsSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // Activate / Deactivate confirmation
  const [toggleTarget, setToggleTarget] = useState<ClinicService | null>(null);
  const [isToggling, setIsToggling] = useState(false);

  const getLocalizedSpecName = useCallback(
    (spec: AdminSpecialization): string => {
      if (language === 'ru' && spec.name_ru) return spec.name_ru;
      if (language === 'en' && spec.name_en) return spec.name_en;
      return spec.name_uz || spec.name_ru || spec.name_en || '';
    },
    [language]
  );

  const loadData = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [specsData, servicesData] = await Promise.all([
        listAdminSpecializationsApi(),
        listAdminServicesApi(),
      ]);
      setSpecializations(specsData);
      setServices(servicesData);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : t.errorGeneric);
    } finally {
      setIsLoading(false);
    }
  }, [t.errorGeneric]);

  useEffect(() => {
    let isCancelled = false;
    Promise.all([listAdminSpecializationsApi(), listAdminServicesApi()])
      .then(([specsData, servicesData]) => {
        if (!isCancelled) {
          setSpecializations(specsData);
          setServices(servicesData);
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
  }, [t.errorGeneric, language]);

  const activeSpecializations = useMemo(
    () => specializations.filter((s) => s.is_active),
    [specializations]
  );

  const filteredServices = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return services.filter((svc) => {
      if (selectedSpecId !== 'ALL' && String(svc.specialization_id) !== selectedSpecId) {
        return false;
      }
      if (filterStatus === 'ACTIVE' && !svc.is_active) return false;
      if (filterStatus === 'INACTIVE' && svc.is_active) return false;
      if (q) {
        const nameMatch = svc.name.toLowerCase().includes(q);
        const descMatch = (svc.description || '').toLowerCase().includes(q);
        if (!nameMatch && !descMatch) return false;
      }
      return true;
    });
  }, [services, selectedSpecId, filterStatus, searchQuery]);

  const handleOpenCreate = () => {
    setEditingService(null);
    const defaultSpec = activeSpecializations[0] || specializations[0];
    setFormSpecId(defaultSpec ? String(defaultSpec.id) : '');
    setFormName('');
    setFormDescription('');
    setFormPrice('');
    setFormCurrency('UZS');
    setFormError(null);
    setIsModalOpen(true);
  };

  const handleOpenEdit = (svc: ClinicService) => {
    setEditingService(svc);
    setFormSpecId(String(svc.specialization_id));
    setFormName(svc.name);
    setFormDescription(svc.description || '');
    setFormPrice(String(svc.price));
    setFormCurrency(svc.currency || 'UZS');
    setFormError(null);
    setIsModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmedName = formName.trim();
    const trimmedPrice = formPrice.trim();

    if (!trimmedName) {
      setFormError(t.serviceNameRequiredError);
      return;
    }
    if (!formSpecId) {
      setFormError(t.serviceDepartmentRequiredError);
      return;
    }
    if (!PRICE_REGEX.test(trimmedPrice)) {
      setFormError(t.servicePriceInvalidError);
      return;
    }

    setIsSaving(true);
    setFormError(null);
    try {
      if (editingService) {
        await updateAdminServiceApi(editingService.id, {
          specialization_id: Number(formSpecId),
          name: trimmedName,
          description: formDescription.trim() || null,
          price: trimmedPrice,
          currency: formCurrency,
        });
        setSuccessMessage(t.serviceUpdatedSuccess);
      } else {
        await createAdminServiceApi({
          specialization_id: Number(formSpecId),
          name: trimmedName,
          description: formDescription.trim() || null,
          price: trimmedPrice,
          currency: formCurrency,
        });
        setSuccessMessage(t.serviceCreatedSuccess);
      }
      setIsModalOpen(false);
      await loadData();
    } catch (err: unknown) {
      setFormError(err instanceof Error ? err.message : t.errorGeneric);
    } finally {
      setIsSaving(false);
    }
  };

  const handleConfirmToggle = async () => {
    if (!toggleTarget) return;
    setIsToggling(true);
    setError(null);
    try {
      if (toggleTarget.is_active) {
        await deactivateAdminServiceApi(toggleTarget.id);
        setSuccessMessage(t.serviceDeactivatedSuccess);
      } else {
        await activateAdminServiceApi(toggleTarget.id);
        setSuccessMessage(t.serviceActivatedSuccess);
      }
      setToggleTarget(null);
      await loadData();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : t.errorGeneric);
      setToggleTarget(null);
    } finally {
      setIsToggling(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.adminServicesTitle}
        subtitle={t.adminServicesSubtitle}
        icon={<BriefcaseMedical className="h-5 w-5" />}
        actions={
          <AppButton
            variant="primary"
            size="sm"
            onClick={handleOpenCreate}
            icon={<Plus className="h-4 w-4" />}
          >
            {t.serviceAddButton}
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

      {/* Filters Toolbar */}
      <div className="rounded-2xl border border-[#DCE9EE] bg-white p-4 shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A]">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-12">
          <div className="relative md:col-span-5">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B] dark:text-[#A5B4C7]" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={t.serviceSearchPlaceholder}
              className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] py-2 pl-9 pr-3 text-sm text-[#14283F] placeholder-[#64748B] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9] dark:placeholder-[#A5B4C7]"
            />
          </div>

          <div className="md:col-span-4">
            <select
              value={selectedSpecId}
              onChange={(e) => setSelectedSpecId(e.target.value)}
              aria-label={t.filterBySpecialization}
              className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
            >
              <option value="ALL">{t.allSpecializations}</option>
              {specializations.map((spec) => (
                <option key={spec.id} value={String(spec.id)}>
                  {getLocalizedSpecName(spec)}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-1.5 md:col-span-3">
            {(['ALL', 'ACTIVE', 'INACTIVE'] as const).map((statusKey) => (
              <button
                key={statusKey}
                type="button"
                onClick={() => setFilterStatus(statusKey)}
                className={`flex-1 rounded-xl px-2.5 py-2 text-xs font-semibold transition-colors cursor-pointer ${
                  filterStatus === statusKey
                    ? 'bg-[#0D9488] text-white dark:bg-[#14B8A6] dark:text-[#07131D]'
                    : 'bg-[#F5FAFB] text-[#64748B] hover:bg-[#EDF6F8] dark:bg-[#0B1728] dark:text-[#A5B4C7] dark:hover:bg-[#1A3047]'
                }`}
              >
                {statusKey === 'ALL'
                  ? t.allStatuses
                  : statusKey === 'ACTIVE'
                    ? t.adminSpecActive
                    : t.adminSpecInactive}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Table / List */}
      <div className="overflow-hidden rounded-2xl border border-[#DCE9EE] bg-white shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A]">
        {isLoading ? (
          <div className="p-6">
            <LoadingSkeleton rows={5} />
          </div>
        ) : filteredServices.length === 0 ? (
          <div className="p-8">
            <EmptyState
              title={t.serviceEmptyTitle}
              description={t.serviceEmptySubtitle}
              icon={<BriefcaseMedical className="h-8 w-8" />}
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#DCE9EE] bg-[#F5FAFB] text-xs font-bold uppercase tracking-wider text-[#64748B] dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#A5B4C7]">
                <tr>
                  <th className="px-4 py-3">{t.serviceNameLabel}</th>
                  <th className="px-4 py-3">{t.serviceDepartmentLabel}</th>
                  <th className="px-4 py-3 text-right">{t.servicePriceLabel}</th>
                  <th className="px-4 py-3">{t.status}</th>
                  <th className="px-4 py-3 text-right">{t.actions}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#DCE9EE] dark:divide-[#253F5B]">
                {filteredServices.map((svc) => (
                  <tr
                    key={svc.id}
                    className="transition-colors hover:bg-[#F5FAFB]/70 dark:hover:bg-[#1A3047]/40"
                  >
                    <td className="px-4 py-3.5">
                      <div className="font-semibold text-[#14283F] dark:text-[#F1F5F9]">
                        {svc.name}
                      </div>
                      {svc.description && (
                        <div className="mt-0.5 text-xs text-[#64748B] dark:text-[#A5B4C7] line-clamp-2">
                          {svc.description}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3.5 text-[#14283F] dark:text-[#E2E8F0]">
                      <span className="inline-flex items-center rounded-lg bg-[#EDF6F8] px-2.5 py-1 text-xs font-semibold text-[#0F766E] dark:bg-[#102E35] dark:text-[#2DD4BF]">
                        {svc.specialization_name || svc.specialization_name_uz || `#${svc.specialization_id}`}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 text-right font-mono font-bold tabular-nums text-[#14283F] dark:text-[#F1F5F9]">
                      {formatPrice(svc.price, svc.currency)}
                    </td>
                    <td className="px-4 py-3.5">
                      {svc.is_active ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          {t.adminSpecActive}
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                          <XCircle className="h-3.5 w-3.5" />
                          {t.adminSpecInactive}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex items-center justify-end gap-2">
                        <AppButton
                          variant="secondary"
                          size="xs"
                          onClick={() => handleOpenEdit(svc)}
                          icon={<Edit2 className="h-3.5 w-3.5" />}
                          title={t.serviceEditTitle}
                        >
                          {t.serviceEditTitle}
                        </AppButton>
                        <AppButton
                          variant={svc.is_active ? 'ghost' : 'primary'}
                          size="xs"
                          onClick={() => setToggleTarget(svc)}
                          icon={<Power className="h-3.5 w-3.5" />}
                        >
                          {svc.is_active ? t.adminSpecDeactivate : t.adminSpecActivate}
                        </AppButton>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Create / Edit Modal */}
      {isModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-lg rounded-2xl border border-[#DCE9EE] bg-white p-6 shadow-xl dark:border-[#253F5B] dark:bg-[#12243A]">
            <h2 className="text-lg font-bold text-[#14283F] dark:text-[#F1F5F9]">
              {editingService ? t.serviceEditTitle : t.serviceCreateTitle}
            </h2>

            {formError && (
              <div className="mt-3">
                <AlertBanner type="error" message={formError} onClose={() => setFormError(null)} />
              </div>
            )}

            <form onSubmit={handleSave} className="mt-4 space-y-4">
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                  {t.serviceDepartmentLabel} *
                </label>
                <select
                  value={formSpecId}
                  onChange={(e) => setFormSpecId(e.target.value)}
                  className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                  required
                >
                  <option value="">{t.serviceDepartmentRequiredError}</option>
                  {specializations.map((spec) => (
                    <option key={spec.id} value={String(spec.id)}>
                      {getLocalizedSpecName(spec)}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                  {t.serviceNameLabel} *
                </label>
                <input
                  type="text"
                  value={formName}
                  onChange={(e) => setFormName(e.target.value)}
                  placeholder={t.serviceNamePlaceholder}
                  maxLength={200}
                  required
                  className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] placeholder-[#64748B] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                />
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="sm:col-span-2">
                  <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                    {t.servicePriceLabel} *
                  </label>
                  <input
                    type="text"
                    inputMode="decimal"
                    value={formPrice}
                    onChange={(e) => setFormPrice(e.target.value)}
                    placeholder="150000"
                    required
                    className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 font-mono text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                    {t.serviceCurrencyLabel}
                  </label>
                  <select
                    value={formCurrency}
                    onChange={(e) => setFormCurrency(e.target.value)}
                    className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                  >
                    <option value="UZS">UZS</option>
                    <option value="USD">USD</option>
                    <option value="EUR">EUR</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                  {t.serviceDescriptionLabel}
                </label>
                <textarea
                  value={formDescription}
                  onChange={(e) => setFormDescription(e.target.value)}
                  placeholder={t.serviceDescriptionPlaceholder}
                  rows={3}
                  maxLength={1000}
                  className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] placeholder-[#64748B] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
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

      <ConfirmModal
        isOpen={toggleTarget !== null}
        title={
          toggleTarget?.is_active
            ? t.serviceDeactivateConfirmTitle
            : t.serviceActivateConfirmTitle
        }
        message={
          toggleTarget
            ? `${toggleTarget.name}: ${
                toggleTarget.is_active
                  ? t.serviceDeactivateConfirmMessage
                  : t.serviceActivateConfirmMessage
              }`
            : ''
        }
        confirmLabel={toggleTarget?.is_active ? t.adminSpecDeactivate : t.adminSpecActivate}
        cancelLabel={t.cancel}
        isDestructive={Boolean(toggleTarget?.is_active)}
        isLoading={isToggling}
        onConfirm={handleConfirmToggle}
        onCancel={() => setToggleTarget(null)}
      />
    </div>
  );
};
