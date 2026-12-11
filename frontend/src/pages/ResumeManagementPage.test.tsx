import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import ProtectedRoute from '../components/auth/ProtectedRoute';
import ResumeManagementPage from './ResumeManagementPage';
import * as authApi from '../services/authApi';
import * as resumesApi from '../services/resumesApi';

describe('Phase 30.2.3 ResumeManagementPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(authApi.authApi, 'refresh').mockResolvedValue({
      access_token: 'tok-123',
      token_type: 'bearer',
      expires_in: 900,
      user: {
        user_id: 'u-1',
        email: 'jane@example.com',
        full_name: 'Jane Doe',
        is_active: true,
        email_verified: false,
        created_at: '2026-12-09T00:00:00Z',
      },
    });
  });

  it('enforces consent, uploads resume, reviews extracted skills, and deletes resume', async () => {
    vi.spyOn(resumesApi, 'listMyResumes').mockResolvedValue({ resumes: [] });
    const uploadSpy = vi.spyOn(resumesApi, 'uploadResume').mockResolvedValue({
      resume: {
        resume_id: 'res-1',
        original_filename: 'jane_cv.pdf',
        content_type: 'application/pdf',
        file_size_bytes: 2048,
        processing_status: 'completed',
        processing_error: null,
        is_current: true,
        created_at: '2026-12-09T00:00:00Z',
        updated_at: '2026-12-09T00:00:00Z',
      },
      extracted_skills: [
        {
          user_skill_id: 'us-1',
          skill_id: 1,
          name: 'Python',
          category: 'Language',
          source: 'resume_extracted',
          status: 'pending_review',
          confidence: 0.95,
          updated_at: null,
        },
        {
          user_skill_id: 'us-2',
          skill_id: 2,
          name: 'FastAPI',
          category: 'Backend',
          source: 'resume_extracted',
          status: 'pending_review',
          confidence: 0.95,
          updated_at: null,
        },
      ],
    });
    const reviewSpy = vi
      .spyOn(resumesApi, 'reviewExtractedSkill')
      .mockResolvedValue({
        user_skill_id: 'us-1',
        skill_id: 1,
        name: 'Python',
        category: 'Language',
        source: 'resume_extracted',
        status: 'confirmed',
        confidence: 0.95,
        updated_at: '2026-12-09T01:00:00Z',
      });
    const deleteSpy = vi
      .spyOn(resumesApi, 'deleteResume')
      .mockResolvedValue({ status: 'deleted' });

    const { container } = render(
      <MemoryRouter initialEntries={['/profile/resume']}>
        <AuthProvider>
          <Routes>
            <Route element={<ProtectedRoute />}>
              <Route path="/profile/resume" element={<ResumeManagementPage />} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    expect(await screen.findByText(/No resume uploaded yet\./i)).toBeTruthy();

    const fileInput = container.querySelector('#resume-file-input') as HTMLInputElement;
    const pdfFile = new File(['%PDF-1.4\nPython FastAPI'], 'jane_cv.pdf', {
      type: 'application/pdf',
    });
    fireEvent.change(fileInput, { target: { files: [pdfFile] } });

    // Attempt upload without consent -> blocked with error message
    fireEvent.click(screen.getByRole('button', { name: /Upload & Extract Skills/i }));
    expect(await screen.findByText(/Please check the consent box/i)).toBeTruthy();
    expect(uploadSpy).not.toHaveBeenCalled();

    // Check consent and upload
    fireEvent.click(screen.getByRole('checkbox'));
    fireEvent.click(screen.getByRole('button', { name: /Upload & Extract Skills/i }));

    await waitFor(() => {
      expect(uploadSpy).toHaveBeenCalledWith('tok-123', pdfFile, true);
    });
    expect(await screen.findByText('jane_cv.pdf')).toBeTruthy();

    // Confirm Python
    fireEvent.click(screen.getByRole('button', { name: /Confirm Python/i }));
    await waitFor(() => {
      expect(reviewSpy).toHaveBeenCalledWith('tok-123', 1, 'confirmed');
    });

    // Delete resume with confirmation
    fireEvent.click(screen.getByRole('button', { name: /^Delete$/i }));
    fireEvent.click(screen.getByRole('button', { name: /Confirm Delete/i }));
    await waitFor(() => {
      expect(deleteSpy).toHaveBeenCalledWith('tok-123', 'res-1');
    });
  });
});
