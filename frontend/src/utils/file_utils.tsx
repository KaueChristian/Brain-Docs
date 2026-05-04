import { FileText, Image, Video, FileCode, File as GenericFile } from 'lucide-react';

export const getPrettyFileType = (mimeType: string): string => {
  const typeMap: Record<string, string> = {
    // Images
    'image/jpeg': 'JPEG Image',
    'image/png': 'PNG Image',
    'image/gif': 'GIF Animation',
    'image/webp': 'WebP Image',
    'image/svg+xml': 'SVG Vector',

    // Documents
    'application/pdf': 'PDF Document',
    'application/msword': 'Word Doc',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'Word Doc (JSX)',
    'application/vnd.ms-excel': 'Excel Spreadsheet',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': 'Excel Spreadsheet',
    'text/plain': 'Text File',
    'text/csv': 'CSV Data',
    'application/json': 'JSON File',

    // Archives
    'application/zip': 'ZIP Archive',
    'application/x-7z-compressed': '7-Zip Archive',
    'application/x-rar-compressed': 'RAR Archive',

    // Audio/Video
    'video/mp4': 'MP4 Video',
    'video/mpeg': 'MPEG Video',
    'audio/mpeg': 'MP3 Audio',
    'audio/wav': 'WAV Audio',
  };

  // 1. Check if we have an exact match
  if (typeMap[mimeType]) {
    return typeMap[mimeType];
  }

  // 2. Fallback: If it's a known category but unknown extension
  if (mimeType.startsWith('image/')) return 'Image File';
  if (mimeType.startsWith('video/')) return 'Video File';
  if (mimeType.startsWith('audio/')) return 'Audio File';
  if (mimeType.startsWith('text/')) return 'Document';

  // 3. Final fallback
  return 'Unknown File';
};

export const getFileTypeIcon = (mimeType: string) => {
  if (mimeType.startsWith('image/')) return <Image className="w-4 h-4" />;
  if (mimeType.startsWith('video/')) return <Video className="w-4 h-4" />;
  if (mimeType.includes('pdf') || mimeType.includes('word')) return <FileText className="w-4 h-4" />;
  if (mimeType.includes('json') || mimeType.includes('javascript')) return <FileCode className="w-4 h-4" />;
  return <GenericFile className="w-4 h-4" />;
};

/**
 * Converts a byte number into a human-readable string (e.g., 1.5 MB).
 */
export const formatFileSize = (bytes: number, decimals: number = 2): string => {
  if (bytes === 0) return '0 Bytes';

  const k = 1024;
  const dm = decimals < 0 ? 0 : decimals;
  const sizes = ['Bytes', 'KB', 'MB', 'GB', 'TB', 'PB'];

  // Calculate which index of the sizes array we are at
  const i = Math.floor(Math.log(bytes) / Math.log(k));

  // Handle cases where the byte size is higher than our array
  const unitIndex = Math.min(i, sizes.length - 1);

  return `${parseFloat((bytes / Math.pow(k, unitIndex)).toFixed(dm))} ${sizes[unitIndex]}`;
};