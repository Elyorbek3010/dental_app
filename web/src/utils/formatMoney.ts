const VALID_FDI_TEETH = new Set<string>([
  '11', '12', '13', '14', '15', '16', '17', '18',
  '21', '22', '23', '24', '25', '26', '27', '28',
  '31', '32', '33', '34', '35', '36', '37', '38',
  '41', '42', '43', '44', '45', '46', '47', '48',
  '51', '52', '53', '54', '55',
  '61', '62', '63', '64', '65',
  '71', '72', '73', '74', '75',
  '81', '82', '83', '84', '85',
]);

export function isValidFdiTooth(value: string): boolean {
  const trimmed = value.trim();
  if (!trimmed) return true;
  return VALID_FDI_TEETH.has(trimmed);
}

export function formatMoney(amount: string | number, currency = 'UZS'): string {
  const num = typeof amount === 'number' ? amount : Number(amount);
  if (!Number.isFinite(num)) {
    return `${amount} ${currency}`;
  }
  const hasFraction = Math.abs(num - Math.trunc(num)) > 0.0001;
  const formatted = new Intl.NumberFormat('ru-RU', {
    minimumFractionDigits: hasFraction ? 2 : 0,
    maximumFractionDigits: 2,
  }).format(num);
  return `${formatted} ${currency}`;
}
