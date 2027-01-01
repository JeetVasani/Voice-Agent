export type Field = { id: string; label: string; type: string; options?: string[]; required?: boolean };
export type Form = {
  title: string;
  title_hi: string;
  title_gu: string;
  fields: Field[];
  private_fields: Field[];
  documents: { id: string; label: string }[];
};
export type View = {
  values: Record<string, string>;
  documents: Record<string, "have" | "missing">;
  confirmed: boolean;
  language: string;
  missing: string[];
};
export type Reply = View & { say: string };

async function request(path: string, method = "GET", body?: unknown): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("No connection. Check the internet and try again.");
  }
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw new Error(
      typeof data?.detail === "string" ? data.detail : "The helper is not responding. Is the backend running?",
    );
  }
  return res;
}

export const getForms = async (): Promise<Record<string, Form>> => (await request("/forms")).json();

export const startSession = async (form_id: string, language: string): Promise<Reply & { session_id: string }> =>
  (await request("/sessions", "POST", { form_id, language })).json();

export const sendTurn = async (id: string, text: string): Promise<Reply> =>
  (await request(`/sessions/${id}/turn`, "POST", { text })).json();

export const editField = async (id: string, field: string, value: string): Promise<View> =>
  (await request(`/sessions/${id}`, "PATCH", { field, value })).json();

export const getPdf = async (id: string, values: Record<string, string>): Promise<Blob> =>
  (await request(`/sessions/${id}/pdf`, "POST", { private: values })).blob();

export const endSession = (id: string) => request(`/sessions/${id}`, "DELETE").catch(() => undefined);
