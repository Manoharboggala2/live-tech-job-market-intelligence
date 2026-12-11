import { DragEvent, useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  Check,
  CheckCircle2,
  Clock,
  FileText,
  Loader2,
  Trash2,
  UploadCloud,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import {
  deleteResume,
  getResumeSkills,
  listMyResumes,
  reviewExtractedSkill,
  uploadResume,
} from '../services/resumesApi';
import type { ResumeItem } from '../types/resumes';
import type { UserSkillItem } from '../types/users';

const MAX_BYTES = 5 * 1024 * 1024;

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function ResumeManagementPage() {
  const { accessToken } = useAuth();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [resumes, setResumes] = useState<ResumeItem[]>([]);
  const [extractedSkills, setExtractedSkills] = useState<UserSkillItem[]>([]);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [consent, setConsent] = useState(false);
  const [isDragging, setIsDragging] = useState(false);

  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [reviewingSkillId, setReviewingSkillId] = useState<number | null>(null);

  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const listResp = await listMyResumes(accessToken);
      setResumes(listResp.resumes);
      if (listResp.resumes.length > 0) {
        const current = listResp.resumes.find((r) => r.is_current) || listResp.resumes[0];
        const skillsResp = await getResumeSkills(accessToken, current.resume_id);
        setExtractedSkills(skillsResp.skills);
      } else {
        setExtractedSkills([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load resumes.');
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const validateAndSelectFile = (file: File | null) => {
    setError(null);
    setSuccessMsg(null);
    if (!file) {
      setSelectedFile(null);
      return;
    }
    const lower = file.name.toLowerCase();
    if (!lower.endsWith('.pdf') && !lower.endsWith('.docx')) {
      setError('Only PDF and DOCX resume files are supported.');
      setSelectedFile(null);
      return;
    }
    if (file.size > MAX_BYTES) {
      setError('Resume file exceeds the 5 MB maximum size limit.');
      setSelectedFile(null);
      return;
    }
    setSelectedFile(file);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0] || null;
    validateAndSelectFile(file);
  };

  const handleUpload = async () => {
    if (!accessToken || !selectedFile) return;
    setError(null);
    setSuccessMsg(null);

    if (!consent) {
      setError('Please check the consent box before uploading your resume.');
      return;
    }

    setUploading(true);
    try {
      const resp = await uploadResume(accessToken, selectedFile, consent);
      setResumes((prev) => [
        resp.resume,
        ...prev.map((r) => ({ ...r, is_current: false })),
      ]);
      setExtractedSkills(resp.extracted_skills);
      setSelectedFile(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
      if (resp.resume.processing_status === 'failed') {
        setError(
          resp.resume.processing_error ||
            'Resume uploaded, but text extraction failed.'
        );
      } else {
        setSuccessMsg('Resume uploaded and processed. Review your extracted skills below.');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to upload resume.');
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (resumeId: string) => {
    if (!accessToken) return;
    setDeletingId(resumeId);
    setError(null);
    setSuccessMsg(null);
    try {
      await deleteResume(accessToken, resumeId);
      setResumes((prev) => prev.filter((r) => r.resume_id !== resumeId));
      setConfirmDeleteId(null);
      setSuccessMsg('Resume deleted from private storage.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete resume.');
    } finally {
      setDeletingId(null);
    }
  };

  const handleReviewSkill = async (skillId: number, status: 'confirmed' | 'rejected') => {
    if (!accessToken) return;
    setReviewingSkillId(skillId);
    setError(null);
    try {
      const updated = await reviewExtractedSkill(accessToken, skillId, status);
      setExtractedSkills((prev) =>
        prev.map((s) => (s.skill_id === skillId ? updated : s))
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update skill review.');
    } finally {
      setReviewingSkillId(null);
    }
  };

  const pendingSkills = extractedSkills.filter((s) => s.status === 'pending_review');
  const reviewedSkills = extractedSkills.filter((s) => s.status !== 'pending_review');

  if (loading) {
    return <div className="h-80 bg-white rounded-xl border border-gray-200 animate-pulse" />;
  }

  return (
    <div className="max-w-4xl space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Resume & Skill Extraction</h1>
          <p className="text-sm text-gray-600 mt-1">
            Upload a private PDF or DOCX resume (max 5 MB) to detect canonical skills for your review.
          </p>
        </div>
        <Link to="/dashboard" className="text-sm font-medium text-blue-600 hover:underline">
          ← Back to Dashboard
        </Link>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
      )}

      {successMsg && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700"
        >
          <CheckCircle2 size={16} />
          <span>{successMsg}</span>
        </div>
      )}

      {/* Upload Area */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 space-y-4">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={`rounded-xl border-2 border-dashed p-8 text-center transition-colors ${
            isDragging ? 'border-blue-500 bg-blue-50' : 'border-gray-300 bg-gray-50'
          }`}
        >
          <UploadCloud className="mx-auto text-blue-600 mb-3" size={32} />
          <p className="text-sm font-medium text-gray-800">
            Drag and drop your PDF or DOCX resume here
          </p>
          <p className="text-xs text-gray-500 mt-1">Maximum file size: 5 MB · Stored privately</p>
          <input
            ref={fileInputRef}
            id="resume-file-input"
            type="file"
            accept=".pdf,.docx"
            onChange={(e) => validateAndSelectFile(e.target.files?.[0] || null)}
            className="hidden"
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="mt-4 px-4 py-2 rounded-lg border border-gray-300 bg-white text-xs font-medium text-gray-700 hover:bg-gray-100"
          >
            Choose File
          </button>

          {selectedFile && (
            <p className="mt-3 text-xs font-medium text-blue-700">
              Selected: {selectedFile.name} ({formatBytes(selectedFile.size)})
            </p>
          )}
        </div>

        <label className="flex items-start gap-2.5 text-xs text-gray-700 cursor-pointer">
          <input
            type="checkbox"
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
            className="mt-0.5 rounded border-gray-300 text-blue-600"
          />
          <span>
            I explicitly consent to private storage of my resume and automated text extraction to
            suggest canonical skills for my review.
          </span>
        </label>

        <div className="flex items-center gap-3">
          <button
            type="button"
            disabled={!selectedFile || uploading}
            onClick={() => void handleUpload()}
            className="inline-flex items-center gap-2 px-5 py-2 rounded-lg bg-blue-600 text-white text-sm font-medium hover:bg-blue-700 disabled:opacity-60"
          >
            {uploading ? (
              <>
                <Loader2 size={16} className="animate-spin" />
                Uploading & Extracting...
              </>
            ) : (
              'Upload & Extract Skills'
            )}
          </button>
        </div>
      </div>

      {/* Uploaded Resumes */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 space-y-4">
        <h2 className="text-base font-semibold text-gray-900">
          Uploaded Resumes ({resumes.length})
        </h2>

        {resumes.length === 0 ? (
          <div className="rounded-lg border border-dashed border-gray-300 p-6 text-center text-sm text-gray-600">
            No resume uploaded yet. Upload a PDF or DOCX above to get started.
          </div>
        ) : (
          <div className="space-y-3">
            {resumes.map((resume) => (
              <div
                key={resume.resume_id}
                className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 p-4 rounded-lg border border-gray-200 bg-gray-50"
              >
                <div className="flex items-start gap-3 min-w-0">
                  <FileText size={20} className="text-blue-600 mt-0.5 flex-shrink-0" />
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-gray-900 truncate">
                      {resume.original_filename}
                    </p>
                    <p className="text-xs text-gray-500">
                      {formatBytes(resume.file_size_bytes)} · Uploaded{' '}
                      {new Date(resume.created_at).toLocaleDateString()} · Status:{' '}
                      <span className="font-medium capitalize">{resume.processing_status}</span>
                    </p>
                    {resume.processing_error && (
                      <p className="text-xs text-red-600 mt-1">{resume.processing_error}</p>
                    )}
                  </div>
                </div>

                <div className="flex items-center gap-2 flex-shrink-0">
                  {confirmDeleteId === resume.resume_id ? (
                    <>
                      <button
                        type="button"
                        disabled={deletingId === resume.resume_id}
                        onClick={() => void handleDelete(resume.resume_id)}
                        className="px-3 py-1.5 rounded-lg bg-red-600 text-white text-xs font-medium hover:bg-red-700"
                      >
                        {deletingId === resume.resume_id ? 'Deleting...' : 'Confirm Delete'}
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(null)}
                        className="px-3 py-1.5 rounded-lg border border-gray-300 bg-white text-xs font-medium text-gray-700"
                      >
                        Cancel
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setConfirmDeleteId(resume.resume_id)}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-gray-300 bg-white text-xs font-medium text-red-600 hover:bg-red-50"
                    >
                      <Trash2 size={13} />
                      Delete
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Extracted Skills Awaiting Review */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 space-y-4">
        <div>
          <h2 className="text-base font-semibold text-gray-900">
            Extracted Skills Awaiting Review ({pendingSkills.length})
          </h2>
          <p className="text-xs text-gray-500 mt-0.5">
            Extracted skills remain pending until you confirm or reject them.
          </p>
        </div>

        {pendingSkills.length === 0 ? (
          <p className="text-sm text-gray-500">No extracted skills awaiting review.</p>
        ) : (
          <div className="space-y-2">
            {pendingSkills.map((skill) => (
              <div
                key={skill.user_skill_id}
                className="flex items-center justify-between px-4 py-2.5 rounded-lg border border-amber-200 bg-amber-50/50"
              >
                <div className="flex items-center gap-2">
                  <Clock size={14} className="text-amber-600" />
                  <span className="text-sm font-medium text-gray-900">{skill.name}</span>
                  {skill.category && (
                    <span className="text-xs text-gray-500">({skill.category})</span>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={reviewingSkillId === skill.skill_id}
                    onClick={() => void handleReviewSkill(skill.skill_id, 'confirmed')}
                    aria-label={`Confirm ${skill.name}`}
                    className="inline-flex items-center gap-1 px-3 py-1 rounded-md bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700"
                  >
                    <Check size={13} />
                    Confirm
                  </button>
                  <button
                    type="button"
                    disabled={reviewingSkillId === skill.skill_id}
                    onClick={() => void handleReviewSkill(skill.skill_id, 'rejected')}
                    aria-label={`Reject ${skill.name}`}
                    className="inline-flex items-center gap-1 px-3 py-1 rounded-md border border-gray-300 bg-white text-gray-700 text-xs font-medium hover:bg-gray-100"
                  >
                    <X size={13} />
                    Reject
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {reviewedSkills.length > 0 && (
          <div className="pt-3 border-t border-gray-200">
            <h3 className="text-xs font-semibold text-gray-600 uppercase tracking-wide mb-2">
              Reviewed Extracted Skills ({reviewedSkills.length})
            </h3>
            <div className="flex flex-wrap gap-2">
              {reviewedSkills.map((skill) => (
                <span
                  key={skill.user_skill_id}
                  className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium border ${
                    skill.status === 'confirmed'
                      ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                      : 'bg-gray-100 text-gray-600 border-gray-200'
                  }`}
                >
                  {skill.name} · {skill.status}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
