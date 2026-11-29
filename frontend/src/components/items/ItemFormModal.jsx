import React, { useState, useEffect } from "react";
import { Modal } from "../ui/Modal";
import { Button } from "../ui/Button";
import { Input } from "../ui/Input";
import { AlertCircle, Tag, Hash, FileText } from "lucide-react";
import { ApiError } from "../../api/client";

const COMMON_CATEGORIES = [
  "Audio/Visual",
  "Computing",
  "Lab Equipment",
  "Optics",
  "Lighting",
  "Accessories",
  "Networking",
  "Field Gear",
];

/**
 * Reusable modal form for creating or editing equipment records.
 * Supports:
 * - Field-level validation (title max 255, category max 100, code max 50)
 * - Conflict detection (409 duplicate code)
 * - Preservation of user inputs on failure
 * - Technical Archive typography and monospaced code field
 */
export function ItemFormModal({
  isOpen,
  onClose,
  onSubmit,
  initialData = null,
  mode = "create", // "create" | "edit"
}) {
  const isEdit = mode === "edit";

  const [formData, setFormData] = useState({
    title: "",
    code: "",
    category: "",
  });

  const [fieldErrors, setFieldErrors] = useState({});
  const [generalError, setGeneralError] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Initialize form data whenever modal opens or initialData changes
  useEffect(() => {
    if (isOpen) {
      if (initialData) {
        setFormData({
          title: initialData.title || "",
          code: initialData.code || "",
          category: initialData.category || "",
        });
      } else {
        setFormData({
          title: "",
          code: "",
          category: "",
        });
      }
      setFieldErrors({});
      setGeneralError(null);
      setIsSubmitting(false);
    }
  }, [isOpen, initialData]);

  const handleChange = (field, value) => {
    setFormData((prev) => ({ ...prev, [field]: value }));
    // Clear field-level error on change
    if (fieldErrors[field]) {
      setFieldErrors((prev) => {
        const next = { ...prev };
        delete next[field];
        return next;
      });
    }
    if (generalError) {
      setGeneralError(null);
    }
  };

  const validate = () => {
    const errors = {};
    const trimmedTitle = formData.title.trim();
    const trimmedCode = formData.code.trim();
    const trimmedCategory = formData.category.trim();

    if (!trimmedTitle) {
      errors.title = "Equipment title is required.";
    } else if (trimmedTitle.length > 255) {
      errors.title = "Title cannot exceed 255 characters.";
    }

    if (!trimmedCode) {
      errors.code = "Identifying code is required.";
    } else if (trimmedCode.length > 50) {
      errors.code = "Code cannot exceed 50 characters.";
    }

    if (!trimmedCategory) {
      errors.category = "Category is required.";
    } else if (trimmedCategory.length > 100) {
      errors.category = "Category cannot exceed 100 characters.";
    }

    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!validate() || isSubmitting) return;

    setIsSubmitting(true);
    setGeneralError(null);

    const payload = {
      title: formData.title.trim(),
      code: formData.code.trim().toUpperCase(),
      category: formData.category.trim(),
    };

    try {
      await onSubmit(payload);
      onClose();
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 409) {
          setFieldErrors((prev) => ({
            ...prev,
            code: err.message || "An item with this identifying code already exists.",
          }));
          setGeneralError("Identifying code conflict. Please choose a unique code.");
        } else {
          setGeneralError(err.message || "Failed to save equipment item.");
        }
      } else {
        setGeneralError(err.message || "An unexpected error occurred.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={isSubmitting ? undefined : onClose}
      title={isEdit ? "Edit Equipment Asset" : "Add Equipment Asset"}
      description={
        isEdit
          ? `Update specifications for asset ${initialData?.code || ""}.`
          : "Register a new equipment asset into the institutional lending catalogue."
      }
      maxWidth="max-w-lg"
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {generalError && (
          <div
            className="p-3 rounded-md bg-red-50 border border-red-200 text-xs text-red-800 flex items-start gap-2.5"
            role="alert"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-red-600 mt-0.5" aria-hidden="true" />
            <div className="flex-1 font-medium leading-relaxed">{generalError}</div>
          </div>
        )}

        {/* Title Field */}
        <div>
          <Input
            id="item-title"
            label="Equipment Title"
            icon={FileText}
            value={formData.title}
            onChange={(e) => handleChange("title", e.target.value)}
            placeholder="e.g. Sony FX3 Cinema Camera"
            error={fieldErrors.title}
            required
            disabled={isSubmitting}
            maxLength={255}
          />
        </div>

        {/* Identifying Code Field */}
        <div>
          <Input
            id="item-code"
            label="Identifying Code"
            icon={Hash}
            value={formData.code}
            onChange={(e) => handleChange("code", e.target.value)}
            placeholder="e.g. CAM-001"
            error={fieldErrors.code}
            hint="Unique asset identifier tag (e.g. CAM-001, LPT-108). Monospaced and uppercase."
            required
            disabled={isSubmitting}
            maxLength={50}
            className="font-mono uppercase tracking-wider"
          />
        </div>

        {/* Category Field */}
        <div>
          <Input
            id="item-category"
            label="Equipment Category"
            icon={Tag}
            value={formData.category}
            onChange={(e) => handleChange("category", e.target.value)}
            placeholder="e.g. Audio/Visual"
            error={fieldErrors.category}
            list="category-suggestions"
            hint="Choose a suggested category or enter a custom one (max 100 characters)."
            required
            disabled={isSubmitting}
            maxLength={100}
          />
          <datalist id="category-suggestions">
            {COMMON_CATEGORIES.map((cat) => (
              <option key={cat} value={cat} />
            ))}
          </datalist>
        </div>

        {/* Footer Actions */}
        <div className="flex items-center justify-end gap-2.5 pt-3 border-t border-slate-100">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={onClose}
            disabled={isSubmitting}
          >
            Cancel
          </Button>
          <Button
            type="submit"
            variant={isEdit ? "primary" : "affirmative"}
            size="sm"
            isLoading={isSubmitting}
          >
            {isEdit ? "Save Changes" : "Add Equipment"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
