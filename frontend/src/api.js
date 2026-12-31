/**
 * VulnFixer API client (JavaScript)
 */

const API_BASE = import.meta.env.VITE_API_URL || '';

async function request(path, options = {}) {
  const url = `${API_BASE}${path}`;
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!res.ok) {
    let detail = '';
    try {
      const err = await res.json();
      detail = err.detail || err.error || JSON.stringify(err);
    } catch {
      detail = res.statusText;
    }
    throw new Error(`API error ${res.status}: ${detail}`);
  }
  return res.json();
}

export const api = {
  // Repositories
  async getRepositories() {
    return request('/api/repositories');
  },
  async createRepository(url) {
    return request('/api/repositories', {
      method: 'POST',
      body: JSON.stringify({ url }),
    });
  },

  // Scans
  async getScans() {
    return request('/api/scans');
  },
  async getScan(scanId) {
    return request(`/api/scans/${scanId}`);
  },
  async createScan(repositoryId) {
    return request('/api/scans', {
      method: 'POST',
      body: JSON.stringify({ repository_id: repositoryId }),
    });
  },
  async getFindings(scanId, filters = {}) {
    const params = new URLSearchParams();
    if (filters.severity) params.set('severity', filters.severity);
    if (filters.status) params.set('status', filters.status);
    const qs = params.toString() ? `?${params.toString()}` : '';
    return request(`/api/scans/${scanId}/findings${qs}`);
  },
  async triggerRepair(scanId, findingIds) {
    return request(`/api/scans/${scanId}/repair`, {
      method: 'POST',
      body: JSON.stringify({ finding_ids: findingIds }),
    });
  },
  async getDiff(scanId) {
    return request(`/api/scans/${scanId}/diff`);
  },
  async getReport(scanId) {
    return request(`/api/scans/${scanId}/report`);
  },

  // Events (SSE)
  getEventsUrl(scanId) {
    return `${API_BASE}/api/scans/${scanId}/events`;
  },

  // Dashboard
  async getDashboard() {
    return request('/api/scans/dashboard');
  },

  // Approvals & Human-In-The-Loop
  async submitApproval(scanId, decision, notes, reviewerKey) {
    return request(`/api/scans/${scanId}/approval`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-API-Key': reviewerKey },
      body: JSON.stringify({ decision, notes: notes || null }),
    });
  },
  async getApproval(scanId) {
    return request(`/api/scans/${scanId}/approval`);
  },
  async getPullRequest(scanId) {
    try {
      return await request(`/api/scans/${scanId}/pull-request`, { method: 'POST' });
    } catch {
      return null;
    }
  },
};
