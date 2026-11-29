import React, { useState, useRef } from "react";
import { Modal } from "../ui/Modal";
import { Button } from "../ui/Button";
import {
  Upload,
  FileText,
  AlertCircle,
  CheckCircle2,
  AlertTriangle,
  Download,
  X,
  FileSpreadsheet,
} from "lucide-react";
import { apiClient, ApiError } from "../../api/client";
import {
  Table,
  TableHeader,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
} from "../ui/Table";

const MAX_FILE_SIZE = 2 * 1024 * 1024; // 2 MB
const MAX_ROWS = 5000;

/**
 * Compact, accessible CSV Import Modal for bulk catalogue ingestion.
 * Follows Technical Archive design system:
 * - Clear file selection with client-side format & size sanity checks
 * - In-browser downloadable header template
 * - Distinct complete success, partial success, and failure outcome displays
 * - Scrollable row-level error ledger
 * - Automatic catalogue synchronization on success
 */
export function CsvImportModal({ isOpen, onClose, onSuccess }) {
  const fileInputRef = useRef(null);
  const [file, setFile] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [generalError, setGeneralError] = useState(null);
  const [result, setResult] = useState(null);

  const resetState = () => {
    setFile(null);
    setGeneralError(null);
    setResult(null);
    setIsSubmitting(false);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const handleClose = () => {
    if (isSubmitting) return;
    if (result && result.imported_count > 0) {
      onSuccess?.();
    }
    resetState();
    onClose();
  };

  const handleFileChange = (e) => {
    const selectedFile = e.target.files?.[0];
    setGeneralError(null);
    setResult(null);

    if (!selectedFile) {
      setFile(null);
      return;
    }

    // Client-side extension validation
    const filename = selectedFile.name.toLowerCase();
    if (!filename.endsWith(".csv")) {
      setGeneralError("Please select a valid CSV file (.csv).");
      setFile(null);
      return;
    }

    // Client-side size validation
    if (selectedFile.size > MAX_FILE_SIZE) {
      const sizeMb = (selectedFile.size / (1024 * 1024)).toFixed(2);
      setGeneralError(
        `File size (${sizeMb} MB) exceeds maximum permitted limit of 2.00 MB.`
      );
      setFile(null);
      return;
    }

    setFile(selectedFile);
  };

  const handleDownloadTemplate = () => {
    const templateContent =
      "title,category,identifying_code\nSony Alpha A7 IV,Audio/Visual,CAM-SAMPLE-01\nDell UltraSharp 27 Monitor,Computing,MON-SAMPLE-02\nSennheiser Wireless Mic Kit,Audio/Visual,MIC-SAMPLE-03\n";
    const blob = new Blob([templateContent], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.setAttribute("download", "tallyo_equipment_import_template.csv");
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!file || isSubmitting) return;

    setIsSubmitting(true);
    setGeneralError(null);
    setResult(null);

    const formData = new FormData();
    formData.append("file", file);

    try {
      const data = await apiClient.importItemsCsv(formData);
      setResult(data);
      if (data.imported_count > 0) {
        onSuccess?.();
      }
    } catch (err) {
      if (err instanceof ApiError && err.data) {
        setResult(err.data);
      } else {
        setGeneralError(err.message || "Failed to import CSV file.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const formatFileSize = (bytes) => {
    if (!bytes) return "0 B";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={handleClose}
      title="Import Equipment via CSV"
      description="Ingest catalogue equipment records in bulk using a structured CSV file."
      maxWidth="max-w-xl"
    >
      <div className="space-y-4 text-xs font-sans">
        {/* Error notification if file-level error */}
        {generalError && (
          <div
            className="p-3 rounded-md bg-red-50 border border-red-200 text-red-900 flex items-start gap-2"
            role="alert"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-red-600 mt-0.5" aria-hidden="true" />
            <div className="flex-1">
              <span className="font-semibold block">File Upload Error</span>
              <span className="text-red-700">{generalError}</span>
            </div>
          </div>
        )}

        {/* Results Screen */}
        {result ? (
          <div className="space-y-4">
            {/* Outcome Banner */}
            {result.imported_count > 0 && result.failed_count === 0 && (
              <div className="p-3.5 rounded-md bg-emerald-50 border border-emerald-200 text-emerald-900 flex items-center gap-2.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" aria-hidden="true" />
                <div>
                  <span className="font-semibold block text-emerald-950">
                    Import Succeeded
                  </span>
                  <span>
                    Successfully ingested all {result.imported_count} equipment {result.imported_count === 1 ? "asset" : "assets"} into the catalogue.
                  </span>
                </div>
              </div>
            )}

            {result.imported_count > 0 && result.failed_count > 0 && (
              <div className="p-3.5 rounded-md bg-amber-50 border border-amber-200 text-amber-900 flex items-center gap-2.5">
                <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0" aria-hidden="true" />
                <div>
                  <span className="font-semibold block text-amber-950">
                    Partial Import Completed
                  </span>
                  <span>
                    Successfully imported {result.imported_count} {result.imported_count === 1 ? "asset" : "assets"}. {result.failed_count} {result.failed_count === 1 ? "row" : "rows"} encountered validation errors and were skipped.
                  </span>
                </div>
              </div>
            )}

            {result.imported_count === 0 && result.failed_count > 0 && (
              <div className="p-3.5 rounded-md bg-red-50 border border-red-200 text-red-900 flex items-center gap-2.5">
                <AlertCircle className="h-4 w-4 text-red-600 shrink-0" aria-hidden="true" />
                <div>
                  <span className="font-semibold block text-red-950">
                    Import Rejected
                  </span>
                  <span>
                    0 assets were imported. All {result.failed_count} {result.failed_count === 1 ? "row" : "rows"} failed validation checks.
                  </span>
                </div>
              </div>
            )}

            {/* Metrics Pills */}
            <div className="grid grid-cols-3 gap-2 py-1">
              <div className="bg-slate-50 border border-slate-200 rounded p-2 text-center">
                <span className="text-[10px] uppercase font-semibold text-slate-500 block">
                  Processed
                </span>
                <span className="text-base font-bold text-slate-900 font-mono tabular-nums">
                  {result.total_rows || 0}
                </span>
              </div>
              <div className="bg-emerald-50 border border-emerald-200 rounded p-2 text-center">
                <span className="text-[10px] uppercase font-semibold text-emerald-700 block">
                  Imported
                </span>
                <span className="text-base font-bold text-emerald-800 font-mono tabular-nums">
                  {result.imported_count || 0}
                </span>
              </div>
              <div className="bg-red-50 border border-red-200 rounded p-2 text-center">
                <span className="text-[10px] uppercase font-semibold text-red-700 block">
                  Failed
                </span>
                <span className="text-base font-bold text-red-800 font-mono tabular-nums">
                  {result.failed_count || 0}
                </span>
              </div>
            </div>

            {/* Error Ledger Table */}
            {result.errors && result.errors.length > 0 && (
              <div className="space-y-1.5">
                <span className="font-semibold text-slate-800 block text-[11px]">
                  Row-Level Validation Failures ({result.errors.length})
                </span>
                <div className="max-h-52 overflow-y-auto border border-slate-200 rounded">
                  <Table bordered={false} className="text-xs">
                    <TableHeader>
                      <TableRow>
                        <TableHead className="w-16">Row</TableHead>
                        <TableHead className="w-28">Code</TableHead>
                        <TableHead>Failure Reason</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {result.errors.map((err, idx) => (
                        <TableRow key={idx}>
                          <TableCell isMono={true}>
                            #{err.row}
                          </TableCell>
                          <TableCell isMono={true}>
                            <span className="font-mono text-[11px] text-slate-800 bg-slate-100 px-1 py-0.5 rounded border border-slate-200">
                              {err.identifying_code || "—"}
                            </span>
                          </TableCell>
                          <TableCell className="text-red-700 text-xs">
                            {Array.isArray(err.errors)
                              ? err.errors.join("; ")
                              : String(err.errors || err.message || "Invalid row")}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </div>
            )}

            {/* Result Modal Footer */}
            <div className="flex items-center justify-between pt-3 border-t border-slate-100">
              <Button
                variant="secondary"
                size="sm"
                onClick={resetState}
              >
                Upload another file
              </Button>
              <Button
                variant="affirmative"
                size="sm"
                onClick={handleClose}
              >
                Done
              </Button>
            </div>
          </div>
        ) : (
          /* File Upload Form */
          <form onSubmit={handleSubmit} className="space-y-4">
            {/* Template & Specs Guidance */}
            <div className="bg-slate-50 border border-slate-200 rounded p-3 space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-800 flex items-center gap-1.5">
                  <FileSpreadsheet className="h-3.5 w-3.5 text-slate-600" aria-hidden="true" />
                  Required CSV Specifications
                </span>
                <button
                  type="button"
                  onClick={handleDownloadTemplate}
                  className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700 hover:text-emerald-900 underline"
                  title="Download standard CSV header template"
                >
                  <Download className="h-3 w-3" />
                  Download CSV Template
                </button>
              </div>
              <p className="text-[11px] text-slate-600 leading-relaxed">
                The file must contain the exact headers:{" "}
                <code className="font-mono text-slate-800 bg-slate-200/70 px-1 py-0.5 rounded">
                  title
                </code>
                ,{" "}
                <code className="font-mono text-slate-800 bg-slate-200/70 px-1 py-0.5 rounded">
                  category
                </code>
                ,{" "}
                <code className="font-mono text-slate-800 bg-slate-200/70 px-1 py-0.5 rounded">
                  identifying_code
                </code>
                . Limits: Maximum 2.00 MB file size, up to 5,000 data rows. UTF-8 encoded.
              </p>
            </div>

            {/* File Dropzone / Picker */}
            <div
              className={`border-2 border-dashed rounded-md p-6 text-center cursor-pointer transition-colors ${
                file
                  ? "border-emerald-300 bg-emerald-50/30"
                  : "border-slate-300 hover:border-slate-400 bg-slate-50/50"
              }`}
              onClick={() => fileInputRef.current?.click()}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv,text/csv"
                onChange={handleFileChange}
                className="hidden"
                disabled={isSubmitting}
              />
              <Upload className="h-7 w-7 text-slate-400 mx-auto mb-2" aria-hidden="true" />

              {file ? (
                <div className="space-y-1">
                  <span className="font-semibold text-slate-900 block text-xs">
                    {file.name}
                  </span>
                  <span className="text-[11px] text-slate-500 block">
                    {formatFileSize(file.size)}
                  </span>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      resetState();
                    }}
                    className="inline-flex items-center gap-1 text-[11px] text-red-600 hover:text-red-800 mt-1 font-medium"
                  >
                    <X className="h-3 w-3" />
                    Remove file
                  </button>
                </div>
              ) : (
                <div className="space-y-1">
                  <span className="font-semibold text-slate-800 block text-xs">
                    Click to browse or drop CSV file here
                  </span>
                  <span className="text-[11px] text-slate-400 block">
                    Supports comma-separated values (.csv) up to 2 MB
                  </span>
                </div>
              )}
            </div>

            {/* Form Actions */}
            <div className="flex items-center justify-end gap-2 pt-3 border-t border-slate-100">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={handleClose}
                disabled={isSubmitting}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                variant="affirmative"
                size="sm"
                icon={Upload}
                disabled={!file || isSubmitting}
                isLoading={isSubmitting}
              >
                {isSubmitting ? "Ingesting records..." : "Import CSV"}
              </Button>
            </div>
          </form>
        )}
      </div>
    </Modal>
  );
}
