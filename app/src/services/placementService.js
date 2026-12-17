/**
 * Public read API service functions built atop the centralized apiClient module.
 */
import { apiRequest } from './apiClient';

export async function fetchMeta() {
  return apiRequest('/api/meta');
}
