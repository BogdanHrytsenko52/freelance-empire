const fmt = new Intl.NumberFormat('uk-UA', { maximumFractionDigits: 2 })

export function formatMoney(value: string | number): string {
  const n = typeof value === 'string' ? Number(value) : value
  return Number.isFinite(n) ? `${fmt.format(n)} ₴` : '—'
}
