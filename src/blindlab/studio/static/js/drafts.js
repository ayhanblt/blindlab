// Formun kaydedilmemiş hali. Ekranlar arasında gezinirken kaybolmaz.
import { get, post } from "./api.js";

const drafts = new Map();

// `edits`: görev → Jev maddeleri ve gizli testler. Biçimi sunucuda task_drafts.py içinde yazar.
const content = ({ form, prompts, edits }) => JSON.stringify({ form, prompts, tasks: edits });

export const isDirty = (draft) => Boolean(draft?.form) && content(draft) !== draft.saved;
export const hasUnsavedDraft = (key) =>
  key ? isDirty(drafts.get(key)) : [...drafts.values()].some(isDirty);

export async function loadDraft(key) {
  const known = drafts.get(key);
  return isDirty(known) ? known : remember(key, await get(`experiments/${key}/draft`));
}

export async function saveDraft(key, draft) {
  const { version, form, prompts, edits } = draft;
  return remember(key, await post(`experiments/${key}/draft`, { version, form, prompts, tasks: edits }));
}

export const checkDraft = (key, { form, prompts, edits }) =>
  post(`experiments/${key}/draft/check`, { form, prompts, tasks: edits });

export const forgetDraft = (key) => drafts.delete(key);

// Görev hemen kurulur, formun kaydedilmemiş kısmı olduğu gibi kalır.
export async function addTask(key, draft, id, prompt) {
  const { version, task } = await post(`experiments/${key}/tasks`, { version: draft.version, id, prompt });
  const { form, prompts, tasks: edits } = JSON.parse(draft.saved);
  const saved = { form, prompts, edits };
  for (const target of [draft, saved]) enter(target, task);
  draft.saved = content(saved);
  draft.version = version;
  draft.tasks = [...draft.tasks, task].sort((one, two) => (one.id < two.id ? -1 : 1));
}

function remember(key, loaded) {
  const draft = { ...loaded, prompts: {}, edits: {} };
  for (const task of loaded.tasks) enter(draft, task);
  draft.saved = content(draft);
  drafts.set(key, draft);
  return draft;
}

function enter(target, { id, prompt, checklist, tests }) {
  target.prompts[id] = prompt;
  target.edits[id] = {
    checklist: checklist.map((item, origin) => ({ origin, ...item })),
    tests: { items: tests.items.map((item) => ({ ...item })), replace: false },
  };
}
