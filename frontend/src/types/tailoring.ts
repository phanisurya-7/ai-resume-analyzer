export type TailoringStatus = 'rewritten' | 'retained' | 'insufficient_evidence'
export type BulletStatus = 'rewritten' | 'retained'
export type PreservedStatus = 'retained' | 'insufficient_evidence'
export type RequirementLevel = 'required' | 'preferred'
export type ReviewStatus = 'pending_user_review' | 'approved_by_user'
export type GenerationMode = 'deterministic' | 'ai_assisted' | 'mixed'
export type SectionGenerationMethod =
  | 'ai_assisted'
  | 'deterministic'
  | 'deterministic_fallback'
  | 'not_applicable'

export interface TailoringGenerationMetadata {
  mode: GenerationMode
  summary: SectionGenerationMethod
  experience_bullets: SectionGenerationMethod
  deterministic_sections: string[]
}

export interface UploadedResumeData {
  resume_id: string
  filename: string
  file_size: number
  content_type: 'application/pdf'
  status: 'uploaded'
}

export interface ResumeUploadResponse {
  success: boolean
  message: string
  data: UploadedResumeData
}

export interface TailoredSummary {
  original_text: string | null
  tailored_text: string | null
  status: TailoringStatus
  source_sections: string[]
  change_explanation: string
  requires_user_review: boolean
}

export interface TailoredSkillItem {
  name: string
  category: string
  is_jd_match: boolean
  requirement_level: RequirementLevel | null
  source_sections: string[]
}

export interface TailoredSkillsSection {
  prioritized_technical_skills: TailoredSkillItem[]
  prioritized_soft_skills: TailoredSkillItem[]
  excluded_missing_jd_skills: string[]
  status: TailoringStatus
  source_sections: string[]
  change_explanation: string
  requires_user_review: boolean
}

export interface TailoredBullet {
  original_text: string
  tailored_text: string
  status: BulletStatus
  source_section: string
  matched_jd_skills: string[]
  change_explanation: string
  requires_user_review: boolean
}

export interface TailoredExperienceEntry {
  header: string | null
  source_section: string
  matched_jd_skills: string[]
  bullets: TailoredBullet[]
  requires_user_review: boolean
}

export interface TailoredProjectItem {
  project_title: string
  original_text: string
  tailored_text: string
  technologies_mentioned: string[]
  matched_jd_skills: string[]
  status: BulletStatus
  source_section: string
  change_explanation: string
  requires_user_review: boolean
}

export interface PreservedSectionItem {
  section_name: string
  original_content: string | null
  tailored_content: string | null
  status: PreservedStatus
  source_section: string | null
  change_explanation: string
  requires_user_review: boolean
}

export interface TailoredResumeData {
  resume_id: string
  filename: string
  review_required: boolean
  review_status: 'pending_user_review'
  summary: TailoredSummary
  skills: TailoredSkillsSection
  experience_status: TailoringStatus
  experience_entries: TailoredExperienceEntry[]
  projects_status: TailoringStatus
  projects: TailoredProjectItem[]
  education: PreservedSectionItem
  certifications: PreservedSectionItem
  change_explanations: string[]
  source_evidence_sections: string[]
  generation_metadata?: TailoringGenerationMetadata
  disclaimer: string
}

export interface TailoredResumeResponse {
  success: boolean
  message: string
  data: TailoredResumeData
}

export interface PreviewLocationState {
  jobDescriptionText?: string
  jobTitle?: string
  companyName?: string
  atsScore?: number | null
  initialTailoring?: TailoredResumeData
  versionId?: string
}

export interface PdfExperienceEntryPayload {
  header: string
  bullets: string[]
}

export interface PdfProjectPayload {
  title: string
  description: string
  technologies: string[]
}

export interface PdfAdditionalSectionPayload {
  heading: string
  content: string
}

export interface TailoredResumePdfExportPayload {
  candidate_name?: string | null
  contact_info?: string[] | null
  summary: string | null
  technical_skills: string[]
  soft_skills: string[]
  work_experience: PdfExperienceEntryPayload[]
  internships: PdfExperienceEntryPayload[]
  projects: PdfProjectPayload[]
  education: string | null
  certifications: string | null
  additional_sections?: PdfAdditionalSectionPayload[]
}

export interface ResumeVersionSavePayload {
  draft: TailoredResumePdfExportPayload
  job_title: string | null
  company_name: string | null
  job_description_snapshot: string | null
  ats_score: number | null
  review_status: ReviewStatus
}

export interface ResumeVersionSummary {
  id: string
  resume_document_id: string
  version_number: number
  job_title: string | null
  company_name: string | null
  ats_score: number | null
  review_status: ReviewStatus
  created_at: string
  updated_at: string
}

export interface ResumeVersionListData {
  resume_id: string
  original_filename: string
  source_file_available: boolean
  total_versions: number
  versions: ResumeVersionSummary[]
}

export interface ResumeVersionListResponse {
  success: boolean
  message: string
  data: ResumeVersionListData
}

export interface ResumeVersionDetailData {
  id: string
  resume_document_id: string
  version_number: number
  job_title: string | null
  company_name: string | null
  job_description_snapshot: string | null
  ats_score: number | null
  review_status: ReviewStatus
  draft: TailoredResumePdfExportPayload
  created_at: string
  updated_at: string
}

export interface ResumeVersionDetailResponse {
  success: boolean
  message: string
  data: ResumeVersionDetailData
}

export interface ResumeVersionDeleteResponse {
  success: boolean
  message: string
  data: {
    resume_id: string
    deleted_version_id: string
    deleted_version_number: number
  }
}
