export const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8080';

const TOKEN_KEY = 'continuidad.session';

export function getSession(): string | null {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function setSession(token: string | null) {
  if (token) sessionStorage.setItem(TOKEN_KEY, token);
  else sessionStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export async function request<T = unknown>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getSession();
  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers ?? {}),
    },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new ApiError(body?.detail?.message ?? 'No se pudo completar la operación', response.status);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

async function downloadFile(path: string, fallbackName: string, errorMessage: string) {
  const token = getSession();
  const response = await fetch(`${API}${path}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) throw new ApiError(errorMessage, response.status);
  const disposition = response.headers.get('Content-Disposition') ?? '';
  const name = /filename="([^"]+)"/.exec(disposition)?.[1] ?? fallbackName;
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}

export function downloadReport(siteId: string, siteName: string) {
  return downloadFile(`/api/v1/sites/${siteId}/report.pdf`, `informe-${siteName.toLowerCase().replace(/\s+/g, '-')}.pdf`, 'No se pudo generar el informe');
}

export function downloadEvidence(siteId: string, siteName: string) {
  return downloadFile(`/api/v1/sites/${siteId}/evidence.pdf`, `incumplimiento-${siteName.toLowerCase().replace(/\s+/g, '-')}.pdf`, 'No se pudo generar el informe de incumplimiento');
}

export function downloadCsv(path: string, fallbackName: string) {
  return downloadFile(path, `${fallbackName}.csv`, 'No se pudo exportar el archivo');
}
