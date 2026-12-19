import React, { useCallback, useEffect, useState } from 'react';
import {
  Ban,
  CreditCard,
  Plus,
  RefreshCw,
  RotateCcw,
  Wallet,
} from 'lucide-react';
import {
  correctPaymentApi,
  getVisitFinancialSummaryApi,
  recordVisitPaymentApi,
  refundPaymentApi,
  voidPaymentApi,
} from '../../api/payments';
import { useAuth } from '../../context/useAuth';
import { useI18n } from '../../i18n/useI18n';
import type {
  BalanceStatus,
  PaymentItem,
  PaymentMethod,
  PaymentStatus,
  VisitFinancialSummary,
} from '../../types/payments';
import { formatMoney } from '../../utils/formatMoney';
import { AlertBanner } from '../common/AlertBanner';
import { AppButton } from '../common/AppButton';
import { ConfirmModal } from '../common/ConfirmModal';
import { LoadingSkeleton } from '../common/LoadingSkeleton';

const AMOUNT_REGEX = /^\d{1,10}(\.\d{1,2})?$/;

interface VisitPaymentsSectionProps {
  visitId: number;
  refreshSignal: number;
  onPaymentsChanged?: () => void;
}

export const VisitPaymentsSection: React.FC<VisitPaymentsSectionProps> = ({
  visitId,
  refreshSignal,
  onPaymentsChanged,
}) => {
  const { user } = useAuth();
  const { t } = useI18n();
  const isAdmin = user?.role === 'ADMIN';

  const [summary, setSummary] = useState<VisitFinancialSummary | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // Record payment form
  const [amount, setAmount] = useState('');
  const [currency, setCurrency] = useState('UZS');
  const [method, setMethod] = useState<PaymentMethod>('CASH');
  const [referenceNumber, setReferenceNumber] = useState('');
  const [formError, setFormError] = useState<string | null>(null);
  const [showRecordConfirm, setShowRecordConfirm] = useState(false);
  const [pendingIdempotencyKey, setPendingIdempotencyKey] = useState<string | null>(null);
  const [isRecording, setIsRecording] = useState(false);

  // Admin adjustment modal
  const [adjustMode, setAdjustMode] = useState<'VOID' | 'REFUND' | 'CORRECT' | null>(null);
  const [adjustTarget, setAdjustTarget] = useState<PaymentItem | null>(null);
  const [adjustAmount, setAdjustAmount] = useState('');
  const [adjustMethod, setAdjustMethod] = useState<PaymentMethod>('CASH');
  const [adjustReference, setAdjustReference] = useState('');
  const [adjustReason, setAdjustReason] = useState('');
  const [adjustError, setAdjustError] = useState<string | null>(null);
  const [isAdjusting, setIsAdjusting] = useState(false);

  const reloadSummary = useCallback(async () => {
    try {
      const data = await getVisitFinancialSummaryApi(visitId);
      setSummary(data);
      const firstUnpaid = data.balances.find((b) => Number(b.outstanding_debt) > 0);
      if (firstUnpaid) {
        setCurrency(firstUnpaid.currency);
      }
      setError(null);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : t.errorGeneric);
    }
  }, [visitId, t.errorGeneric]);

  useEffect(() => {
    let isCancelled = false;
    getVisitFinancialSummaryApi(visitId)
      .then((data) => {
        if (!isCancelled) {
          setSummary(data);
          const firstUnpaid = data.balances.find((b) => Number(b.outstanding_debt) > 0);
          if (firstUnpaid) {
            setCurrency(firstUnpaid.currency);
          }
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
  }, [visitId, refreshSignal, t.errorGeneric]);

  const getBalanceStatusLabel = (status: BalanceStatus): string => {
    switch (status) {
      case 'PAID':
        return t.paymentStatusPaid;
      case 'PARTIAL':
        return t.paymentStatusPartial;
      case 'UNPAID':
        return t.paymentStatusUnpaid;
      default:
        return t.paymentStatusNoCharges;
    }
  };

  const getMethodLabel = (m: PaymentMethod): string => {
    if (m === 'CARD') return t.paymentMethodCard;
    if (m === 'TRANSFER') return t.paymentMethodTransfer;
    return t.paymentMethodCash;
  };

  const getPaymentStatusBadge = (status: PaymentStatus): { label: string; cls: string } => {
    switch (status) {
      case 'ACTIVE':
        return {
          label: t.paymentBadgeActive,
          cls: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300',
        };
      case 'PARTIALLY_REFUNDED':
        return {
          label: t.paymentBadgePartiallyRefunded,
          cls: 'bg-amber-50 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300',
        };
      case 'REFUNDED':
        return {
          label: t.paymentBadgeRefunded,
          cls: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300',
        };
      case 'VOIDED':
        return {
          label: t.paymentBadgeVoided,
          cls: 'bg-rose-100 text-rose-700 dark:bg-rose-950/70 dark:text-rose-300',
        };
      case 'CORRECTED':
        return {
          label: t.paymentBadgeCorrected,
          cls: 'bg-sky-50 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300',
        };
    }
  };

  const handleRequestRecord = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = amount.trim();
    if (!AMOUNT_REGEX.test(trimmed) || Number(trimmed) <= 0) {
      setFormError(t.paymentAmountInvalidError);
      return;
    }
    setFormError(null);
    const key =
      typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
        ? crypto.randomUUID()
        : `pay-${visitId}-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    setPendingIdempotencyKey(key);
    setShowRecordConfirm(true);
  };

  const handleConfirmRecord = async () => {
    setIsRecording(true);
    setFormError(null);
    try {
      await recordVisitPaymentApi(visitId, {
        amount: amount.trim(),
        currency,
        payment_method: method,
        reference_number: referenceNumber.trim() || null,
        idempotency_key: pendingIdempotencyKey,
      });
      setShowRecordConfirm(false);
      setPendingIdempotencyKey(null);
      setAmount('');
      setReferenceNumber('');
      setSuccessMessage(t.paymentRecordedSuccess);
      await reloadSummary();
      onPaymentsChanged?.();
    } catch (err: unknown) {
      setShowRecordConfirm(false);
      setFormError(err instanceof Error ? err.message : t.errorGeneric);
    } finally {
      setIsRecording(false);
    }
  };

  const openAdjustModal = (mode: 'VOID' | 'REFUND' | 'CORRECT', payment: PaymentItem) => {
    setAdjustMode(mode);
    setAdjustTarget(payment);
    setAdjustAmount(
      mode === 'REFUND' ? String(payment.refundable_amount) : String(payment.amount)
    );
    setAdjustMethod(payment.payment_method);
    setAdjustReference(payment.reference_number || '');
    setAdjustReason('');
    setAdjustError(null);
  };

  const handleSubmitAdjust = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!adjustMode || !adjustTarget) return;
    const reason = adjustReason.trim();
    if (!reason) {
      setAdjustError(t.paymentReasonRequiredError);
      return;
    }
    if (
      (adjustMode === 'REFUND' || adjustMode === 'CORRECT') &&
      (!AMOUNT_REGEX.test(adjustAmount.trim()) || Number(adjustAmount.trim()) <= 0)
    ) {
      setAdjustError(t.paymentAmountInvalidError);
      return;
    }

    setIsAdjusting(true);
    setAdjustError(null);
    try {
      if (adjustMode === 'VOID') {
        await voidPaymentApi(adjustTarget.id, { reason });
        setSuccessMessage(t.paymentVoidedSuccess);
      } else if (adjustMode === 'REFUND') {
        await refundPaymentApi(adjustTarget.id, {
          amount: adjustAmount.trim(),
          reason,
        });
        setSuccessMessage(t.paymentRefundedSuccess);
      } else {
        await correctPaymentApi(adjustTarget.id, {
          amount: adjustAmount.trim(),
          payment_method: adjustMethod,
          currency: adjustTarget.currency,
          reference_number: adjustReference.trim() || null,
          reason,
        });
        setSuccessMessage(t.paymentCorrectedSuccess);
      }
      setAdjustMode(null);
      setAdjustTarget(null);
      await reloadSummary();
      onPaymentsChanged?.();
    } catch (err: unknown) {
      setAdjustError(err instanceof Error ? err.message : t.errorGeneric);
    } finally {
      setIsAdjusting(false);
    }
  };

  const unpaidCurrencies = (summary?.balances || []).filter(
    (b) => Number(b.outstanding_debt) > 0
  );

  return (
    <div className="rounded-2xl border border-[#DCE9EE] bg-white p-5 shadow-2xs dark:border-[#253F5B] dark:bg-[#12243A] space-y-5">
      <div className="flex items-center gap-2">
        <Wallet className="h-5 w-5 text-[#0D9488]" />
        <h2 className="text-base font-bold text-[#14283F] dark:text-[#F1F5F9]">
          {t.paymentsSectionTitle}
        </h2>
      </div>

      {error && <AlertBanner type="error" message={error} onClose={() => setError(null)} />}
      {successMessage && (
        <AlertBanner
          type="success"
          message={successMessage}
          onClose={() => setSuccessMessage(null)}
        />
      )}

      {isLoading ? (
        <LoadingSkeleton rows={3} />
      ) : (
        <>
          {/* Currency-Separated Financial Balances */}
          {summary && summary.balances.length > 0 && (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {summary.balances.map((b) => (
                <div
                  key={b.currency}
                  className="rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] p-4 dark:border-[#253F5B] dark:bg-[#0B1728]"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold uppercase tracking-wider text-[#64748B] dark:text-[#A5B4C7]">
                      {b.currency}
                    </span>
                    <span
                      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                        b.payment_status === 'PAID'
                          ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
                          : b.payment_status === 'PARTIAL'
                            ? 'bg-amber-100 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300'
                            : 'bg-rose-100 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300'
                      }`}
                    >
                      {getBalanceStatusLabel(b.payment_status)}
                    </span>
                  </div>
                  <div className="mt-3 grid grid-cols-3 gap-2 text-xs">
                    <div>
                      <div className="text-[#64748B] dark:text-[#A5B4C7]">
                        {t.paymentBilledLabel}
                      </div>
                      <div className="mt-0.5 font-mono font-bold text-[#14283F] dark:text-[#F1F5F9]">
                        {formatMoney(b.billed, b.currency)}
                      </div>
                    </div>
                    <div>
                      <div className="text-[#64748B] dark:text-[#A5B4C7]">
                        {t.paymentPaidLabel}
                      </div>
                      <div className="mt-0.5 font-mono font-bold text-emerald-700 dark:text-emerald-300">
                        {formatMoney(b.net_paid, b.currency)}
                      </div>
                    </div>
                    <div>
                      <div className="text-[#64748B] dark:text-[#A5B4C7]">
                        {t.paymentDebtLabel}
                      </div>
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

          {/* Record Payment Form */}
          {unpaidCurrencies.length > 0 && (
            <form
              onSubmit={handleRequestRecord}
              className="rounded-xl border border-[#DCE9EE] p-4 dark:border-[#253F5B] space-y-3"
            >
              {formError && (
                <AlertBanner
                  type="error"
                  message={formError}
                  onClose={() => setFormError(null)}
                />
              )}
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-12">
                <div className="sm:col-span-3">
                  <label className="mb-1 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                    {t.paymentAmountLabel} *
                  </label>
                  <input
                    type="text"
                    inputMode="decimal"
                    value={amount}
                    onChange={(e) => setAmount(e.target.value)}
                    placeholder="100000"
                    required
                    className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2 font-mono text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                    {t.serviceCurrencyLabel}
                  </label>
                  <select
                    value={currency}
                    onChange={(e) => setCurrency(e.target.value)}
                    className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                  >
                    {unpaidCurrencies.map((b) => (
                      <option key={b.currency} value={b.currency}>
                        {b.currency}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                    {t.paymentMethodLabel}
                  </label>
                  <select
                    value={method}
                    onChange={(e) => setMethod(e.target.value as PaymentMethod)}
                    className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                  >
                    <option value="CASH">{t.paymentMethodCash}</option>
                    <option value="CARD">{t.paymentMethodCard}</option>
                    <option value="TRANSFER">{t.paymentMethodTransfer}</option>
                  </select>
                </div>
                <div className="sm:col-span-3">
                  <label className="mb-1 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                    {t.paymentReferenceLabel}
                  </label>
                  <input
                    type="text"
                    value={referenceNumber}
                    onChange={(e) => setReferenceNumber(e.target.value)}
                    placeholder={t.paymentReferencePlaceholder}
                    maxLength={100}
                    className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2 text-sm text-[#14283F] placeholder-[#64748B] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                  />
                </div>
                <div className="flex items-end sm:col-span-2">
                  <AppButton
                    type="submit"
                    variant="primary"
                    size="sm"
                    icon={<Plus className="h-4 w-4" />}
                    className="w-full"
                  >
                    {t.paymentRecordButton}
                  </AppButton>
                </div>
              </div>
            </form>
          )}

          {/* Payment History */}
          <div className="space-y-2">
            <h3 className="text-xs font-bold uppercase tracking-wider text-[#64748B] dark:text-[#A5B4C7]">
              {t.paymentHistoryTitle}
            </h3>

            {!summary || summary.payments.length === 0 ? (
              <p className="py-3 text-center text-sm text-[#64748B] dark:text-[#A5B4C7]">
                {t.paymentNoPaymentsYet}
              </p>
            ) : (
              <div className="space-y-2.5">
                {summary.payments.map((p) => {
                  const badge = getPaymentStatusBadge(p.status);
                  const canVoidOrCorrect = isAdmin && p.status === 'ACTIVE';
                  const canRefund =
                    isAdmin &&
                    (p.status === 'ACTIVE' || p.status === 'PARTIALLY_REFUNDED') &&
                    Number(p.refundable_amount) > 0;

                  return (
                    <div
                      key={p.id}
                      className="rounded-xl border border-[#DCE9EE] p-3.5 dark:border-[#253F5B] space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-sm font-bold text-[#14283F] dark:text-[#F1F5F9]">
                            #{p.id} · {formatMoney(p.amount, p.currency)}
                          </span>
                          <span className="inline-flex items-center gap-1 rounded-md bg-[#EDF6F8] px-2 py-0.5 text-[11px] font-semibold text-[#0F766E] dark:bg-[#102E35] dark:text-[#2DD4BF]">
                            <CreditCard className="h-3 w-3" />
                            {getMethodLabel(p.payment_method)}
                          </span>
                          <span
                            className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-semibold ${badge.cls}`}
                          >
                            {badge.label}
                          </span>
                        </div>

                        {isAdmin && (canVoidOrCorrect || canRefund) && (
                          <div className="flex flex-wrap items-center gap-1.5">
                            {canRefund && (
                              <AppButton
                                variant="secondary"
                                size="xs"
                                onClick={() => openAdjustModal('REFUND', p)}
                                icon={<RotateCcw className="h-3 w-3" />}
                              >
                                {t.paymentRefundButton}
                              </AppButton>
                            )}
                            {canVoidOrCorrect && (
                              <>
                                <AppButton
                                  variant="secondary"
                                  size="xs"
                                  onClick={() => openAdjustModal('CORRECT', p)}
                                  icon={<RefreshCw className="h-3 w-3" />}
                                >
                                  {t.paymentCorrectButton}
                                </AppButton>
                                <AppButton
                                  variant="ghost"
                                  size="xs"
                                  onClick={() => openAdjustModal('VOID', p)}
                                  icon={<Ban className="h-3 w-3 text-rose-600" />}
                                >
                                  {t.paymentVoidButton}
                                </AppButton>
                              </>
                            )}
                          </div>
                        )}
                      </div>

                      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[#64748B] dark:text-[#A5B4C7]">
                        <span>
                          {t.paymentReceivedByLabel}:{' '}
                          <strong className="text-[#14283F] dark:text-[#E2E8F0]">
                            {p.received_by_name || `#${p.received_by_user_id}`}
                          </strong>
                        </span>
                        <span>{new Date(p.received_at).toLocaleString()}</span>
                        {p.reference_number && (
                          <span className="font-mono">Ref: {p.reference_number}</span>
                        )}
                      </div>

                      {p.events.length > 0 && (
                        <div className="space-y-1 border-t border-[#DCE9EE] pt-2 dark:border-[#253F5B]">
                          {p.events.map((ev) => (
                            <div
                              key={ev.id}
                              className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-rose-700/90 dark:text-rose-300/90"
                            >
                              <span className="font-bold uppercase">{ev.event_type}</span>
                              <span className="font-mono">
                                ({formatMoney(ev.amount, ev.currency)})
                              </span>
                              <span>— {ev.reason}</span>
                              <span className="text-[#64748B] dark:text-[#A5B4C7]">
                                · {ev.acted_by_name || `#${ev.acted_by_user_id}`} (
                                {new Date(ev.created_at).toLocaleString()})
                              </span>
                              {ev.replacement_payment_id && (
                                <span className="font-mono font-semibold text-sky-700 dark:text-sky-300">
                                  → {t.paymentReplacementLinkLabel} #{ev.replacement_payment_id}
                                </span>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </>
      )}

      {/* Record Payment Confirmation */}
      <ConfirmModal
        isOpen={showRecordConfirm}
        title={t.paymentRecordConfirmTitle}
        message={`${formatMoney(amount || '0', currency)} (${getMethodLabel(method)}) — ${t.paymentRecordConfirmMessage}`}
        confirmLabel={t.paymentRecordButton}
        cancelLabel={t.cancel}
        isLoading={isRecording}
        onConfirm={handleConfirmRecord}
        onCancel={() => setShowRecordConfirm(false)}
      />

      {/* Admin Void / Refund / Correct Modal */}
      {adjustMode && adjustTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl border border-[#DCE9EE] bg-white p-6 shadow-xl dark:border-[#253F5B] dark:bg-[#12243A]">
            <h3 className="text-lg font-bold text-[#14283F] dark:text-[#F1F5F9]">
              {adjustMode === 'VOID'
                ? t.paymentVoidTitle
                : adjustMode === 'REFUND'
                  ? t.paymentRefundTitle
                  : t.paymentCorrectTitle}
            </h3>
            <p className="mt-1 text-xs text-[#64748B] dark:text-[#A5B4C7]">
              #{adjustTarget.id} · {formatMoney(adjustTarget.amount, adjustTarget.currency)}
            </p>

            {adjustError && (
              <div className="mt-3">
                <AlertBanner
                  type="error"
                  message={adjustError}
                  onClose={() => setAdjustError(null)}
                />
              </div>
            )}

            <form onSubmit={handleSubmitAdjust} className="mt-4 space-y-4">
              {(adjustMode === 'REFUND' || adjustMode === 'CORRECT') && (
                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                    {t.paymentAmountLabel} ({adjustTarget.currency}) *
                  </label>
                  <input
                    type="text"
                    inputMode="decimal"
                    value={adjustAmount}
                    onChange={(e) => setAdjustAmount(e.target.value)}
                    required
                    className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 font-mono text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                  />
                </div>
              )}

              {adjustMode === 'CORRECT' && (
                <>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                      {t.paymentMethodLabel} *
                    </label>
                    <select
                      value={adjustMethod}
                      onChange={(e) => setAdjustMethod(e.target.value as PaymentMethod)}
                      className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                    >
                      <option value="CASH">{t.paymentMethodCash}</option>
                      <option value="CARD">{t.paymentMethodCard}</option>
                      <option value="TRANSFER">{t.paymentMethodTransfer}</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                      {t.paymentReferenceLabel}
                    </label>
                    <input
                      type="text"
                      value={adjustReference}
                      onChange={(e) => setAdjustReference(e.target.value)}
                      maxLength={100}
                      className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                    />
                  </div>
                </>
              )}

              <div>
                <label className="mb-1.5 block text-xs font-semibold text-[#14283F] dark:text-[#E2E8F0]">
                  {t.paymentReasonLabel} *
                </label>
                <textarea
                  value={adjustReason}
                  onChange={(e) => setAdjustReason(e.target.value)}
                  rows={3}
                  maxLength={1000}
                  required
                  className="w-full rounded-xl border border-[#DCE9EE] bg-[#F5FAFB] px-3 py-2.5 text-sm text-[#14283F] focus:border-[#0D9488] focus:bg-white focus:outline-hidden dark:border-[#253F5B] dark:bg-[#0B1728] dark:text-[#F1F5F9]"
                />
              </div>

              <div className="flex justify-end gap-2">
                <AppButton
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setAdjustMode(null);
                    setAdjustTarget(null);
                  }}
                  disabled={isAdjusting}
                >
                  {t.cancel}
                </AppButton>
                <AppButton
                  type="submit"
                  variant={adjustMode === 'VOID' ? 'danger' : 'primary'}
                  size="sm"
                  loading={isAdjusting}
                >
                  {t.confirm}
                </AppButton>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
