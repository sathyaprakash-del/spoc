export type MediaObject = {
  id: string;
  owner: string;
  revision: number;
  state: string;
  updated: number;
  body: Record<string, any>;
};
export type MediaEvent = { seq: number; at: number; body: Record<string, any> };
export type MediaCatalog = {
  workflow: any;
  blocks: any[];
  subjects: string[];
  currency: string;
};

export class MediaApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function mediaApi<T = any>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/media${path}`, {
      method,
      credentials: "same-origin",
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new MediaApiError(
      0,
      "The Media service is unavailable. Reconnect after the local service starts.",
    );
  }
  const value = await response.json();
  if (!response.ok)
    throw new MediaApiError(
      response.status,
      typeof value.detail === "string"
        ? value.detail
        : "The request could not be validated.",
    );
  return value as T;
}
