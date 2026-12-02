import { useCallback, useEffect, useState } from "react";
import { useDropzone } from "react-dropzone";
import { Upload, FileText, File, FileType, Loader2, RefreshCw } from "lucide-react";
import { uploadFile, fetchSummaries, ingestDemo } from "@/lib/api";
import type { DocSummary } from "@/lib/types";
import { Button } from "@/components/Button";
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
  const [loadingDemo, setLoadingDemo] = useState(false);
  const [uploadResult, setUploadResult] = useState<string | null>(null);

  const load = useCallback(async () => {
    const data = await fetchSummaries();
    setSummaries(data);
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
        setUploadResult(`${res.filename} — ${res.chunks} chunks indexed`);
      }
      await load();
    } catch (e: any) {
      setUploadResult(`Error: ${e.message}`);
    } finally {
      setUploading(false);
    }
  }, [load]);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: { "text/markdown": [".md"], "application/pdf": [".pdf"], "text/plain": [".txt"] },
    multiple: true,
    disabled: uploading,
  });

  const handleIngestDemo = async () => {
    setLoadingDemo(true);
    await ingestDemo();
    await load();
    setLoadingDemo(false);
  };

  return (
    <div className="p-6 max-w-4xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-[var(--color-text)]">Library</h1>
          <p className="text-sm text-[var(--color-text-muted)] mt-0.5">
            Upload docs to index. Summaries are generated once and cached.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={load}>
            <RefreshCw size={13} />
            Refresh
          </Button>
          <Button variant="ghost" size="sm" onClick={handleIngestDemo} disabled={loadingDemo}>
            {loadingDemo ? <Loader2 size={13} className="animate-spin" /> : null}
            Load demo corpus
          </Button>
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
            Indexing and summarising…
          </div>
        )}
        {uploadResult && !uploading && (
          <p className="mt-3 text-xs text-[var(--color-success)]">{uploadResult}</p>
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
                <span className="text-sm font-medium text-[var(--color-text)]">
                  {doc.filename}
                </span>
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

      {summaries.length === 0 && !uploading && (
        <p className="text-center text-sm text-[var(--color-text-muted)] py-8">
          No documents indexed yet. Upload files or load the demo corpus.
        </p>
      )}
    </div>
  );
}
