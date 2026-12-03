import { useCallback, useEffect, useState } from "react";
import { useDropzone } from "react-dropzone";
import { Upload, FileText, File, FileType, Loader2, Pencil, Trash2, Check, X } from "lucide-react";
import { uploadFile, fetchSummaries, renameDoc, deleteDoc } from "@/lib/api";
import type { DocSummary } from "@/lib/types";
import { cn } from "@/lib/utils";

const FILE_ICONS: Record<string, React.ReactNode> = {
  md: <FileText size={16} className="text-[var(--color-accent)]" />,
  pdf: <File size={16} className="text-[var(--color-danger)]" />,
  txt: <FileType size={16} className="text-[var(--color-success)]" />,
};

function fileExt(filename: string) {
  return filename.split(".").pop()?.toLowerCase() ?? "";
}

export function LibraryPage() {
  const [summaries, setSummaries] = useState<DocSummary[]>([]);
  const [uploading, setUploading] = useState(false);
  const [uploadResult, setUploadResult] = useState<string | null>(null);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [loadingDocs, setLoadingDocs] = useState(true);

  const load = useCallback(async () => {
    setLoadingDocs(true);
    try {
      const data = await fetchSummaries();
      setSummaries(data);
    } catch {
      // Keep the current list if the library refresh fails.
    } finally {
      setLoadingDocs(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const onDrop = useCallback(async (accepted: File[]) => {
    if (!accepted.length) return;
    setUploading(true);
    setUploadResult(null);
    try {
      // Upload files sequentially so summaries don't race
      for (const file of accepted) {
        const res = await uploadFile(file);
        setSummaries((current) => [
          {
            doc_id: res.doc_id,
            filename: res.filename,
            summary: res.summary,
            created_at: new Date().toISOString(),
          },
          ...current.filter((doc) => doc.doc_id !== res.doc_id),
        ]);
        setUploadResult(`${res.filename} — ${res.chunks} chunks indexed`);
      }
    } catch (e: any) {
      setUploadResult(`Error: ${e.message}`);
    } finally {
      setUploading(false);
      // Reconcile the list without keeping the upload indicator active.
      void load();
    }
  }, [load]);

  const handleRename = async (doc_id: string) => {
    if (!renameValue.trim()) return;
    await renameDoc(doc_id, renameValue.trim());
    setRenamingId(null);
    await load();
  };

  const handleDelete = async (doc: DocSummary) => {
    if (!window.confirm(`Delete "${doc.filename}" and all of its indexed data?`)) return;
    setDeletingId(doc.doc_id);
    try {
      await deleteDoc(doc.doc_id);
      setSummaries((current) => current.filter((item) => item.doc_id !== doc.doc_id));
      setUploadResult(null);
    } catch (e: any) {
      setUploadResult(`Error: ${e.message}`);
    } finally {
      setDeletingId(null);
    }
  };

  const startRename = (doc: DocSummary) => {
    setRenamingId(doc.doc_id);
    setRenameValue(doc.filename);
  };

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: { "text/markdown": [".md"], "application/pdf": [".pdf"], "text/plain": [".txt"] },
    multiple: true,
    disabled: uploading,
  });

  return (
    <div className="h-full overflow-y-auto p-6 max-w-4xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-[var(--color-text)]">Library</h1>
          <p className="text-sm text-[var(--color-text-muted)] mt-0.5">
            Uploads are saved locally and become searchable after indexing. Summaries are generated in the background.
          </p>
        </div>
      </div>

      {/* Drop zone */}
      <div
        {...getRootProps()}
        className={cn(
          "border-2 border-dashed rounded-[var(--radius-lg)] p-10 text-center cursor-pointer transition-all",
          isDragActive
            ? "border-[var(--color-primary)] bg-[var(--color-primary)]/5"
            : "border-[var(--color-border)] hover:border-[var(--color-primary)]/50 hover:bg-[var(--color-surface-2)]"
        )}
      >
        <input {...getInputProps()} />
        <Upload
          size={28}
          className={cn(
            "mx-auto mb-3 transition-colors",
            isDragActive ? "text-[var(--color-primary)]" : "text-[var(--color-text-muted)]"
          )}
        />
        <p className="text-sm font-medium text-[var(--color-text)]">
          {isDragActive ? "Drop to upload" : "Drag & drop files here"}
        </p>
        <p className="text-xs text-[var(--color-text-muted)] mt-1">
          Supports .md, .pdf, .txt — summaries cached automatically
        </p>
        {uploading && (
          <div className="flex items-center justify-center gap-2 mt-3 text-xs text-[var(--color-primary)]">
            <Loader2 size={13} className="animate-spin" />
            Uploading and indexing…
          </div>
        )}
        {uploadResult && !uploading && (
          <p className={cn(
            "mt-3 text-xs",
            uploadResult.startsWith("Error:") ? "text-[var(--color-danger)]" : "text-[var(--color-success)]"
          )}>{uploadResult}</p>
        )}
      </div>

      {/* Indexed docs */}
      {summaries.length > 0 && (
        <div className="space-y-3">
          <p className="text-xs font-semibold text-[var(--color-text-muted)] uppercase tracking-wider">
            {summaries.length} document{summaries.length !== 1 ? "s" : ""} indexed
          </p>
          {summaries.map((doc) => (
            <div
              key={doc.doc_id}
              className="p-4 rounded-[var(--radius-lg)] border border-[var(--color-border)] bg-[var(--color-surface)] space-y-2"
            >
              <div className="flex items-center gap-2">
                {FILE_ICONS[fileExt(doc.filename)] ?? <FileText size={16} />}
                {renamingId === doc.doc_id ? (
                  <>
                    <input
                      autoFocus
                      value={renameValue}
                      onChange={(e) => setRenameValue(e.target.value)}
                      onKeyDown={(e) => { if (e.key === "Enter") handleRename(doc.doc_id); if (e.key === "Escape") setRenamingId(null); }}
                      className="flex-1 text-sm bg-[var(--color-surface-2)] border border-[var(--color-primary)] rounded px-2 py-0.5 text-[var(--color-text)] focus:outline-none"
                    />
                    <button onClick={() => handleRename(doc.doc_id)} className="text-[var(--color-success)] hover:opacity-80"><Check size={14} /></button>
                    <button onClick={() => setRenamingId(null)} className="text-[var(--color-danger)] hover:opacity-80"><X size={14} /></button>
                  </>
                ) : (
                  <>
                    <span className="text-sm font-medium text-[var(--color-text)]">{doc.filename}</span>
                    <button onClick={() => startRename(doc)} className="ml-1 text-[var(--color-text-muted)] hover:text-[var(--color-text)] transition-colors"><Pencil size={13} /></button>
                    <button
                      onClick={() => handleDelete(doc)}
                      disabled={deletingId === doc.doc_id}
                      title={`Delete ${doc.filename}`}
                      aria-label={`Delete ${doc.filename}`}
                      className="ml-1 text-[var(--color-danger)] hover:opacity-80 disabled:opacity-40 transition-colors"
                    >
                      {deletingId === doc.doc_id ? <Loader2 size={13} className="animate-spin" /> : <Trash2 size={13} />}
                    </button>
                  </>
                )}
                <span className="ml-auto text-xs text-[var(--color-text-muted)]">
                  {new Date(doc.created_at).toLocaleDateString()}
                </span>
              </div>
              {doc.summary && (
                <p className="text-xs text-[var(--color-text-muted)] leading-relaxed">
                  {doc.summary}
                </p>
              )}
            </div>
          ))}
        </div>
      )}

      {summaries.length === 0 && !uploading && !loadingDocs && (
        <p className="text-center text-sm text-[var(--color-text-muted)] py-8">
          No documents indexed yet. Upload your files to get started.
        </p>
      )}
    </div>
  );
}
