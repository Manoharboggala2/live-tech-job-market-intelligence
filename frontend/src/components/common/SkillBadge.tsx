import { X } from 'lucide-react';

interface SkillBadgeProps {
  skill: string;
  onRemove?: () => void;
  variant?: 'default' | 'success' | 'warning' | 'danger';
  size?: 'sm' | 'md';
}

const variantStyles = {
  default: 'bg-gray-100 text-gray-700 border-gray-200',
  success: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  warning: 'bg-amber-50 text-amber-700 border-amber-200',
  danger: 'bg-red-50 text-red-700 border-red-200',
};

export default function SkillBadge({ skill, onRemove, variant = 'default', size = 'sm' }: SkillBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1 border rounded-md font-medium ${variantStyles[variant]} ${
        size === 'sm' ? 'px-2 py-0.5 text-xs' : 'px-2.5 py-1 text-sm'
      }`}
    >
      {skill}
      {onRemove && (
        <button
          onClick={onRemove}
          className="hover:opacity-70 transition-opacity ml-0.5"
          aria-label={`Remove ${skill}`}
        >
          <X size={12} />
        </button>
      )}
    </span>
  );
}
