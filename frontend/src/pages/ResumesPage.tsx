import { useState } from 'react'
import {
  Eye,
  FileText,
  FolderOpen,
  MoreVertical,
  ScanSearch,
  Trash2,
  UploadCloud,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { Badge } from '../components/ui/Badge'
import { getButtonClassName } from '../components/ui/buttonStyles'
import { Card } from '../components/ui/Card'
import { EmptyState } from '../components/ui/EmptyState'
import { PageHeader } from '../components/ui/PageHeader'

export interface ResumeRecord {
  id: string
  filename: string
  uploadedAt: string
  fileType: 'PDF'
  fileSize: string
}

const INITIAL_RESUMES: ResumeRecord[] = []

export function ResumesPage() {
  const [resumes] = useState<ResumeRecord[]>(INITIAL_RESUMES)
  const [openMenuId, setOpenMenuId] = useState<string | null>(null)

  return (
    <div className="space-y-8">
      <PageHeader
        title="My Resumes"
        description="Manage your uploaded resumes and tailored exports in one organized library."
        actions={
          <Link
            to="/analyze"
            className={getButtonClassName({ variant: 'primary', size: 'md' })}
          >
            <UploadCloud className="h-4 w-4" />
            <span>Upload Resume</span>
          </Link>
        }
      />

      {resumes.length === 0 ? (
        <Card padding="lg">
          <EmptyState
            icon={<FolderOpen className="h-6 w-6" />}
            title="No resumes uploaded yet"
            description="Upload a PDF resume in the analyzer workspace to store it here, view parsed details, or run future job description matches."
            action={
              <Link
                to="/analyze"
                className={getButtonClassName({
                  variant: 'primary',
                  size: 'md',
                })}
              >
                <UploadCloud className="h-4 w-4" />
                <span>Upload Your First Resume</span>
              </Link>
            }
          />
        </Card>
      ) : (
        <Card padding="none" className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-line bg-surface-secondary/60 text-xs font-semibold uppercase tracking-wider text-ink-muted">
                <tr>
                  <th className="px-6 py-3.5">Filename</th>
                  <th className="px-6 py-3.5">Upload Date</th>
                  <th className="px-6 py-3.5">File Type</th>
                  <th className="px-6 py-3.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {resumes.map((resume) => (
                  <tr
                    key={resume.id}
                    className="transition-colors hover:bg-surface-secondary/40"
                  >
                    <td className="px-6 py-4">
                      <div className="flex items-center gap-3">
                        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand">
                          <FileText className="h-4 w-4" />
                        </div>
                        <div>
                          <p className="font-medium text-ink">
                            {resume.filename}
                          </p>
                          <p className="text-xs text-ink-muted">
                            {resume.fileSize}
                          </p>
                        </div>
                      </div>
                    </td>
                    <td className="px-6 py-4 text-ink-muted">
                      {resume.uploadedAt}
                    </td>
                    <td className="px-6 py-4">
                      <Badge tone="neutral">{resume.fileType}</Badge>
                    </td>
                    <td className="px-6 py-4 text-right">
                      <div className="relative inline-block text-left">
                        <button
                          type="button"
                          onClick={() =>
                            setOpenMenuId((prev) =>
                              prev === resume.id ? null : resume.id,
                            )
                          }
                          aria-label={`Actions for ${resume.filename}`}
                          className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-ink-muted transition-colors hover:bg-surface-secondary hover:text-ink cursor-pointer"
                        >
                          <MoreVertical className="h-4 w-4" />
                        </button>

                        {openMenuId === resume.id && (
                          <div className="absolute right-0 z-20 mt-1 w-44 rounded-xl border border-line bg-surface p-1.5 shadow-lg">
                            <button
                              type="button"
                              className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-ink hover:bg-surface-secondary cursor-pointer"
                            >
                              <Eye className="h-3.5 w-3.5 text-ink-muted" />
                              <span>View resume</span>
                            </button>
                            <Link
                              to="/analyze"
                              className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-ink hover:bg-surface-secondary"
                            >
                              <ScanSearch className="h-3.5 w-3.5 text-ink-muted" />
                              <span>Analyze resume</span>
                            </Link>
                            <button
                              type="button"
                              className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-error hover:bg-error-soft cursor-pointer"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                              <span>Delete resume</span>
                            </button>
                          </div>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  )
}
