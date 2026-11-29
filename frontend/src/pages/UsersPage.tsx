import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { PencilSimple, Plus, UserMinus } from "@phosphor-icons/react";

import { ApiError } from "../api/client";
import { useCreateUser, useUpdateUser, useUsers } from "../api/queries";
import type { Role, User } from "../api/types";
import { useAuth } from "../auth/useAuth";
import { PageHeader } from "../components/PageHeader";
import { ConfirmDialog, Modal } from "../components/ui/Modal";
import { EmptyState, ErrorState, InlineError, Skeleton, Spinner } from "../components/ui/State";
import { cn } from "../lib/cn";
import { CATEGORIES, CATEGORY_LABELS, type Category } from "../lib/constants";
import { formatDate, initials } from "../lib/format";

type CreateDraft = {
  email: string;
  display_name: string;
  password: string;
  role: Role;
  skills: Category[];
};

type EditDraft = {
  display_name: string;
  role: Role;
  skills: Category[];
  is_active: boolean;
  password: string;
};

const EMPTY_CREATE: CreateDraft = {
  email: "",
  display_name: "",
  password: "",
  role: "agent",
  skills: [],
};

export function UsersPage() {
  const { user: currentUser } = useAuth();
  const users = useUsers();
  const create = useCreateUser();
  const update = useUpdateUser();

  const [createOpen, setCreateOpen] = useState(false);
  const [draft, setDraft] = useState<CreateDraft>(EMPTY_CREATE);
  const [editTarget, setEditTarget] = useState<User | null>(null);
  const [editDraft, setEditDraft] = useState<EditDraft>({
    display_name: "",
    role: "agent",
    skills: [],
    is_active: true,
    password: "",
  });
  const [deactivateTarget, setDeactivateTarget] = useState<User | null>(null);

  useEffect(() => {
    if (!editTarget) return;
    setEditDraft({
      display_name: editTarget.display_name,
      role: editTarget.role,
      skills: editTarget.skills.filter((skill): skill is Category =>
        (CATEGORIES as readonly string[]).includes(skill),
      ),
      is_active: editTarget.is_active,
      password: "",
    });
  }, [editTarget]);

  function openCreate() {
    create.reset();
    setDraft(EMPTY_CREATE);
    setCreateOpen(true);
  }

  function submitCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    create.mutate(
      {
        email: draft.email.trim(),
        display_name: draft.display_name.trim(),
        password: draft.password,
        role: draft.role,
        skills: draft.skills,
      },
      { onSuccess: () => setCreateOpen(false) },
    );
  }

  function submitEdit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editTarget) return;
    const payload: {
      display_name: string;
      role: Role;
      skills: Category[];
      is_active: boolean;
      password?: string;
    } = {
      display_name: editDraft.display_name.trim(),
      role: editDraft.role,
      skills: editDraft.skills,
      is_active: editDraft.is_active,
    };
    if (editDraft.password) payload.password = editDraft.password;
    update.mutate(
      { id: editTarget.id, payload },
      { onSuccess: () => setEditTarget(null) },
    );
  }

  const rows = users.data ?? [];

  return (
    <div className="container-page">
      <PageHeader
        title="The desk roster."
        description="Agents are matched by skill and current workload. Admins also manage keys, users and failed jobs."
        actions={
          <button type="button" className="btn-primary" onClick={openCreate}>
            <Plus size={16} />
            Add person
          </button>
        }
        meta={
          <p className="font-mono text-[11px] text-muted dark:text-ash">
            {users.data ? `${rows.filter((row) => row.is_active).length} active people` : "Reading the roster"}
          </p>
        }
      />

      {users.isPending ? (
        <div className="surface-card divide-y divide-line dark:divide-edge">
          {Array.from({ length: 4 }).map((_, index) => (
            <div key={index} className="flex items-center gap-4 p-5">
              <Skeleton className="size-9 rounded-full" />
              <Skeleton className="h-4 flex-1" />
              <Skeleton className="hidden h-4 w-32 sm:block" />
            </div>
          ))}
        </div>
      ) : users.isError ? (
        <ErrorState
          message={users.error instanceof Error ? users.error.message : "The roster could not load."}
          onRetry={() => void users.refetch()}
        />
      ) : rows.length === 0 ? (
        <EmptyState
          title="No one on the desk yet."
          description="Add the first agent so triage has somewhere to route tickets."
          action={
            <button type="button" className="btn-primary" onClick={openCreate}>
              Add the first person
            </button>
          }
        />
      ) : (
        <div className="surface-card overflow-hidden">
          <div className="hidden grid-cols-[minmax(0,1.2fr)_6rem_minmax(0,1fr)_6rem_8rem_9rem] gap-4 border-b border-line px-5 py-3 dark:border-edge md:grid">
            <span className="table-head">Person</span>
            <span className="table-head">Role</span>
            <span className="table-head">Skills</span>
            <span className="table-head">Status</span>
            <span className="table-head">Joined</span>
            <span className="table-head text-right">Actions</span>
          </div>
          <ul className="divide-y divide-line dark:divide-edge">
            {rows.map((person) => {
              const self = person.id === currentUser?.id;
              return (
                <li
                  key={person.id}
                  className="flex flex-col gap-4 px-5 py-4 md:grid md:grid-cols-[minmax(0,1.2fr)_6rem_minmax(0,1fr)_6rem_8rem_9rem] md:items-center md:gap-4"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <span className="grid size-9 shrink-0 place-items-center rounded-full border border-line font-mono text-[10px] dark:border-edge">
                      {initials(person.display_name)}
                    </span>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">
                        {person.display_name}
                        {self ? (
                          <span className="ml-2 font-mono text-[10px] uppercase tracking-[0.1em] text-muted dark:text-ash">
                            you
                          </span>
                        ) : null}
                      </p>
                      <p className="truncate text-xs text-muted dark:text-ash">{person.email}</p>
                    </div>
                  </div>
                  <span className="chip w-fit border-line text-muted dark:border-edge dark:text-ash">
                    {person.role}
                  </span>
                  <div className="flex flex-wrap gap-1">
                    {person.skills.length > 0 ? (
                      person.skills.map((skill) => (
                        <span
                          key={skill}
                          className="rounded-sm border border-line px-1.5 py-0.5 font-mono text-[10px] text-muted dark:border-edge dark:text-ash"
                        >
                          {CATEGORY_LABELS[skill as Category] ?? skill}
                        </span>
                      ))
                    ) : (
                      <span className="text-xs text-muted dark:text-ash">Any category</span>
                    )}
                  </div>
                  <span
                    className={cn(
                      "font-mono text-[10px] uppercase tracking-[0.1em]",
                      person.is_active
                        ? "text-emerald-700 dark:text-emerald-400"
                        : "text-muted dark:text-ash",
                    )}
                  >
                    {person.is_active ? "Active" : "Inactive"}
                  </span>
                  <span className="text-xs text-muted dark:text-ash">
                    {formatDate(person.created_at)}
                  </span>
                  <div className="flex items-center gap-1 md:justify-end">
                    <button
                      type="button"
                      className="btn-quiet h-8 px-2 text-xs"
                      onClick={() => {
                        update.reset();
                        setEditTarget(person);
                      }}
                    >
                      <PencilSimple size={14} aria-hidden="true" />
                      Edit
                    </button>
                    {person.is_active && !self ? (
                      <button
                        type="button"
                        className="btn-quiet h-8 px-2 text-xs text-red-700 hover:bg-red-600/10 dark:text-red-400"
                        onClick={() => {
                          update.reset();
                          setDeactivateTarget(person);
                        }}
                      >
                        <UserMinus size={14} aria-hidden="true" />
                        Deactivate
                      </button>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      )}

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Add someone to the desk"
        description="They can sign in immediately with this password. Passwords must be at least twelve characters."
        footer={
          <>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setCreateOpen(false)}
              disabled={create.isPending}
            >
              Cancel
            </button>
            <button
              type="submit"
              form="create-user-form"
              className="btn-primary"
              disabled={create.isPending}
            >
              {create.isPending ? <Spinner /> : null}
              {create.isPending ? "Adding" : "Add person"}
            </button>
          </>
        }
      >
        <form id="create-user-form" className="space-y-4" onSubmit={submitCreate}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Display name" htmlFor="new-name">
              <input
                id="new-name"
                className="input"
                required
                maxLength={100}
                value={draft.display_name}
                onChange={(event) => setDraft({ ...draft, display_name: event.target.value })}
              />
            </Field>
            <Field label="Role" htmlFor="new-role">
              <select
                id="new-role"
                className="select"
                value={draft.role}
                onChange={(event) => setDraft({ ...draft, role: event.target.value as Role })}
              >
                <option value="agent">Agent</option>
                <option value="admin">Admin</option>
              </select>
            </Field>
          </div>
          <Field label="Email address" htmlFor="new-email">
            <input
              id="new-email"
              type="email"
              className="input"
              required
              autoComplete="off"
              value={draft.email}
              onChange={(event) => setDraft({ ...draft, email: event.target.value })}
            />
          </Field>
          <Field label="Temporary password" htmlFor="new-password">
            <input
              id="new-password"
              type="password"
              className="input"
              required
              minLength={12}
              maxLength={128}
              autoComplete="new-password"
              value={draft.password}
              onChange={(event) => setDraft({ ...draft, password: event.target.value })}
            />
          </Field>
          <SkillsPicker
            selected={draft.skills}
            onChange={(skills) => setDraft({ ...draft, skills })}
          />
          {create.error ? (
            <InlineError
              message={
                create.error instanceof ApiError
                  ? create.error.message
                  : "The person could not be added."
              }
            />
          ) : null}
        </form>
      </Modal>

      <Modal
        open={editTarget !== null}
        onClose={() => setEditTarget(null)}
        title={`Edit ${editTarget?.display_name ?? "person"}`}
        description="Skills guide assignment. Deactivating keeps their history but removes them from routing and sign-in."
        footer={
          <>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setEditTarget(null)}
              disabled={update.isPending}
            >
              Cancel
            </button>
            <button
              type="submit"
              form="edit-user-form"
              className="btn-primary"
              disabled={update.isPending}
            >
              {update.isPending ? <Spinner /> : null}
              {update.isPending ? "Saving" : "Save changes"}
            </button>
          </>
        }
      >
        <form id="edit-user-form" className="space-y-4" onSubmit={submitEdit}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Display name" htmlFor="edit-name">
              <input
                id="edit-name"
                className="input"
                required
                maxLength={100}
                value={editDraft.display_name}
                onChange={(event) =>
                  setEditDraft({ ...editDraft, display_name: event.target.value })
                }
              />
            </Field>
            <Field label="Role" htmlFor="edit-role">
              <select
                id="edit-role"
                className="select"
                value={editDraft.role}
                onChange={(event) =>
                  setEditDraft({ ...editDraft, role: event.target.value as Role })
                }
              >
                <option value="agent">Agent</option>
                <option value="admin">Admin</option>
              </select>
            </Field>
          </div>

          <Field label="New password (optional)" htmlFor="edit-password">
            <input
              id="edit-password"
              type="password"
              className="input"
              minLength={12}
              maxLength={128}
              autoComplete="new-password"
              placeholder="Leave blank to keep the current password"
              value={editDraft.password}
              onChange={(event) => setEditDraft({ ...editDraft, password: event.target.value })}
            />
          </Field>

          <SkillsPicker
            selected={editDraft.skills}
            onChange={(skills) => setEditDraft({ ...editDraft, skills })}
          />

          <label className="flex items-start gap-3 border-t border-line pt-4 text-sm dark:border-edge">
            <input
              type="checkbox"
              className="mt-0.5 size-4 accent-accent"
              checked={editDraft.is_active}
              disabled={editTarget?.id === currentUser?.id}
              onChange={(event) =>
                setEditDraft({ ...editDraft, is_active: event.target.checked })
              }
            />
            <span>
              Active
              <span className="mt-0.5 block text-xs font-normal text-muted dark:text-ash">
                {editTarget?.id === currentUser?.id
                  ? "You cannot deactivate your own account."
                  : "Inactive people cannot sign in or receive new assignments."}
              </span>
            </span>
          </label>

          {update.error ? (
            <InlineError
              message={
                update.error instanceof ApiError
                  ? update.error.message
                  : "The changes could not be saved."
              }
            />
          ) : null}
        </form>
      </Modal>

      <ConfirmDialog
        open={deactivateTarget !== null}
        onClose={() => setDeactivateTarget(null)}
        onConfirm={() =>
          update.mutate(
            {
              id: deactivateTarget?.id ?? "",
              payload: { is_active: false },
            },
            { onSuccess: () => setDeactivateTarget(null) },
          )
        }
        title={`Deactivate ${deactivateTarget?.display_name ?? "this person"}?`}
        description="They lose sign-in and will not receive new tickets. Existing assignments and history stay intact."
        confirmLabel="Deactivate"
        busy={update.isPending}
        tone="danger"
      />
    </div>
  );
}

function Field({
  label,
  htmlFor,
  children,
}: {
  label: string;
  htmlFor: string;
  children: ReactNode;
}) {
  return (
    <div>
      <label htmlFor={htmlFor} className="mb-1.5 block text-sm font-medium">
        {label}
      </label>
      {children}
    </div>
  );
}

function SkillsPicker({
  selected,
  onChange,
}: {
  selected: Category[];
  onChange: (skills: Category[]) => void;
}) {
  function toggle(skill: Category) {
    onChange(
      selected.includes(skill)
        ? selected.filter((item) => item !== skill)
        : [...selected, skill],
    );
  }

  return (
    <fieldset>
      <legend className="mb-2 text-sm font-medium">Skills</legend>
      <div className="flex flex-wrap gap-2">
        {CATEGORIES.map((category) => {
          const checked = selected.includes(category);
          return (
            <label
              key={category}
              className={cn(
                "cursor-pointer rounded-sm border px-2.5 py-1.5 font-mono text-[11px] transition-colors focus-within:ring-2 focus-within:ring-accent focus-within:ring-offset-2 focus-within:ring-offset-paper dark:focus-within:ring-offset-graphite",
                checked
                  ? "border-ink bg-ink text-paper dark:border-bone dark:bg-bone dark:text-ink"
                  : "border-line text-muted hover:border-ink hover:text-ink dark:border-edge dark:text-ash dark:hover:border-bone dark:hover:text-bone",
              )}
            >
              <input
                type="checkbox"
                className="sr-only"
                checked={checked}
                onChange={() => toggle(category)}
              />
              {CATEGORY_LABELS[category]}
            </label>
          );
        })}
      </div>
      <p className="mt-2 text-xs text-muted dark:text-ash">
        No skills means this person can receive any category through the fallback.
      </p>
    </fieldset>
  );
}
