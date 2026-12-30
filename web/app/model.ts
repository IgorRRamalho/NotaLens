export type Policy = {
  limits: Record<string, number>;
  blocked: string[];
  days: number;
};
export type Info = {
  vendor: string;
  cnpj: string;
  issued: string | null;
  category: string;
  number: string;
  total: number | null;
  items: { name: string; amount: number }[];
  discount: number;
  fees: number;
};
export type Row = {
  id: number;
  version: string;
  state: "pending" | "approved" | "rejected";
  name: string;
  created: string;
  source: string;
  pages: number;
  data: Omit<Info, "items">;
  check: {
    issues: { label: string; block: boolean; code: string }[];
    limit: number;
    blocked: number[];
    eligible: number | null;
    excluded: number;
    computed: number;
    excess: number;
    duplicate: number | null;
  };
};
export type Detail = Row & {
  data: Info;
  lines: { page: number; text: string; top?: number; bottom?: number }[];
  fields: Record<string, number>;
  events: {
    at: string;
    source?: string;
    action: string;
    reason?: string;
    previous?: Partial<Info>;
  }[];
  original: Info;
  policy: Policy;
};
export type Inbox = { receipts: Row[]; policy: Policy; webhook: boolean };
export const money = (v: number | null) =>
  v == null
    ? "—"
    : (v / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
export const title = (s: string) =>
  s
    .toLocaleLowerCase("pt-BR")
    .replace(
      /(^|\s)(\p{L}+)/gu,
      (_, p, v) =>
        p +
        (p && /^(da|do|dos|de|e|das|ao|com)$/.test(v)
          ? v
          : v.charAt(0).toUpperCase() + v.slice(1)),
    );
export const date = (v: string | null) =>
  v ? v.split("-").reverse().join("/") : "—";
export const status = (row: Row) =>
  row.state === "pending"
    ? row.check.issues.length
      ? "alert"
      : "ready"
    : row.state;
export const states = {
  alert: "Revisar",
  ready: "Conforme",
  approved: "Aprovada",
  rejected: "Recusada",
};
export async function api(
  path: string,
  options: RequestInit = {},
  blob = false,
  key = sessionStorage.getItem("key"),
) {
  const res = await fetch("/api/v1/" + path, {
    ...options,
    headers: {
      Authorization: "Bearer " + key,
      ...(typeof options.body === "string"
        ? { "Content-Type": "application/json" }
        : {}),
    },
  });
  if (!res.ok) {
    const message = (await res.json().catch(() => ({}))).detail;
    throw new Error(
      typeof message === "string"
        ? message
        : "Confira os dados e tente novamente.",
    );
  }
  return blob ? res.blob() : res.json();
}
