// Formun kaydedilmemiş hali. Ekranlar arasında gezinirken kaybolmaz.
import { get, post } from "./api.js";

const drafts = new Map();

const content = ({ form, prompts }) => JSON.stringify({ form, prompts });

export const isDirty = (draft) => Boolean(draft?.form) && content(draft) !== draft.saved;
export const hasUnsavedDraft = (key) =>
  key ? isDirty(drafts.get(key)) : [...drafts.values()].some(isDirty);

export async function loadDraft(key) {
  const known = drafts.get(key);
  return isDirty(known) ? known : remember(key, await get(`experiments/${key}/draft`));
}

export async function saveDraft(key, draft) {
  const { version, form, prompts } = draft;
  return remember(key, await post(`experiments/${key}/draft`, { version, form, prompts }));
}

export const checkDraft = (key, { form, prompts }) =>
  post(`experiments/${key}/draft/check`, { form, prompts });

export const forgetDraft = (key) => drafts.delete(key);

function remember(key, loaded) {
  const prompts = Object.fromEntries(loaded.tasks.map(({ id, prompt }) => [id, prompt]));
  const draft = { ...loaded, prompts };
  draft.saved = content(draft);
  drafts.set(key, draft);
  return draft;
}
