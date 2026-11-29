import { useState, type FormEvent } from "react";
import { Check, Copy, Key, Plus, Trash } from "@phosphor-icons/react";

import { ApiError } from "../api/client";
import { useApiKeys, useCreateApiKey, useRevokeApiKey } from "../api/queries";
import type { ApiKey } from "../api/types";
import { PageHeader } from "../components/PageHeader";
import { ConfirmDialog, Modal } from "../components/ui/Modal";
import { EmptyState, ErrorState, InlineError, Skeleton, Spinner } from "../components/ui/State";
import { formatDate } from "../lib/format";

export function ApiKeysPage() {
  const keys = useApiKeys();
  const create = useCreateApiKey();
  const revoke = useRevokeApiKey();

  const [createOpen, setCreateOpen] = useState(false);
  const [name, setName] = useState("");
  const [createdKey, setCreatedKey] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [revokeTarget, setRevokeTarget] = useState<ApiKey | null>(null);

  function openCreate() {
    setName("");
    setCreatedKey(null);
    setCopied(false);
    create.reset();
    setCreateOpen(true);
  }

  function closeCreate() {
    setCreateOpen(false);
    setCreatedKey(null);
    setCopied(false);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    create.mutate(name.trim(), {
      onSuccess: (result) => {
        setCreatedKey(result.key);
        setCopied(false);
      },
    });
  }

  async function copyKey() {
    if (!createdKey) return;
    try {
      await navigator.clipboard.writeText(createdKey);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="container-page">
      <PageHeader
        title="Integration keys."
        description="Keys authenticate machine ingestion. The full secret is shown exactly once; only its prefix is stored for display."
        actions={
          <button type="button" className="btn-primary" onClick={openCreate}>
            <Plus size={16} />
            Create key
          </button>
        }
        meta={
          <p className="font-mono text-[11px] text-muted dark:text-ash">
            {keys.data ? `${keys.data.length} keys on this workspace` : "Reading keys"}
          </p>
        }
      />

      {keys.isPending ? (
        <div className="surface-card divide-y divide-line dark:divide-edge">
          {Array.from({ length: 4 }).map((_, index) => (
            <div key={index} className="flex items-center gap-6 p-5">
              <Skeleton className="h-8 w-8 rounded-full" />
              <Skeleton className="h-4 flex-1" />
              <Skeleton className="hidden h-4 w-28 sm:block" />
            </div>
          ))}
        </div>
      ) : keys.isError ? (
        <ErrorState
          message={
            keys.error instanceof Error ? keys.error.message : "API keys could not be loaded."
          }
          onRetry={() => void keys.refetch()}
        />
      ) : keys.data && keys.data.length === 0 ? (
        <EmptyState
          title="No keys yet."
          description="Create a key for the integrator that submits tickets, then copy it into their environment."
          action={
            <button type="button" className="btn-primary" onClick={openCreate}>
              Create the first key
            </button>
          }
        />
      ) : (
        <div className="surface-card overflow-hidden">
          <div className="hidden grid-cols-[minmax(0,1fr)_12rem_10rem_9rem_5rem] gap-4 border-b border-line px-5 py-3 dark:border-edge md:grid">
            <span className="table-head">Name</span>
            <span className="table-head">Prefix</span>
            <span className="table-head">Created</span>
            <span className="table-head">Last used</span>
            <span className="table-head text-right">Action</span>
          </div>
          <ul className="divide-y divide-line dark:divide-edge">
            {keys.data?.map((key) => (
              <li
                key={key.id}
                className="flex flex-col gap-4 px-5 py-4 md:grid md:grid-cols-[minmax(0,1fr)_12rem_10rem_9rem_5rem] md:items-center md:gap-4"
              >
                <div className="flex min-w-0 items-center gap-3">
                  <span className="grid size-8 shrink-0 place-items-center rounded-full border border-line dark:border-edge">
                    <Key size={14} aria-hidden="true" />
                  </span>
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">{key.name}</p>
                    <p className="mt-0.5 text-xs text-muted dark:text-ash">
                      {key.revoked_at ? "Revoked" : "Active"}
                    </p>
                  </div>
                </div>
                <p className="font-mono text-xs text-muted dark:text-ash">
                  td_live_{key.key_prefix}…
                </p>
                <p className="text-xs text-muted dark:text-ash">{formatDate(key.created_at)}</p>
                <p className="text-xs text-muted dark:text-ash">
                  {key.last_used_at ? formatDate(key.last_used_at) : "Never"}
                </p>
                <div className="md:text-right">
                  {key.revoked_at ? (
                    <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-muted dark:text-ash">
                      Revoked
                    </span>
                  ) : (
                    <button
                      type="button"
                      className="btn-quiet h-8 px-2 text-xs text-red-700 hover:bg-red-600/10 dark:text-red-400"
                      onClick={() => setRevokeTarget(key)}
                    >
                      <Trash size={14} aria-hidden="true" />
                      Revoke
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      <Modal
        open={createOpen}
        onClose={closeCreate}
        title={createdKey ? "Copy this key now." : "Create an integration key"}
        description={
          createdKey
            ? "This is the only time the full key is available. Store it in the integrator's environment before closing this dialog."
            : "Give the key a name that identifies the system that will use it."
        }
        footer={
          createdKey ? (
            <>
              <button type="button" className="btn-secondary" onClick={copyKey}>
                {copied ? <Check size={16} /> : <Copy size={16} />}
                {copied ? "Copied" : "Copy key"}
              </button>
              <button type="button" className="btn-primary" onClick={closeCreate}>
                Done
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                className="btn-secondary"
                onClick={closeCreate}
                disabled={create.isPending}
              >
                Cancel
              </button>
              <button
                type="submit"
                form="create-key-form"
                className="btn-primary"
                disabled={create.isPending || name.trim().length === 0}
              >
                {create.isPending ? <Spinner /> : null}
                {create.isPending ? "Creating" : "Create key"}
              </button>
            </>
          )
        }
      >
        {createdKey ? (
          <div className="space-y-4">
            <code className="block break-all rounded-sm border border-line bg-surface p-4 font-mono text-xs leading-6 dark:border-edge dark:bg-coal">
              {createdKey}
            </code>
            <p className="border-l-2 border-accent bg-accent/5 px-3 py-2 text-xs leading-5 text-muted dark:text-ash">
              If it is lost, revoke the key and create a new one. TriageDesk cannot recover it.
            </p>
          </div>
        ) : (
          <form id="create-key-form" onSubmit={submit} className="space-y-4">
            <div>
              <label htmlFor="key-name" className="mb-1.5 block text-sm font-medium">
                Key name
              </label>
              <input
                id="key-name"
                className="input"
                required
                maxLength={100}
                placeholder="Zendesk bridge"
                value={name}
                onChange={(event) => setName(event.target.value)}
                autoFocus
              />
            </div>
            {create.error ? (
              <InlineError
                message={
                  create.error instanceof ApiError
                    ? create.error.message
                    : "The key could not be created."
                }
              />
            ) : null}
          </form>
        )}
      </Modal>

      <ConfirmDialog
        open={revokeTarget !== null}
        onClose={() => setRevokeTarget(null)}
        onConfirm={() =>
          revoke.mutate(revokeTarget?.id ?? "", {
            onSuccess: () => setRevokeTarget(null),
          })
        }
        title={`Revoke “${revokeTarget?.name ?? ""}”?`}
        description="Requests using this key will fail immediately. This cannot be undone; create a new key if the integration needs access again."
        confirmLabel="Revoke key"
        busy={revoke.isPending}
        tone="danger"
      />
    </div>
  );
}
