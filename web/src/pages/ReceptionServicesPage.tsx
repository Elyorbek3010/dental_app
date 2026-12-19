import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { BriefcaseMedical, Info, Search } from 'lucide-react';
import { fetchActiveServices, fetchSpecializations } from '../api/reception';
import { useAuth } from '../context/useAuth';
import { useI18n } from '../i18n/useI18n';
import type { ClinicService } from '../types/admin';
import type { Specialization } from '../types/reception';
import { AlertBanner } from '../components/common/AlertBanner';
import { EmptyState } from '../components/common/EmptyState';
import { LoadingSkeleton } from '../components/common/LoadingSkeleton';
import { PageHeader } from '../components/common/PageHeader';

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

export const ReceptionServicesPage: React.FC = () => {
  const { user } = useAuth();
  const { t, language } = useI18n();

  const [services, setServices] = useState<ClinicService[]>([]);
  const [specializations, setSpecializations] = useState<Specialization[]>([]);
  const [selectedSpecId, setSelectedSpecId] = useState<string>('ALL');
  const [searchQuery, setSearchQuery] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const clinicId = user?.clinic_id ?? null;

  const loadCatalog = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [svcData, specData] = await Promise.all([
        fetchActiveServices(),
        clinicId ? fetchSpecializations(clinicId) : Promise.resolve([]),
      ]);
      setServices(svcData);
      setSpecializations(specData);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : t.errorGeneric);
    } finally {
      setIsLoading(false);
    }
  }, [clinicId, t.errorGeneric]);

  useEffect(() => {
    let isCancelled = false;
    Promise.all([
      fetchActiveServices(),
      clinicId ? fetchSpecializations(clinicId) : Promise.resolve([]),
    ])
      .then(([svcData, specData]) => {
        if (!isCancelled) {
          setServices(svcData);
          setSpecializations(specData);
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
  }, [clinicId, t.errorGeneric, language]);

  useEffect(() => {
    const onRefresh = () => {
      loadCatalog();
    };
    window.addEventListener('reception:refresh', onRefresh);
    return () => window.removeEventListener('reception:refresh', onRefresh);
  }, [loadCatalog]);

  const filteredServices = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return services.filter((svc) => {
      if (selectedSpecId !== 'ALL' && String(svc.specialization_id) !== selectedSpecId) {
        return false;
      }
      if (q) {
        const nameMatch = svc.name.toLowerCase().includes(q);
        const descMatch = (svc.description || '').toLowerCase().includes(q);
        if (!nameMatch && !descMatch) return false;
      }
      return true;
    });
  }, [services, selectedSpecId, searchQuery]);

  return (
    <div className="space-y-5">
      <PageHeader
        title={t.receptionServicesTitle}
        subtitle={t.receptionServicesSubtitle}
        icon={<BriefcaseMedical className="h-5 w-5" />}
      />

      <div className="flex items-center gap-2.5 rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3.5 py-2.5 text-xs text-[#475569] dark:border-[#253F5B] dark:bg-[#0F2034] dark:text-[#A5B4C7]">
        <Info className="h-4 w-4 shrink-0 text-[#0D9488] dark:text-[#2DD4BF]" />
        <span>{t.serviceReadOnlyNotice}</span>
      </div>

      {error && <AlertBanner type="error" message={error} onClose={() => setError(null)} />}

      <div className="rounded-2xl border border-[#DCE9EE] bg-white p-4 shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A]">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-12">
          <div className="relative sm:col-span-7">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B] dark:text-[#A5B4C7]" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={t.serviceSearchPlaceholder}
              className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] py-2 pl-9 pr-3 text-sm text-[#14283F] placeholder-[#64748B] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9] dark:placeholder-[#A5B4C7]"
            />
          </div>
          <div className="sm:col-span-5">
            <select
              value={selectedSpecId}
              onChange={(e) => setSelectedSpecId(e.target.value)}
              aria-label={t.filterBySpecialization}
              className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
            >
              <option value="ALL">{t.allSpecializations}</option>
              {specializations.map((spec) => (
                <option key={spec.id} value={String(spec.id)}>
                  {spec.name}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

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
                    <td className="px-4 py-3.5">
                      <span className="inline-flex items-center rounded-lg bg-[#EDF6F8] px-2.5 py-1 text-xs font-semibold text-[#0F766E] dark:bg-[#102E35] dark:text-[#2DD4BF]">
                        {svc.specialization_name || svc.specialization_name_uz || `#${svc.specialization_id}`}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 text-right font-mono font-bold tabular-nums text-[#14283F] dark:text-[#F1F5F9]">
                      {formatPrice(svc.price, svc.currency)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
