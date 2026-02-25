import { useState, useRef, useCallback, type KeyboardEvent, type DragEvent, type ClipboardEvent } from 'react';
import api from '../services/api';

const SUPPORTED_FILE_TYPES = [
  'application/pdf',
  'application/msword',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  'application/vnd.ms-excel',
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  'application/vnd.ms-powerpoint',
  'application/vnd.openxmlformats-officedocument.presentationml.presentation',
  'text/csv',
  'application/json',
  'text/markdown',
  'text/plain',
  'image/jpeg',
  'image/png',
  'image/gif',
  'image/webp',
  'video/mp4',
  'video/webm',
  'video/quicktime',
];

const MAX_FILE_SIZE = 200 * 1024 * 1024;

type UploadStatus = 'pending' | 'uploading' | 'completed' | 'error';

interface UploadedFileInfo {
  id: string;
  filename: string;
  content_type: string;
  size: number;
  url: string;
}

interface FilePreview {
  file: File;
  previewUrl?: string;
  error?: string;
  uploadStatus: UploadStatus;
  uploadProgress?: number;
  uploadedInfo?: UploadedFileInfo;
}

interface ChatInputProps {
  onSend: (message: string, files: File[], uploadedFiles: UploadedFileInfo[]) => void;
  onStop?: () => void;
  disabled?: boolean;
  isTaskRunning?: boolean;
  placeholder?: string;
  conversationId?: string;
}

const SendIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
  </svg>
);

const AttachIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15.172 7l-6.586 6.586a2 2 0 102.828 2.828l6.414-6.586a4 4 0 00-5.656-5.656l-6.415 6.585a6 6 0 108.486 8.486L20.5 13" />
  </svg>
);

const CloseIcon = () => (
  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
  </svg>
);

const FileIcon = ({ type }: { type: string }) => {
  if (type.startsWith('image/')) {
    return (
      <svg className="w-8 h-8 text-purple-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
      </svg>
    );
  }
  if (type.startsWith('video/')) {
    return (
      <svg className="w-8 h-8 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M15 10l4.553-2.276A1 1 0 0121 8.618v6.764a1 1 0 01-1.447.894L15 14M5 18h8a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z" />
      </svg>
    );
  }
  if (type === 'application/pdf') {
    return (
      <svg className="w-8 h-8 text-red-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M7 21h10a2 2 0 002-2V9.414a1 1 0 00-.293-.707l-5.414-5.414A1 1 0 0012.586 3H7a2 2 0 00-2 2v14a2 2 0 002 2z" />
      </svg>
    );
  }
  return (
    <svg className="w-8 h-8 text-blue-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
    </svg>
  );
};

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function validateFile(file: File): string | null {
  if (!SUPPORTED_FILE_TYPES.includes(file.type) && !file.type.startsWith('image/') && !file.type.startsWith('video/')) {
    return `Unsupported file type`;
  }
  if (file.size > MAX_FILE_SIZE) {
    return `File too large (max 200MB)`;
  }
  return null;
}

const StopIcon = () => (
  <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
    <rect x="6" y="6" width="12" height="12" rx="2" />
  </svg>
);

