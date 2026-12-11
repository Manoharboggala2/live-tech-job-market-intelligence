import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider, useAuth } from './AuthContext';
import ProtectedRoute from '../components/auth/ProtectedRoute';
import LoginPage from '../pages/LoginPage';
import { authApi } from '../services/authApi';
import type { AuthTokenResponse } from '../types/auth';

const MOCK_AUTH: AuthTokenResponse = {
  access_token: 'jwt.access.token',
  token_type: 'bearer',
  expires_in: 900,
  user: {
    user_id: '00000000-0000-0000-0000-000000000001',
    email: 'alice@example.com',
    full_name: 'Alice',
    is_active: true,
    email_verified: false,
    created_at: '2026-12-09T10:00:00Z',
    last_login_at: null,
  },
};

function PrivateProbe() {
  const { user, logout } = useAuth();
  return (
    <div>
      <span>Private Workspace: {user?.email}</span>
      <button type="button" onClick={() => void logout()}>
        Sign out
      </button>
    </div>
  );
}

describe('AuthContext, ProtectedRoute, and LoginPage', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    localStorage.clear();
  });

  it('redirects unauthenticated users from ProtectedRoute and signs in without localStorage', async () => {
    vi.spyOn(authApi, 'refresh').mockRejectedValueOnce(new Error('No session'));
    vi.spyOn(authApi, 'login').mockResolvedValueOnce(MOCK_AUTH);
    vi.spyOn(authApi, 'logout').mockResolvedValueOnce({ detail: 'Logged out' });

    render(
      <MemoryRouter initialEntries={['/private']}>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/private"
              element={
                <ProtectedRoute>
                  <PrivateProbe />
                </ProtectedRoute>
              }
            />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText('Email address'), {
      target: { value: 'alice@example.com' },
    });
    fireEvent.change(screen.getByLabelText('Password'), {
      target: { value: 'MySecurePassword9!' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    await waitFor(() => {
      expect(screen.getByText('Private Workspace: alice@example.com')).toBeInTheDocument();
    });

    // Refresh tokens and access tokens are never stored in localStorage
    expect(localStorage.length).toBe(0);

    fireEvent.click(screen.getByRole('button', { name: 'Sign out' }));
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
    });
  });

  it('restores session on mount when refresh succeeds', async () => {
    vi.spyOn(authApi, 'refresh').mockResolvedValueOnce(MOCK_AUTH);

    render(
      <MemoryRouter initialEntries={['/private']}>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/private"
              element={
                <ProtectedRoute>
                  <PrivateProbe />
                </ProtectedRoute>
              }
            />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Private Workspace: alice@example.com')).toBeInTheDocument();
    });
  });
});
