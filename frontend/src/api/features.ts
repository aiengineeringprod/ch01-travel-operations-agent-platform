import { apiRequest } from './client';
import { useAsync } from './useAsync';

export interface FeatureFlag {
  name: string;
  env: string;
  enabled: boolean;
  default: boolean;
  summary: string;
  requires: string[];
  unverified_when_enabled: string;
}

export interface FeatureReport {
  app_env: string;
  flags: FeatureFlag[];
  enabled: string[];
}

/** True only when the report says the flag is ON. Before the report loads, every flag is treated as OFF. */
export function flagOn(report: FeatureReport | null | undefined, name: string): boolean {
  return report?.enabled.includes(name) ?? false;
}

export function useFeatures() {
  return useAsync(() => apiRequest<FeatureReport>('/v1/platform/features', { redirectOn401: false }), []);
}
