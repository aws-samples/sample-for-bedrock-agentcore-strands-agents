import { useState } from 'react';

interface StopButtonProps {
  onStop: () => void;
  isVisible: boolean;
}

const StopIcon = () => (
  <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 24 24">
    <rect x="6" y="6" width="12" height="12" rx="2" />
  </svg>
);

export function StopButton({ onStop, isVisible }: StopButtonProps) {
  const [isConfirming, setIsConfirming] = useState(false);

  if (!isVisible) return null;

  const handleClick = () => {
    if (isConfirming) {
      onStop();
      setIsConfirming(false);
    } else {
      setIsConfirming(true);
      setTimeout(() => setIsConfirming(false), 3000);
    }
  };

  return (
    <button
      onClick={handleClick}
      className={`flex items-center gap-2 px-4 py-2.5 rounded-xl font-medium transition-all duration-200 ${
        isConfirming
          ? 'bg-red-600 text-white hover:bg-red-700 shadow-lg shadow-red-500/25'
          : 'bg-slate-100 text-slate-700 hover:bg-slate-200 border border-slate-200'
      }`}
    >
      <StopIcon />
      {isConfirming ? 'Click to confirm' : 'Stop'}
    </button>
  );
}

// Inline stop button for header
export function InlineStopButton({ onStop, isVisible }: StopButtonProps) {
  if (!isVisible) return null;

  return (
    <button
      onClick={onStop}
      className="flex items-center gap-2 px-4 py-2 bg-red-600 text-white rounded-xl hover:bg-red-700 transition-all shadow-lg shadow-red-500/25 hover:shadow-red-500/40 font-medium"
      title="Stop task"
    >
      <StopIcon />
      <span>Stop</span>
    </button>
  );
}

// Task interrupted banner
interface TaskInterruptedBannerProps {
  isVisible: boolean;
  onDismiss?: () => void;
}

export function TaskInterruptedBanner({ isVisible, onDismiss }: TaskInterruptedBannerProps) {
  if (!isVisible) return null;

  return (
    <div className="flex items-center justify-between p-4 bg-amber-50 border border-amber-200 rounded-xl animate-fade-in">
      <div className="flex items-center gap-3">
        <div className="w-10 h-10 rounded-xl bg-amber-100 flex items-center justify-center">
          <svg className="w-5 h-5 text-amber-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
          </svg>
        </div>
        <div>
          <p className="font-semibold text-amber-800">Task was stopped</p>
          <p className="text-sm text-amber-700">Partial results may be available above</p>
        </div>
      </div>
      {onDismiss && (
        <button
          onClick={onDismiss}
          className="p-2 text-amber-600 hover:text-amber-800 hover:bg-amber-100 rounded-lg transition-colors"
        >
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      )}
    </div>
  );
}
