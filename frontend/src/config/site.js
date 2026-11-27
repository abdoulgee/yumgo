/**
 * Single source of truth for site-wide copy and trust figures.
 *
 * Everything here is driven by environment variables so the numbers can be
 * corrected in one place. These are public marketing claims about the
 * business — keep them accurate.
 */

const env = import.meta.env

const foundedYear = Number(env.VITE_FOUNDED_YEAR) || 2015
const yearsInBusiness = new Date().getFullYear() - foundedYear

export const site = {
  name: env.VITE_SITE_NAME || 'Yumgo',
  tagline: 'Secure Crypto Escrow Platform',
  supportEmail: env.VITE_SUPPORT_EMAIL || 'projectmeridian16@proton.me',

  foundedYear,
  yearsInBusiness,

  reviewCount: Number(env.VITE_REVIEW_COUNT) || 48217,
  reviewScore: Number(env.VITE_REVIEW_SCORE) || 4.8,
}

/** 48217 -> "48,217" */
export function formatNumber(value) {
  return new Intl.NumberFormat('en-US').format(value)
}

export const trust = {
  years: `${site.yearsInBusiness} years`,
  since: `Trusted since ${site.foundedYear}`,
  reviews: `${formatNumber(site.reviewCount)} reviews`,
  score: `${site.reviewScore} / 5`,
}
