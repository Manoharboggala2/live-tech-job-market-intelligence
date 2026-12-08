import type { FreshnessMetadata } from '../types/analytics';

export type FreshnessKind = 'fresh' | 'partial' | 'stale' | 'unavailable';

export interface SourceFreshnessDetail {
  sourceName: string;
  localTimestamp: string;
  relativeTime: string;
  recordsExtracted: number;
}

export interface DerivedFreshnessState {
  kind: FreshnessKind;
  isPartial: boolean;
  primaryLabel: string;
  secondaryLabel: string;
  exactLocalTime: string | null;
  relativeTime: string | null;
  rawUtcIso: string | null;
  tooltip: string;
  sources: SourceFreshnessDetail[];
}

export interface FreshnessFormatOptions {
  now?: Date;
  staleThresholdHours?: number;
  timeZone?: string;
  locale?: string;
}

const DEFAULT_STALE_THRESHOLD_HOURS = 8;
const ISO_UTC_PATTERN =
  /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?(Z|[+-]\d{2}:\d{2}|[+-]\d{4})?$/i;

/** Parse an ISO-8601 backend timestamp strictly, assuming UTC if no offset is present. */
export function parseUtcTimestamp(raw: string | null | undefined): Date | null {
  if (typeof raw !== 'string') {
    return null;
  }
  const trimmed = raw.trim();
  if (!trimmed) {
    return null;
  }
  const match = ISO_UTC_PATTERN.exec(trimmed);
  if (!match) {
    return null;
  }

  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const hour = Number(match[4]);
  const minute = Number(match[5]);
  const second = match[6] !== undefined ? Number(match[6]) : 0;
  const tz = match[7];

  if (
    month < 1 ||
    month > 12 ||
    day < 1 ||
    day > 31 ||
    hour > 23 ||
    minute > 59 ||
    second > 59
  ) {
    return null;
  }

  // Reject impossible calendar dates like 2026-02-30 that JS Date silently rolls forward.
  const calendarCheck = new Date(Date.UTC(year, month - 1, day));
  if (
    calendarCheck.getUTCFullYear() !== year ||
    calendarCheck.getUTCMonth() !== month - 1 ||
    calendarCheck.getUTCDate() !== day
  ) {
    return null;
  }

  const normalized = tz ? trimmed : `${trimmed}Z`;
  const parsed = new Date(normalized);
  return Number.isFinite(parsed.getTime()) ? parsed : null;
}

/** Format elapsed duration between a backend timestamp and reference clock as human text. */
export function formatRelativeTime(timestamp: Date, now: Date = new Date()): string {
  const diffMs = now.getTime() - timestamp.getTime();
  if (diffMs < 60_000) {
    return 'just now';
  }

  const diffMinutes = Math.floor(diffMs / 60_000);
  if (diffMinutes < 60) {
    return diffMinutes === 1 ? '1 minute ago' : `${diffMinutes} minutes ago`;
  }

  const diffHours = Math.floor(diffMinutes / 60);
  if (diffHours < 24) {
    return diffHours === 1 ? '1 hour ago' : `${diffHours} hours ago`;
  }

  const diffDays = Math.floor(diffHours / 24);
  return diffDays === 1 ? '1 day ago' : `${diffDays} days ago`;
}

/** Convert a parsed UTC Date into the user's local timezone string. */
export function formatLocalTimestamp(
  timestamp: Date,
  options?: Pick<FreshnessFormatOptions, 'timeZone' | 'locale'>
): string {
  const formatOpts: Intl.DateTimeFormatOptions = {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
    ...(options?.timeZone ? { timeZone: options.timeZone } : {}),
  };
  return new Intl.DateTimeFormat(options?.locale, formatOpts).format(timestamp);
}

