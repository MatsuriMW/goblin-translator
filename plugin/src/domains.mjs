import catalog from "../../references/catalog.json" with { type: "json" };

export const PERSONAL_FILE = catalog.personal_file;
export const PERSONAL_SLUG = catalog.personal_slug;
export const MIN_DOMAIN_ROWS = catalog.min_domain_rows;
export const DOMAINS = catalog.domains;
export const DOMAIN_BY_FILE = new Map(DOMAINS.map((d) => [d.file, d]));
export const DOMAIN_BY_SLUG = new Map(DOMAINS.map((d) => [d.slug, d]));
export const VALID_DOMAIN_SLUGS = new Set(DOMAINS.map((d) => d.slug));
export const STEERING_VERBS = catalog.steering_verbs;
export const QUICK_MODES = catalog.quick_modes || [];
export const BANNED_BUZZWORDS = catalog.banned_buzzwords;
export const SOFT_FLUFF_PHRASES = catalog.soft_fluff_phrases;
