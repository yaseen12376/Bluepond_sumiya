import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Trash } from "lucide-react";
import { api } from "../api";
import { Button, ErrorBox, Field, Modal, Notice, toast } from "./ui";

type PurgeResult = { id: string; rows: Record<string, number>; originals_kept: number; files_removed: number };

/** Delete a claim permanently (the testing super admin, `claim.purge`): the claim number is typed again to confirm.
 * Rows and files go; the audit trail keeps the claim's history and this deletion, and the number is never reused. */
export function DeleteClaimModal({
  claimId,
  open,
  onClose,
  onDeleted,
}: {
  claimId: string;
  open: boolean;
  onClose: () => void;
  onDeleted?: () => void;
}) {
  const qc = useQueryClient();
  const [typed, setTyped] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    if (open) {
      setTyped("");
      setReason("");
      setError(null);
    }
  }, [open]);
  const ok = typed.trim().toUpperCase() === claimId.toUpperCase();
  const submit = async () => {
    if (!ok || busy) return;
    setBusy(true);
    setError(null);
    try {
      const r = await api.post<PurgeResult>(`/api/claims/${claimId}/purge`, { confirm: typed.trim(), reason: reason.trim() || null });
      const docs = r.rows.documents ?? 0;
      toast(`${r.id} deleted permanently${docs ? ` with ${docs} document${docs === 1 ? "" : "s"}` : ""}. The audit trail keeps a record.`);
      qc.removeQueries({ queryKey: ["claim", claimId] });
      void qc.invalidateQueries({ queryKey: ["claims"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      onDeleted?.();
      onClose();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal
      open={open}
      onClose={onClose}
      title={`Delete ${claimId} permanently?`}
      icon={<Trash className="size-5" />}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="danger" disabled={!ok} loading={busy} onClick={() => void submit()}>
            Delete permanently
          </Button>
        </>
      }
    >
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <Notice tone="danger">
          This cannot be undone. The claim, its documents and page images, AI results, findings, calculations and payments are deleted
          from this machine. The audit trail keeps the claim's history and a record of this deletion, and the number is not used again.
        </Notice>
        <Field
          label={
            <>
              Type <span className="font-mono">{claimId}</span> to confirm
            </>
          }
          required
        >
          <input
            className="input font-mono"
            value={typed}
            autoFocus
            autoComplete="off"
            spellCheck={false}
            placeholder={claimId}
            onChange={(e) => setTyped(e.target.value)}
          />
        </Field>
        <Field label="Reason" hint="Stored in the audit trail with your name and the time.">
          <textarea
            className="input min-h-[72px]"
            value={reason}
            placeholder="Why is this claim being deleted?"
            onChange={(e) => setReason(e.target.value)}
          />
        </Field>
        {error ? <ErrorBox error={error} /> : null}
      </form>
    </Modal>
  );
}
