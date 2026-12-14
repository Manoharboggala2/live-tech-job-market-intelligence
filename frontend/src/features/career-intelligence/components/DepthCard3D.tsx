import { useCallback, useRef, type MouseEvent, type ReactNode } from 'react';
import { useReducedMotion } from '../hooks/useReducedMotion';

interface DepthCard3DProps {
  children: ReactNode;
  className?: string;
  interactive?: boolean;
}

export default function DepthCard3D({
  children,
  className = '',
  interactive = true,
}: DepthCard3DProps) {
  const cardRef = useRef<HTMLDivElement>(null);
  const reducedMotion = useReducedMotion();

  const handleMouseMove = useCallback(
    (e: MouseEvent<HTMLDivElement>) => {
      if (!interactive || reducedMotion || !cardRef.current) return;
      if (typeof window !== 'undefined' && window.matchMedia?.('(pointer: coarse)').matches) {
        return;
      }
      const rect = cardRef.current.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const x = (e.clientX - rect.left) / rect.width - 0.5;
      const y = (e.clientY - rect.top) / rect.height - 0.5;
      const rotateY = (x * 5).toFixed(2);
      const rotateX = (-y * 5).toFixed(2);
      cardRef.current.style.transform = `rotateX(${rotateX}deg) rotateY(${rotateY}deg) translateZ(4px)`;
    },
    [interactive, reducedMotion]
  );

  const handleMouseLeave = useCallback(() => {
    if (!cardRef.current) return;
    cardRef.current.style.transform = '';
  }, []);

  return (
    <div className="ci-perspective">
      <div
        ref={cardRef}
        onMouseMove={handleMouseMove}
        onMouseLeave={handleMouseLeave}
        className={`ci-card-3d p-5 ${className}`}
      >
        {children}
      </div>
    </div>
  );
}