export function ChatInput({ onSend, onStop, disabled = false, isTaskRunning = false, placeholder = 'Message Zmead...', conversationId }: ChatInputProps) {
  const [message, setMessage] = useState('');
  const [files, setFiles] = useState<FilePreview[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const [isFocused, setIsFocused] = useState(false);
  const [isComposing, setIsComposing] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const uploadFile = useCallback(async (filePreview: FilePreview, index: number) => {
    if (!conversationId) {
      setFiles((prev) => prev.map((f, i) => 
        i === index ? { ...f, uploadStatus: 'error' as UploadStatus, error: 'No conversation ID' } : f
      ));
      return;
    }

    setFiles((prev) => prev.map((f, i) => 
      i === index ? { ...f, uploadStatus: 'uploading' as UploadStatus } : f
    ));

    try {
      const result = await api.uploadFileDirect(filePreview.file, conversationId);
      setFiles((prev) => prev.map((f, i) => 
        i === index ? { ...f, uploadStatus: 'completed' as UploadStatus, uploadedInfo: result } : f
      ));
    } catch (err) {
      setFiles((prev) => prev.map((f, i) => 
        i === index ? { ...f, uploadStatus: 'error' as UploadStatus, error: err instanceof Error ? err.message : 'Upload failed' } : f
      ));
    }
  }, [conversationId]);

  const handleFileSelect = useCallback((selectedFiles: FileList | null) => {
    if (!selectedFiles) return;

    const newFiles: FilePreview[] = [];
    const startIndex = files.length;
    
    Array.from(selectedFiles).forEach((file) => {
      const error = validateFile(file);
      const preview: FilePreview = { 
        file, 
        error: error || undefined,
        uploadStatus: error ? 'error' : 'pending',
      };
      
      if (!error && file.type.startsWith('image/')) {
        preview.previewUrl = URL.createObjectURL(file);
      }
      
      newFiles.push(preview);
    });

    setFiles((prev) => {
      const updated = [...prev, ...newFiles];
      newFiles.forEach((filePreview, i) => {
        if (!filePreview.error && conversationId) {
          setTimeout(() => uploadFile(filePreview, startIndex + i), 0);
        }
      });
      return updated;
    });
  }, [files.length, conversationId, uploadFile]);

  const removeFile = useCallback((index: number) => {
    setFiles((prev) => {
      const file = prev[index];
      if (file.previewUrl) URL.revokeObjectURL(file.previewUrl);
      return prev.filter((_, i) => i !== index);
    });
  }, []);

  const handleSend = useCallback(() => {
    const trimmedMessage = message.trim();
    const validFiles = files.filter((f) => !f.error && f.uploadStatus === 'completed');
    const uploadedFileInfos = validFiles.map((f) => f.uploadedInfo).filter((info): info is UploadedFileInfo => !!info);
    
    const uploadingFiles = files.filter((f) => f.uploadStatus === 'uploading');
    if (uploadingFiles.length > 0) return;
    
    if (!trimmedMessage && uploadedFileInfos.length === 0) return;
    
    onSend(trimmedMessage, validFiles.map((f) => f.file), uploadedFileInfos);
    setMessage('');
    
    files.forEach((f) => { if (f.previewUrl) URL.revokeObjectURL(f.previewUrl); });
    setFiles([]);
    
    if (textareaRef.current) textareaRef.current.style.height = 'auto';
  }, [message, files, onSend]);

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    // Check if user is composing (e.g., typing Chinese with pinyin)
    // Use only our state variable since e.isComposing may not be reliable
    if (e.key === 'Enter' && !e.shiftKey) {
      // If composing, let the IME handle the Enter key (don't prevent default)
      if (isComposing) {
        return;
      }
      // Otherwise, send the message
      e.preventDefault();
      if (!disabled) handleSend();
    }
  };

  const handleCompositionStart = () => {
    setIsComposing(true);
  };

  const handleCompositionEnd = () => {
    // Use a small delay to ensure the composition is fully complete
    // before allowing Enter to send
    setTimeout(() => {
      setIsComposing(false);
    }, 50); // Increased delay slightly to ensure proper handling
  };

  const handleTextareaChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setMessage(e.target.value);
    const textarea = e.target;
    textarea.style.height = 'auto';
    textarea.style.height = `${Math.min(textarea.scrollHeight, 200)}px`;
  };

  const handleDragEnter = (e: DragEvent) => { e.preventDefault(); e.stopPropagation(); setIsDragging(true); };
  const handleDragLeave = (e: DragEvent) => { e.preventDefault(); e.stopPropagation(); setIsDragging(false); };
  const handleDragOver = (e: DragEvent) => { e.preventDefault(); e.stopPropagation(); };
  const handleDrop = (e: DragEvent) => { e.preventDefault(); e.stopPropagation(); setIsDragging(false); handleFileSelect(e.dataTransfer.files); };

  // Handle paste event for images
  const handlePaste = useCallback((e: ClipboardEvent<HTMLTextAreaElement>) => {
    const items = e.clipboardData?.items;
    if (!items) return;

    const imageFiles: File[] = [];
    
    for (let i = 0; i < items.length; i++) {
      const item = items[i];
      // Check if the item is an image
      if (item.type.startsWith('image/')) {
        const file = item.getAsFile();
        if (file) {
          // Create a more descriptive filename for pasted images
          const timestamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
          const extension = item.type.split('/')[1] || 'png';
          const renamedFile = new File([file], `pasted-image-${timestamp}.${extension}`, { type: file.type });
          imageFiles.push(renamedFile);
        }
      }
    }

    if (imageFiles.length > 0) {
      // Create a DataTransfer to convert array to FileList-like object
      const dataTransfer = new DataTransfer();
      imageFiles.forEach(file => dataTransfer.items.add(file));
      handleFileSelect(dataTransfer.files);
    }
  }, [handleFileSelect]);

  const hasValidFiles = files.some((f) => !f.error && f.uploadStatus === 'completed');
  const isUploading = files.some((f) => f.uploadStatus === 'uploading');
  const canSend = (message.trim() || hasValidFiles) && !disabled && !isUploading;

  return (
    <div className="border-t border-slate-200 bg-white/80 backdrop-blur-xl p-4">
      <div className="max-w-3xl mx-auto">
        {files.length > 0 && (
          <div className="mb-3 flex flex-wrap gap-2 animate-fade-in">
            {files.map((filePreview, index) => (
              <div
                key={`${filePreview.file.name}-${index}`}
                className={`relative flex items-center gap-2 p-2.5 rounded-xl border transition-all ${
                  filePreview.error || filePreview.uploadStatus === 'error'
                    ? 'border-red-200 bg-red-50' 
                    : filePreview.uploadStatus === 'uploading'
                    ? 'border-indigo-200 bg-indigo-50'
                    : filePreview.uploadStatus === 'completed'
                    ? 'border-emerald-200 bg-emerald-50'
                    : 'border-slate-200 bg-slate-50'
                }`}
              >
                {filePreview.previewUrl ? (
                  <img src={filePreview.previewUrl} alt={filePreview.file.name} className="w-12 h-12 object-cover rounded-lg" />
                ) : (
                  <FileIcon type={filePreview.file.type} />
                )}
                <div className="flex-1 min-w-0 max-w-[140px]">
                  <p className="text-sm font-medium text-slate-700 truncate">{filePreview.file.name}</p>
                  <div className="flex items-center gap-1.5">
                    {filePreview.uploadStatus === 'uploading' && (
                      <>
                        <div className="w-3 h-3 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
                        <span className="text-xs text-indigo-600">Uploading...</span>
                      </>
                    )}
                    {filePreview.uploadStatus === 'completed' && (
                      <>
                        <svg className="w-3.5 h-3.5 text-emerald-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                        </svg>
                        <span className="text-xs text-emerald-600">Ready</span>
                      </>
                    )}
                    {(filePreview.error || filePreview.uploadStatus === 'error') && (
                      <>
                        <svg className="w-3.5 h-3.5 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                        </svg>
                        <span className="text-xs text-red-600 truncate">{filePreview.error || 'Failed'}</span>
                      </>
                    )}
                    {filePreview.uploadStatus === 'pending' && !filePreview.error && (
                      <span className="text-xs text-slate-500">{formatFileSize(filePreview.file.size)}</span>
                    )}
                  </div>
                </div>
                <button
                  onClick={() => removeFile(index)}
                  className="absolute -top-1.5 -right-1.5 p-1 bg-slate-600 text-white rounded-full hover:bg-slate-700 transition-colors shadow-sm"
                >
                  <CloseIcon />
                </button>
              </div>
            ))}
          </div>
        )}

        <div
          className={`relative flex items-center gap-2 p-2 rounded-2xl border-2 transition-all duration-200 ${
            isDragging 
              ? 'border-indigo-400 bg-indigo-50 ring-4 ring-indigo-100' 
              : isFocused 
                ? 'border-indigo-400 bg-white shadow-lg shadow-indigo-100/50' 
                : 'border-slate-200 bg-white hover:border-slate-300'
          }`}
          onDragEnter={handleDragEnter}
          onDragLeave={handleDragLeave}
          onDragOver={handleDragOver}
          onDrop={handleDrop}
        >
          <button
            onClick={() => fileInputRef.current?.click()}
            disabled={disabled}
            className="flex-shrink-0 w-10 h-10 flex items-center justify-center text-slate-400 hover:text-slate-600 hover:bg-slate-100 rounded-xl transition-all disabled:opacity-50"
            title="Attach files"
          >
            <AttachIcon />
          </button>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            className="hidden"
            onChange={(e) => handleFileSelect(e.target.files)}
            accept={SUPPORTED_FILE_TYPES.join(',')}
          />

          <textarea
            ref={textareaRef}
            value={message}
            onChange={handleTextareaChange}
            onKeyDown={handleKeyDown}
            onPaste={handlePaste}
            onCompositionStart={handleCompositionStart}
            onCompositionEnd={handleCompositionEnd}
            onFocus={() => setIsFocused(true)}
            onBlur={() => setIsFocused(false)}
            placeholder={placeholder}
            disabled={disabled}
            rows={1}
            className="flex-1 min-h-[40px] px-2 py-2 bg-transparent resize-none focus:outline-none disabled:cursor-not-allowed text-slate-700 placeholder-slate-400 leading-6"
            style={{ maxHeight: '200px' }}
          />

          {isTaskRunning && onStop ? (
            <button
              onClick={onStop}
              className="flex-shrink-0 w-10 h-10 flex items-center justify-center rounded-xl transition-all duration-200 bg-red-600 text-white shadow-lg shadow-red-500/30 hover:bg-red-700 hover:shadow-red-500/50 hover:scale-105"
              title="Stop task"
            >
              <StopIcon />
            </button>
          ) : (
            <button
              onClick={handleSend}
              disabled={!canSend}
              className={`flex-shrink-0 w-10 h-10 flex items-center justify-center rounded-xl transition-all duration-200 ${
                canSend 
                  ? 'bg-gradient-to-r from-indigo-600 to-purple-600 text-white shadow-lg shadow-indigo-500/30 hover:shadow-indigo-500/50 hover:scale-105' 
                  : 'bg-slate-100 text-slate-400 cursor-not-allowed'
              }`}
              title="Send message"
            >
              <SendIcon />
            </button>
          )}

          {isDragging && (
            <div className="absolute inset-0 flex items-center justify-center bg-indigo-50/95 rounded-2xl border-2 border-dashed border-indigo-400">
              <div className="text-center">
                <svg className="w-10 h-10 mx-auto text-indigo-500 mb-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
                </svg>
                <p className="text-indigo-600 font-medium">Drop files here</p>
              </div>
            </div>
          )}
        </div>

        <p className="mt-2 text-xs text-center text-slate-400">
          Press Enter to send, Shift + Enter for new line
        </p>
      </div>
    </div>
  );
}
