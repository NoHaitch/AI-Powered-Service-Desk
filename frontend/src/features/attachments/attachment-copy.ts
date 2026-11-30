const labels = {
  en: {
    title: 'Attachments', optional: 'Attachments (optional)',
    drop: 'Choose files or drag and drop them here.',
    ready: 'Ready to attach', verifying: 'Checking file…', retry: 'Retry', remove: 'Remove',
    removing: 'Removing…', loading: 'Loading attachment options…', empty: 'No attachments.',
    type: 'Choose a JPEG, PNG, TXT, LOG, or CSV file.', size: 'The file is empty or exceeds the size limit.',
    limit: 'This selection exceeds the attachment limits.',
    rejected: 'The file was rejected. Check its format, contents, and available attachment quota.',
    wait: 'Finish uploading or remove files with errors before submitting.',
    formats: 'JPEG, PNG, TXT, LOG, CSV.',
    maximum: (count: number, size: string, total: string) => `Up to ${count} files, ${size} per file, ${total} total.`,
    download: (name: string) => `Download ${name}`,
  },
  id: {
    title: 'Lampiran', optional: 'Lampiran (opsional)',
    drop: 'Pilih berkas atau seret dan lepas di sini.',
    ready: 'Siap dilampirkan', verifying: 'Memeriksa berkas…', retry: 'Coba lagi', remove: 'Hapus',
    removing: 'Menghapus…', loading: 'Memuat opsi lampiran…', empty: 'Tidak ada lampiran.',
    type: 'Pilih berkas JPEG, PNG, TXT, LOG, atau CSV.', size: 'Berkas kosong atau melebihi batas ukuran.',
    limit: 'Pilihan ini melebihi batas lampiran.',
    rejected: 'Berkas ditolak. Periksa format, isi, dan kuota lampiran.',
    wait: 'Selesaikan unggahan atau hapus berkas yang bermasalah sebelum mengirim.',
    formats: 'JPEG, PNG, TXT, LOG, CSV.',
    maximum: (count: number, size: string, total: string) => `Maksimal ${count} berkas, ${size} per berkas, ${total} total.`,
    download: (name: string) => `Unduh ${name}`,
  },
}

export function text() {
  return navigator.language.split('-')[0] === 'id' ? labels.id : labels.en
}

export function fileSize(bytes: number) {
  const unit = bytes >= 1024 * 1024 ? 'MiB' : bytes >= 1024 ? 'KiB' : 'B'
  const divisor = unit === 'MiB' ? 1024 * 1024 : unit === 'KiB' ? 1024 : 1
  return new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 }).format(bytes / divisor) + ' ' + unit
}