/** Derive UI state cleanly from `/api/analytics/overview` freshness metadata. */
export function deriveFreshnessState(
  freshness: FreshnessMetadata | null | undefined,
  options?: FreshnessFormatOptions
): DerivedFreshnessState {
  const now = options?.now ?? new Date();
  const staleThresholdHours = options?.staleThresholdHours ?? DEFAULT_STALE_THRESHOLD_HOURS;
  const formatOpts = { timeZone: options?.timeZone, locale: options?.locale };
  const rawStatus = freshness?.latest_etl_status?.trim().toLowerCase() ?? null;

  if (rawStatus === 'failed') {
    return {
      kind: 'unavailable',
      isPartial: false,
      primaryLabel: 'Last update unavailable',
      secondaryLabel: 'Latest run failed; awaiting successful collection',
      exactLocalTime: null,
      relativeTime: null,
      rawUtcIso: null,
      tooltip: 'Latest scheduled collection failed and cannot be reported as fresh data.',
      sources: [],
    };
  }

  if (!freshness || !freshness.latest_etl_run_at) {
    return {
      kind: 'unavailable',
      isPartial: false,
      primaryLabel: 'Last update unavailable',
      secondaryLabel: 'No successful collection timestamp recorded',
      exactLocalTime: null,
      relativeTime: null,
      rawUtcIso: null,
      tooltip: 'No successful collection timestamp has been recorded yet.',
      sources: [],
    };
  }

  const parsed = parseUtcTimestamp(freshness.latest_etl_run_at);
  if (!parsed) {
    return {
      kind: 'unavailable',
      isPartial: false,
      primaryLabel: 'Last update unavailable',
      secondaryLabel: 'Collection timestamp unavailable',
      exactLocalTime: null,
      relativeTime: null,
      rawUtcIso: null,
      tooltip: 'Received an unrecognized collection timestamp format.',
      sources: [],
    };
  }

  const sourceDetails: SourceFreshnessDetail[] = (freshness.sources ?? [])
    .map((src) => {
      const srcDate = parseUtcTimestamp(src.last_success_at);
      if (!srcDate) return null;
      return {
        sourceName: src.source_name,
        localTimestamp: formatLocalTimestamp(srcDate, formatOpts),
        relativeTime: formatRelativeTime(srcDate, now),
        recordsExtracted: src.records_extracted,
      };
    })
    .filter((item): item is SourceFreshnessDetail => item !== null);

  const ageMs = now.getTime() - parsed.getTime();
  const isStale = ageMs > staleThresholdHours * 3_600_000;
  const isPartial = rawStatus === 'partial_success';
  const relativeTime = formatRelativeTime(parsed, now);
  const exactLocalTime = formatLocalTimestamp(parsed, formatOpts);

  let kind: FreshnessKind = 'fresh';
  let primaryLabel = `Updated ${relativeTime}`;
  let secondaryLabel = exactLocalTime;
  let statusSummary = `Last successful job collection: ${exactLocalTime}`;

  if (isStale) {
    kind = 'stale';
    primaryLabel = isPartial
      ? `Stale · Partial update ${relativeTime}`
      : `Stale · Updated ${relativeTime}`;
    secondaryLabel = `Last update ${exactLocalTime}`;
    statusSummary = `Data is older than ${staleThresholdHours}h. Last collection: ${exactLocalTime}`;
  } else if (isPartial) {
    kind = 'partial';
    primaryLabel = `Partial update · ${relativeTime}`;
    secondaryLabel = `${exactLocalTime} · Some sources incomplete`;
    statusSummary = `Partial collection succeeded (some sources skipped or failed): ${exactLocalTime}`;
  }

  const sourceSummary =
    sourceDetails.length > 0
      ? `\nSources: ${sourceDetails
          .map((s) => `${s.sourceName} (${s.localTimestamp})`)
          .join(', ')}`
      : '';

  return {
    kind,
    isPartial,
    primaryLabel,
    secondaryLabel,
    exactLocalTime,
    relativeTime,
    rawUtcIso: parsed.toISOString(),
    tooltip: `${statusSummary}${sourceSummary}`,
    sources: sourceDetails,
  };
}
