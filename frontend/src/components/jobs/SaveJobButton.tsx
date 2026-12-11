import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { Bookmark } from 'lucide-react';
import { useOptionalAuth } from '../../context/AuthContext';
import { saveJob, unsaveJob } from '../../services/savedJobsApi';

interface SaveJobButtonProps {
  jobId: number;
  isSaved?: boolean;
  onToggle?: (jobId: number, nextSaved: boolean) => void;
  size?: 'sm' | 'md';
}

export default function SaveJobButton({
  jobId,
  isSaved = false,
  onToggle,
  size = 'sm',
}: SaveJobButtonProps) {
  const auth = useOptionalAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [saved, setSaved] = useState(isSaved);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setSaved(isSaved);
  }, [isSaved]);

  const handleClick = async () => {
    const token = auth?.accessToken;
    if (!auth?.isAuthenticated || !token) {
      navigate('/login', { state: { from: location } });
      return;
    }

    setBusy(true);
    try {
      if (saved) {
        await unsaveJob(token, jobId);
        setSaved(false);
        onToggle?.(jobId, false);
      } else {
        await saveJob(token, jobId);
        setSaved(true);
        onToggle?.(jobId, true);
      }
    } catch {
      // Keep previous state on transient error
    } finally {
      setBusy(false);
    }
  };

  const padding = size === 'md' ? 'px-4 py-2.5 text-sm' : 'px-3 py-1.5 text-xs';

  return (
    <button
      type="button"
      disabled={busy}
      onClick={() => void handleClick()}
      aria-label={saved ? `Unsave job ${jobId}` : `Save job ${jobId}`}
      aria-pressed={saved}
      className={`inline-flex items-center justify-center gap-1.5 rounded-lg font-medium border transition-colors ${padding} ${
        saved
          ? 'bg-amber-50 text-amber-800 border-amber-300 hover:bg-amber-100'
          : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-50'
      } disabled:opacity-60`}
    >
      <Bookmark size={size === 'md' ? 15 : 13} className={saved ? 'fill-amber-500 text-amber-600' : ''} />
      <span>{saved ? 'Saved' : 'Save'}</span>
    </button>
  );
}
